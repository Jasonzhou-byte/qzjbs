"""
部署流程引擎 - 每步真正执行，支持SSH远程执行impdp
"""
import asyncio
import uuid
import time
import os
import platform
import shutil
from datetime import datetime
from typing import Optional, Callable, List
from dataclasses import dataclass
from enum import Enum

from app.services.oracle_service import oracle_service
from app.core.config import get_config


class DeployVersion(str, Enum):
    V1 = "1.0"
    V2 = "2.0"
    V3 = "3.0"


class DeployStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class DeployConfig:
    version: DeployVersion
    access_party_name: str
    access_party_code: str
    db_host: str
    db_port: int
    db_sid: str
    sys_password: str
    business_user: str
    business_password: str
    qc_user: str
    qc_password: str
    synonym_user: str
    synonym_password: str
    tablespace_path: str
    os_type: str
    dump_dir: str
    domain_code: str
    domain_name: str
    dump_file_interface: str
    dump_file_qc: str
    dump_file_qc_tables: str


@dataclass
class StepResult:
    step_number: int
    step_name: str
    success: bool
    message: str = ""
    sql_executed: str = ""
    error: str = ""
    start_time: str = ""
    elapsed: str = ""


# 版本默认配置
VERSION_DEFAULTS = {
    DeployVersion.V1: {
        "dump_interface": "DI_INTERFACE_ONE_78_BASE.DUMP",
        "dump_qc": "DI_QC_ONE_N_78_BASE.DUMP",
        "dump_qc_tables": "DI_QC_ONE_TABLES_78_BASE.DUMP",
        "source_interface": "DI_INTERFACE",
        "source_qc": "DI_QC",
        "source_ts_interface": "TBS_DI_INTERFACE",
        "source_ts_qc": "TBS_DI_QC",
    },
    DeployVersion.V2: {
        "dump_interface": "DI_INTERFACE_TWO_78_BASE.DUMP",
        "dump_qc": "DI_QC_TWO_N_78_BASE.DUMP",
        "dump_qc_tables": "DI_QC_TWO_TABLES_78_BASE.DUMP",
        "source_interface": "DI_INTERFACE",
        "source_qc": "DI_QC",
        "source_ts_interface": "TBS_DI_INTERFACE",
        "source_ts_qc": "TBS_DI_QC",
    },
    DeployVersion.V3: {
        "dump_interface": "DI_INTERFACE_THREE_78_BASE.DUMP",
        "dump_qc": "DI_QC_THREE_N_78_BASE.DUMP",
        "dump_qc_tables": "DI_QC_THREE_TABLES_78_BASE.DUMP",
        "source_interface": "DI_INTERFACE_FYBJ",
        "source_qc": "DI_QC_FYBJ",
        "source_ts_interface": "TBS_DI_INTERFACE_FYBJ",
        "source_ts_qc": "TBS_DI_QC_FYBJ",
    },
}


class DeployEngine:
    """部署流程引擎"""
    
    def __init__(self):
        self.deploy_id: Optional[str] = None
        self.config: Optional[DeployConfig] = None
        self.status: DeployStatus = DeployStatus.PENDING
        self.current_step: int = 0
        self.results: List[StepResult] = []
        self.on_step_complete: Optional[Callable] = None
        self.on_deploy_complete: Optional[Callable] = None
        self.on_deploy_failed: Optional[Callable] = None
        self._confirm_event: Optional[asyncio.Event] = None
        self._confirm_result: Optional[str] = None
    
    async def wait_for_confirmation(self, timeout: int = 300) -> str:
        """等待用户确认"""
        self._confirm_event = asyncio.Event()
        self._confirm_result = None
        
        try:
            await asyncio.wait_for(self._confirm_event.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            self._confirm_result = "skip"
        
        return self._confirm_result or "skip"
    
    def set_confirmation(self, result: str):
        """设置用户确认结果"""
        self._confirm_result = result
        if self._confirm_event:
            self._confirm_event.set()
    
    async def start_deploy(self, config: DeployConfig, deploy_id: str = None) -> str:
        """开始部署"""
        self.deploy_id = deploy_id or str(uuid.uuid4())
        self.config = config
        self.status = DeployStatus.RUNNING
        self.current_step = 0
        self.results = []
        self._start_time = time.time()  # 记录开始时间
        
        # 连接数据库
        await oracle_service.connect(
            host=config.db_host,
            port=config.db_port,
            sid=config.db_sid,
            username="sys",
            password=config.sys_password
        )
        
        try:
            await self._execute_all_steps()
            self.status = DeployStatus.COMPLETED
        except Exception as e:
            # 检查步骤6是否实际成功（通过查询数据库验证）
            step6_result = next((r for r in self.results if r.step_number == 6), None)
            if step6_result and step6_result.success:
                # 步骤6成功，其他步骤失败不算部署失败
                self.status = DeployStatus.COMPLETED
            else:
                self.status = DeployStatus.FAILED
        finally:
            oracle_service.close()
            await self._save_history()
        
        return self.deploy_id
    
    async def _save_history(self):
        """保存部署历史到数据库"""
        import aiosqlite
        from app.core.database import DB_PATH
        
        # 计算总用时
        total_elapsed = ""
        if hasattr(self, '_start_time') and self._start_time:
            elapsed = time.time() - self._start_time
            mins, secs = divmod(int(elapsed), 60)
            total_elapsed = f"{mins}分{secs}秒" if mins > 0 else f"{secs}秒"
        
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("""
                    INSERT OR REPLACE INTO deployments 
                    (deploy_id, version, access_party_name, access_party_code,
                     db_host, db_port, db_sid, business_user, qc_user, synonym_user,
                     tablespace_path, status, current_step, total_elapsed)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.deploy_id,
                    self.config.version.value if self.config else "",
                    self.config.access_party_name if self.config else "",
                    self.config.access_party_code if self.config else "",
                    self.config.db_host if self.config else "",
                    str(self.config.db_port) if self.config else "",
                    self.config.db_sid if self.config else "",
                    self.config.business_user if self.config else "",
                    self.config.qc_user if self.config else "",
                    self.config.synonym_user if self.config else "",
                    self.config.tablespace_path if self.config else "",
                    self.status.value,
                    self.current_step,
                    total_elapsed
                ))
                
                for r in self.results:
                    await db.execute("""
                        INSERT INTO deploy_logs 
                        (deploy_id, step_number, step_name, status, message, sql_executed)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        self.deploy_id,
                        r.step_number,
                        r.step_name,
                        "success" if r.success else "failed",
                        r.message,
                        r.sql_executed
                    ))
                
                await db.commit()
        except Exception as e:
            print(f"保存历史失败: {e}")
    
    async def _emit(self, step: StepResult):
        self.results.append(step)
        if self.on_step_complete:
            await self.on_step_complete(self.deploy_id, step)
    
    def _timed_result(self, start: float, **kwargs) -> StepResult:
        elapsed = time.time() - start
        mins, secs = divmod(int(elapsed), 60)
        kwargs["start_time"] = datetime.fromtimestamp(start).strftime("%H:%M:%S")
        kwargs["elapsed"] = f"{mins}分{secs}秒" if mins > 0 else f"{secs}秒"
        return StepResult(**kwargs)
    
    async def _execute_ssh_command(self, command: str, timeout: int = 300) -> tuple:
        """通过SSH执行远程命令"""
        import paramiko
        
        cfg = get_config()
        ssh_cfg = cfg.get("ssh", {})
        
        host = str(ssh_cfg.get("host", self.config.db_host))
        port = int(ssh_cfg.get("port", "22"))
        username = str(ssh_cfg.get("username", "root"))
        password = str(ssh_cfg.get("password", ""))
        key_file = str(ssh_cfg.get("key_file", ""))
        
        print(f"[SSH] Connecting to {host}:{port} as {username}")
        print(f"[SSH] Command: {command[:100]}...")
        
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
        try:
            if key_file and os.path.exists(key_file):
                client.connect(host, port=port, username=username, key_filename=key_file, timeout=30)
            else:
                client.connect(host, port=port, username=username, password=password, timeout=30)
            
            print(f"[SSH] Connected, executing command...")
            
            # 执行命令
            stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
            
            # 读取输出（impdp输出到stderr）
            err = stderr.read().decode('utf-8', errors='replace')
            out = stdout.read().decode('utf-8', errors='replace')
            
            # 等待命令完成
            exit_code = stdout.channel.recv_exit_status()
            print(f"[SSH] Exit code: {exit_code}")
            print(f"[SSH] Output length: {len(out)}")
            print(f"[SSH] Error length: {len(err)}")
            
            # impdp输出到stderr，合并到stdout
            combined = (out + err).strip()
            
            # exit code 0和5都算成功（5=completed with warnings）
            is_success = exit_code in [0, 5] or 'completed' in combined.lower()
            
            print(f"[SSH] Combined output length: {len(combined)}")
            if combined:
                print(f"[SSH] Output preview: {combined[:200]}")
            
            return exit_code if not is_success else 0, combined, ""
        except Exception as e:
            print(f"[SSH] Exception: {e}")
            return -1, "", str(e)
        finally:
            client.close()
    
    def _resolve_paths(self) -> tuple:
        """根据执行模式解析 dump目录 / 备份目录 / 表空间目录"""
        cfg = get_config()
        exec_cfg = cfg.get("exec", {})
        mode = exec_cfg.get("mode", "local")
        paths = cfg.get("paths", {})

        if mode == "docker":
            dump_dir = paths.get("dump_dir_docker", paths.get("dump_dir_linux", "/home/a/oracle-data/dump"))
            backup_dir = paths.get("backup_dir_docker", paths.get("backup_dir_linux", "/PHIMP/platformlib_bak"))
            ts_dir = paths.get("tablespace_dir_linux", "/u01/app/oracle/oradata/XE")
        elif mode == "ssh":
            dump_dir = paths.get("dump_dir_linux", "/home/a/oracle-data/dump")
            backup_dir = paths.get("backup_dir_linux", "/PHIMP/platformlib_bak")
            ts_dir = paths.get("tablespace_dir_linux", "/u01/app/oracle/oradata/XE")
        else:  # local
            if platform.system() == "Windows":
                dump_dir = paths.get("dump_dir_windows", "E:\\PHIMP\\dump")
                backup_dir = paths.get("backup_dir_windows", "E:\\PHIMP\\platformlib_bak")
                ts_dir = paths.get("tablespace_dir_windows", "E:\\app\\Administrator\\oradata\\orcl")
            else:
                dump_dir = paths.get("dump_dir_linux", "/home/a/oracle-data/dump")
                backup_dir = paths.get("backup_dir_linux", "/PHIMP/platformlib_bak")
                ts_dir = paths.get("tablespace_dir_linux", "/u01/app/oracle/oradata/XE")
        return dump_dir, backup_dir, ts_dir

    def _auto_detect_oracle_home_windows(self) -> str:
        """Windows 下自动探测 ORACLE_HOME，优先级：
        1) 从 PATH 中实际能找到的 impdp.exe/sqlplus.exe 反推（最可靠，
           代表当前真正会被调用的那个 Oracle）；
        2) 系统环境变量 ORACLE_HOME；
        3) 注册表 HKLM\SOFTWARE\Oracle\KEY_* 的 ORACLE_HOME；
        4) 最后才全盘扫描 C:/D:/E: 常见安装路径。
        返回空串表示探测失败。"""
        # 1) 从 PATH 中真实存在的 exe 反推（遍历 PATH 全部条目）
        for exe in ("impdp.exe", "sqlplus.exe", "oracle.exe"):
            for p in os.environ.get("PATH", "").split(os.pathsep):
                p = p.strip().rstrip(os.sep)
                if not p:
                    continue
                if os.path.exists(os.path.join(p, exe)):
                    home = os.path.dirname(p)
                    if os.path.basename(home).lower() == "bin":
                        home = os.path.dirname(home)
                    if os.path.exists(os.path.join(home, "bin", "impdp.exe")) or \
                       os.path.exists(os.path.join(home, "BIN", "impdp.exe")):
                        return home
        # 2) 系统环境变量
        env = os.environ.get("ORACLE_HOME", "").strip()
        if env and (os.path.exists(os.path.join(env, "bin", "impdp.exe")) or
                     os.path.exists(os.path.join(env, "BIN", "impdp.exe"))):
            return env
        # 3) 注册表 HKLM\SOFTWARE\Oracle\KEY_* 的 ORACLE_HOME
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Oracle") as key:
                for i in range(winreg.QueryInfoKey(key)[0]):
                    sub = winreg.EnumKey(key, i)
                    if sub.startswith("KEY_"):
                        with winreg.OpenKey(key, sub) as sk:
                            try:
                                val, _ = winreg.QueryValueEx(sk, "ORACLE_HOME")
                                if os.path.exists(os.path.join(val, "bin", "impdp.exe")) or \
                                   os.path.exists(os.path.join(val, "BIN", "impdp.exe")):
                                    return val
                            except OSError:
                                pass
        except OSError:
            pass
        # 4) 全盘扫描常见路径（最后兜底，多 Oracle 机器上可能非首选）
        for d in ("C:", "D:", "E:"):
            base = os.path.join(d, "app", "oracle", "product")
            if not os.path.isdir(base):
                continue
            for root, _dirs, _files in os.walk(base):
                if os.path.exists(os.path.join(root, "bin", "impdp.exe")) or \
                   os.path.exists(os.path.join(root, "BIN", "impdp.exe")):
                    return root
        return ""

    def _build_impdp_command(self, impdp_cmd: str) -> str:
        """构建impdp执行命令（local / docker / ssh 三模式）。

        关键：本地模式返回的是【不含 set/export 前缀的纯 impdp 命令】。
        因为后端进程在启动时调用过 oracledb.init_oracle_client(lib_dir=instantclient)，
        oracledb 会把 ORACLE_HOME 写进父进程的 os.environ（指向 instantclient），并污染 PATH。
        如果在命令字符串里用 `set ORACLE_HOME=...` 去覆盖，子进程 impdp 仍可能读取到父进程
        继承来的脏 ORACLE_HOME，从而报 UDI-00019（实测复现）。
        正确做法见 _execute_impdp：通过 subprocess 的 env= 参数，给 impdp 子进程传入一个
        【干净的、剔除 instantclient 且 ORACLE_HOME 指向真实 server home】的环境块。
        """
        cfg = get_config()
        exec_cfg = cfg.get("exec", {})
        mode = exec_cfg.get("mode", "local")
        docker_cfg = cfg.get("docker", {})
        ssh_cfg = cfg.get("ssh", {})

        oh_windows = exec_cfg.get("oracle_home_windows", "").strip()
        if not oh_windows:
            oh_windows = os.environ.get("ORACLE_HOME", "").strip()
        if platform.system() == "Windows" and not oh_windows:
            oh_windows = self._auto_detect_oracle_home_windows()
        oh_linux = exec_cfg.get("oracle_home_linux", "/u01/app/oracle/product/11.2.0/xe")

        # ---- Docker 模式（oracle11g 容器）----
        if mode == "docker":
            container = docker_cfg.get("container_name", "oracle11g")
            oracle_sid = docker_cfg.get("oracle_sid", "XE")
            nls = "AMERICAN_AMERICA.ZHS16GBK"
            inner = (f'export ORACLE_HOME={oh_linux} && '
                      f'export ORACLE_SID={oracle_sid} && '
                      f'export NLS_LANG={nls} && {impdp_cmd}')
            return f"docker exec {container} bash -c '{inner}'"

        # ---- SSH 模式（远程服务器）----
        if mode == "ssh" and ssh_cfg.get("host"):
            nls = "AMERICAN_AMERICA.ZHS16GBK"
            inner = (f'export ORACLE_HOME={oh_linux} && '
                     f'export NLS_LANG={nls} && {impdp_cmd}')
            return f"SSH:{inner}"

        # ---- 本地模式：返回纯 impdp 命令，环境由 _execute_impdp 通过 env= 注入 ----
        # Windows/Linux 通用，调用方负责准备干净 env（见 _build_clean_impdp_env）
        return impdp_cmd

    def _build_clean_impdp_env(self):
        """为本地 impdp 子进程构造干净环境块。

        解决 UDI-00019 的根因：后端父进程被 oracledb.init_oracle_client 注入了
        ORACLE_HOME=instantclient 且 PATH 前置了 instantclient；impdp 是 server 端工具，
        需要 server 的 ORACLE_HOME 及 rdbms/mesg/*.msb 消息文件。
        这里基于父进程环境复制一份，然后：
          1) 将 ORACLE_HOME 指向真实 server home（自动探测 / 配置 / 系统变量）；
          2) 把 server 的 bin 放到 PATH 最前面，并剔除所有 instantclient 目录；
          3) 设置 NLS_LANG。
        """
        cfg = get_config()
        exec_cfg = cfg.get("exec", {})
        nls = "AMERICAN_AMERICA.ZHS16GBK"

        # 复制当前环境（含后端继承来的所有变量）
        env = dict(os.environ)

        oh_windows = exec_cfg.get("oracle_home_windows", "").strip()
        if not oh_windows:
            oh_windows = os.environ.get("ORACLE_HOME", "").strip()
        if platform.system() == "Windows" and not oh_windows:
            oh_windows = self._auto_detect_oracle_home_windows()

        if platform.system() == "Windows":
            # 构造干净 PATH：server bin 在前，剔除 instantclient
            raw_path = os.environ.get("PATH", "")
            cleaned = []
            for p in raw_path.split(os.pathsep):
                p = p.strip().rstrip(os.sep)
                if not p:
                    continue
                pl = p.lower()
                if pl.endswith("instantclient") or "\\instantclient" in pl or "/instantclient" in pl:
                    continue
                cleaned.append(p)
            if oh_windows:
                server_bin = os.path.join(oh_windows, "bin")
                env["PATH"] = server_bin + os.pathsep + os.pathsep.join(cleaned)
                env["ORACLE_HOME"] = oh_windows
            else:
                # 实在探测不到：至少剔除 instantclient，避免残缺客户端
                env["PATH"] = os.pathsep.join(cleaned)
        else:
            # Linux 本地：用配置/系统 ORACLE_HOME，前置 bin
            oh_linux = exec_cfg.get("oracle_home_linux", "/u01/app/oracle/product/11.2.0/xe")
            if oh_linux:
                env["ORACLE_HOME"] = oh_linux
                raw_path = os.environ.get("PATH", "")
                env["PATH"] = os.path.join(oh_linux, "bin") + os.pathsep + raw_path

        env["NLS_LANG"] = nls
        return env

    async def _execute_impdp(self, cmd: str, timeout: int = 300) -> tuple:
        """执行impdp命令"""
        try:
            if cmd.startswith("SSH:"):
                # 通过SSH执行
                impdp_cmd = cmd[4:]
                full_cmd = f"export NLS_LANG=AMERICAN_AMERICA.ZHS16GBK && {impdp_cmd}"
                returncode, out, err = await self._execute_ssh_command(full_cmd, timeout)
                # 确保返回类型正确
                return int(returncode) if not isinstance(returncode, int) else returncode, str(out) if out else "", str(err) if err else ""
            else:
                # 本地执行：注入干净环境（彻底隔离后端被 oracledb 污染的 ORACLE_HOME/PATH）
                clean_env = self._build_clean_impdp_env()
                proc = await asyncio.create_subprocess_shell(
                    cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=clean_env
                )
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
                out = (stdout.decode('utf-8', errors='replace') + stderr.decode('utf-8', errors='replace')).strip()
                return proc.returncode, out, ""
        except Exception as e:
            return -1, "", str(e)
    
    async def _execute_all_steps(self):
        steps = [
            (3, "创建db_dump目录", self._step3, False),  # 重要但不决定成败
            (4, "创建用户和表空间", self._step4, False),  # 重要但不决定成败
            (5, "数据库配置修改", self._step5, False),  # 重要但不决定成败
            (6, "导入库结构", self._step6, True),   # 关键步骤：决定成败
            (7, "创建同义词", self._step7, False),  # 非关键步骤
            (8, "回收权限", self._step8, False),  # 非关键步骤
            (9, "设置默认值", self._step9, False),  # 非关键步骤
            (10, "重新编译存过", self._step10, False),  # 非关键步骤
            (12, "解锁表统计信息", self._step12, False),  # 非关键步骤
        ]
        
        step6_success = False
        failed_steps = []
        
        for step_num, step_name, step_func, is_critical in steps:
            self.current_step = step_num
            try:
                result = await step_func()
                await self._emit(result)
                
                # 记录步骤6的结果
                if step_num == 6:
                    step6_success = result.success
                
                if not result.success:
                    failed_steps.append(f"步骤{step_num}: {step_name}")
            except Exception as e:
                error_result = StepResult(
                    step_number=step_num,
                    step_name=step_name,
                    success=False,
                    message=str(e),
                    error=str(e)
                )
                await self._emit(error_result)
                failed_steps.append(f"步骤{step_num}: {step_name}")
                # 非关键步骤异常不中断，继续执行
        
        # 只有步骤6失败才算部署失败
        if not step6_success:
            raise Exception(f"关键步骤失败: 导入库结构")
    
    # ==================== 第三步 ====================
    async def _step3(self) -> StepResult:
        start = time.time()
        config = self.config
        cfg = get_config()
        
        # 根据执行模式解析目录路径（local/docker/ssh）
        dump_dir, backup_dir, _ = self._resolve_paths()
        # 允许用户在前端覆盖 dump_dir
        if config.dump_dir:
            dump_dir = config.dump_dir

        log = []

        # 创建dump目录对象
        sql = f"CREATE OR REPLACE DIRECTORY DB_DUMP AS '{dump_dir}'"
        try:
            await oracle_service.execute_sql_no_result(sql)
            log.append(f"OK | {sql}")
        except Exception as e:
            log.append(f"FAIL | {sql}\n  错误: {e}")

        # 创建备份目录对象
        sql = f"CREATE OR REPLACE DIRECTORY PLATFORMLIB_BAK AS '{backup_dir}'"
        try:
            await oracle_service.execute_sql_no_result(sql)
            log.append(f"OK | {sql}")
        except Exception as e:
            log.append(f"FAIL | {sql}\n  错误: {e}")

        # 注：dump_user 目录授权已移入 _step4（按需对实际业务/校验用户授权），
        # 此处不再硬编码 GRANT ... TO dump_user，避免 ORA-01917（用户不存在）。
        
        ok = all(l.startswith("OK") for l in log)
        return self._timed_result(start, step_number=3, step_name="创建db_dump目录", success=ok,
                                  message="目录已创建",
                                  sql_executed="\n".join(log),
                                  error="" if ok else "\n".join(l for l in log if l.startswith("FAIL")))
    
    # ==================== 第四步 ====================
    async def _step4(self) -> StepResult:
        start = time.time()
        config = self.config
        cfg = get_config()
        # 表空间文件目录：优先用前端填写的，其次按执行模式解析
        _, _, ts_path = self._resolve_paths()
        if config.tablespace_path:
            ts_path = config.tablespace_path
        log = []
        
        async def run(sql):
            try:
                await oracle_service.execute_sql_no_result(sql)
                log.append(f"OK | {sql}")
            except Exception as e:
                log.append(f"FAIL | {sql}\n  错误: {e}")
        
        # 检查并清理损坏的表空间
        for user in [config.business_user, config.qc_user, config.synonym_user]:
            if not user:
                continue
            ts_name = f"TBS_{user.upper()}"
            try:
                result = await oracle_service.execute_sql(
                    "SELECT COUNT(*) as cnt FROM dba_tablespaces WHERE tablespace_name = :1",
                    {"1": ts_name}
                )
                if result and result[0]["CNT"] > 0:
                    # 检查数据文件是否存在
                    files = await oracle_service.execute_sql(
                        "SELECT file_name FROM dba_data_files WHERE tablespace_name = :1",
                        {"1": ts_name}
                    )
                    if files:
                        missing = False
                        for f in files:
                            if not os.path.exists(f["FILE_NAME"]):
                                missing = True
                                break
                        if missing:
                            await run(f"DROP TABLESPACE {ts_name} INCLUDING CONTENTS AND DATAFILES")
            except:
                pass
        
        # 创建业务用户表空间
        ts_biz = f"TBS_{config.business_user.upper()}"
        if not await oracle_service.check_tablespace_exists(ts_biz):
            ts_cfg = cfg.get("tablespace", {})
            initial = ts_cfg.get("initial_size", 100)
            next_size = ts_cfg.get("next_size", 50)
            max_size = ts_cfg.get("max_size", 2)
            file_count = ts_cfg.get("file_count", 2)
            datafiles = ", ".join([f"'{ts_path}/{ts_biz}_0{i}.dbf' SIZE {initial}M AUTOEXTEND ON NEXT {next_size}M MAXSIZE {max_size}G" for i in range(1, file_count + 1)])
            await run(f"CREATE TABLESPACE {ts_biz} LOGGING DATAFILE {datafiles} EXTENT MANAGEMENT LOCAL SEGMENT SPACE MANAGEMENT AUTO")
        
        # 创建校验库用户表空间
        ts_qc = f"TBS_{config.qc_user.upper()}"
        if not await oracle_service.check_tablespace_exists(ts_qc):
            ts_cfg = cfg.get("tablespace", {})
            initial = ts_cfg.get("initial_size", 100)
            next_size = ts_cfg.get("next_size", 50)
            max_size = ts_cfg.get("max_size", 2)
            file_count = ts_cfg.get("file_count", 2)
            datafiles = ", ".join([f"'{ts_path}/{ts_qc}_0{i}.dbf' SIZE {initial}M AUTOEXTEND ON NEXT {next_size}M MAXSIZE {max_size}G" for i in range(1, file_count + 1)])
            await run(f"CREATE TABLESPACE {ts_qc} LOGGING DATAFILE {datafiles} EXTENT MANAGEMENT LOCAL SEGMENT SPACE MANAGEMENT AUTO")
        
        # 业务用户
        if not await oracle_service.check_user_exists(config.business_user):
            await run(f"CREATE USER {config.business_user} IDENTIFIED BY {config.business_password} DEFAULT TABLESPACE {ts_biz} TEMPORARY TABLESPACE TEMP")
        
        # 授权业务用户目录权限
        await run(f"GRANT READ,WRITE ON DIRECTORY DB_DUMP TO {config.business_user}")
        await run(f"GRANT READ,WRITE ON DIRECTORY PLATFORMLIB_BAK TO {config.business_user}")
        
        # 校验库用户
        if not await oracle_service.check_user_exists(config.qc_user):
            await run(f"CREATE USER {config.qc_user} IDENTIFIED BY {config.qc_password} DEFAULT TABLESPACE {ts_qc} TEMPORARY TABLESPACE TEMP")
        
        # 授权校验库用户目录权限
        await run(f"GRANT READ,WRITE ON DIRECTORY DB_DUMP TO {config.qc_user}")
        await run(f"GRANT READ,WRITE ON DIRECTORY PLATFORMLIB_BAK TO {config.qc_user}")
        
        # 授权
        for user in [config.business_user, config.qc_user]:
            await run(f"GRANT CONNECT,RESOURCE,DBA TO {user}")
            await run(f"GRANT IMP_FULL_DATABASE TO {user}")
            await run(f"GRANT EXP_FULL_DATABASE TO {user}")
        
        # 同义词用户
        if config.synonym_user:
            ts_syn = f"TBS_{config.synonym_user.upper()}"
            if not await oracle_service.check_tablespace_exists(ts_syn):
                await run(f"CREATE TABLESPACE {ts_syn} LOGGING DATAFILE '{ts_path}/{ts_syn}_01.dbf' SIZE 500M AUTOEXTEND ON NEXT 100M MAXSIZE UNLIMITED")
            
            if not await oracle_service.check_user_exists(config.synonym_user):
                await run(f"CREATE USER {config.synonym_user} IDENTIFIED BY {config.synonym_password} DEFAULT TABLESPACE {ts_syn} TEMPORARY TABLESPACE TEMP")
            
            await run(f"GRANT CONNECT,RESOURCE TO {config.synonym_user}")
        
        fail_count = sum(1 for l in log if l.startswith("FAIL"))
        ok = fail_count < len(log) * 0.1  # 允许10%失败
        
        return self._timed_result(start, step_number=4, step_name="创建用户和表空间", success=ok,
                                  message=f"执行 {len(log)} 条, 失败 {fail_count} 条",
                                  sql_executed="\n".join(log),
                                  error="\n".join(l for l in log if l.startswith("FAIL")))
    
    # ==================== 第五步 ====================
    async def _step5(self) -> StepResult:
        start = time.time()
        log = []
        
        for sql in [
            "ALTER PROFILE DEFAULT LIMIT PASSWORD_LIFE_TIME UNLIMITED",
            "ALTER PROFILE DEFAULT LIMIT FAILED_LOGIN_ATTEMPTS UNLIMITED",
            "ALTER SYSTEM SET processes=1000 SCOPE=spfile",
            "ALTER SYSTEM SET sessions=1105 SCOPE=spfile",
            "ALTER SYSTEM SET deferred_segment_creation = false"
        ]:
            try:
                await oracle_service.execute_sql_no_result(sql)
                log.append(f"OK | {sql}")
            except Exception as e:
                log.append(f"FAIL | {sql}\n  错误: {e}")
        
        ok = all(l.startswith("OK") for l in log)
        return self._timed_result(start, step_number=5, step_name="数据库配置修改", success=ok,
                                  message="参数已修改(需重启数据库生效)",
                                  sql_executed="\n".join(log),
                                  error="" if ok else "\n".join(l for l in log if l.startswith("FAIL")))
    
    # ==================== 第六步 ====================
    async def _step6(self) -> StepResult:
        start = time.time()
        config = self.config
        defaults = VERSION_DEFAULTS[config.version]
        ts_biz = f"TBS_{config.business_user.upper()}"
        ts_qc = f"TBS_{config.qc_user.upper()}"
        
        # 检查是否已导入过
        existing_tables = await oracle_service.execute_sql(
            "SELECT COUNT(*) as cnt FROM dba_tables WHERE owner = :1",
            {"1": config.business_user.upper()}
        )
        table_count = existing_tables[0]["CNT"] if existing_tables else 0
        
        if table_count > 0:
            # 需要用户确认
            if self.on_step_complete:
                await self.on_step_complete(self.deploy_id, StepResult(
                    step_number=6, step_name="导入库结构", success=True,
                    message=f"已有{table_count}张表，等待用户确认是否覆盖导入"
                ))
            
            # 等待用户确认
            action = await self.wait_for_confirmation(timeout=300)
            
            if action == "skip":
                return self._timed_result(start, step_number=6, step_name="导入库结构", success=True,
                                          message=f"用户跳过导入（已有 {table_count} 张表）",
                                          sql_executed="-- 用户选择跳过")
            # action == "overwrite" 继续执行
        
        cmds = [
            ("业务库结构导入", f"impdp {config.business_user}/{config.business_password} DIRECTORY=DB_DUMP DUMPFILE={config.dump_file_interface} LOGFILE=IMPDP_{config.business_user.upper()}.LOG REMAP_SCHEMA={defaults['source_interface']}:{config.business_user} REMAP_TABLESPACE={defaults['source_ts_interface']}:{ts_biz} TABLE_EXISTS_ACTION=REPLACE"),
            ("校验库结构导入", f"impdp {config.qc_user}/{config.qc_password} DIRECTORY=DB_DUMP DUMPFILE={config.dump_file_qc} LOGFILE=IMPDP_{config.qc_user.upper()}.LOG REMAP_SCHEMA={defaults['source_qc']}:{config.qc_user} REMAP_TABLESPACE={defaults['source_ts_qc']}:{ts_qc} TABLE_EXISTS_ACTION=REPLACE"),
            ("校验基础数据导入", f"impdp {config.qc_user}/{config.qc_password} DIRECTORY=DB_DUMP TABLE_EXISTS_ACTION=REPLACE EXCLUDE=TABLE_STATISTICS DUMPFILE={config.dump_file_qc_tables} LOGFILE=IMPDP_{config.qc_user.upper()}_TABLES.LOG REMAP_SCHEMA={defaults['source_qc']}:{config.qc_user} REMAP_TABLESPACE={defaults['source_ts_qc']}:{ts_qc}"),
        ]
        
        log = []
        for i, (desc, cmd) in enumerate(cmds, 1):
            if self.on_step_complete:
                await self.on_step_complete(self.deploy_id, StepResult(
                    step_number=6, step_name="导入库结构", success=True,
                    message=f"正在执行 ({i}/{len(cmds)}): {desc}",
                    start_time=datetime.fromtimestamp(start).strftime("%H:%M:%S")
                ))
            
            exec_cmd = self._build_impdp_command(cmd)
            try:
                returncode, out, _ = await self._execute_impdp(exec_cmd, timeout=300)
                
                is_success = returncode == 0 or 'completed' in out.lower()
                
                if is_success:
                    log.append(f"OK | {desc}\n  命令: {cmd}")
                else:
                    log.append(f"WARN | {desc}\n  命令: {cmd}\n  输出: {out[:500]}")
            except Exception as e:
                log.append(f"WARN | {desc}\n  命令: {cmd}\n  错误: {e}")
        
        # 验证导入结果
        verify_log = []
        total_tables = 0
        for user, label in [(config.business_user, "业务库"), (config.qc_user, "校验库")]:
            result = await oracle_service.execute_sql(
                "SELECT COUNT(*) as cnt FROM dba_tables WHERE owner = :1",
                {"1": user.upper()}
            )
            count = result[0]["CNT"] if result else 0
            total_tables += count
            verify_log.append(f"{label}: {count} 张表")
        
        log.append("\n=== 导入结果统计 ===")
        log.extend(verify_log)
        
        # 只要有表被导入就算成功
        import_success = total_tables > 0
        
        return self._timed_result(start, step_number=6, step_name="导入库结构", success=import_success,
                                  message=f"导入完成. {'; '.join(verify_log)}",
                                  sql_executed="\n".join(log))
    
    # ==================== 第七步 ====================
    async def _step7(self) -> StepResult:
        start = time.time()
        config = self.config
        log = []
        
        if not config.synonym_user:
            return self._timed_result(start, step_number=7, step_name="创建同义词", success=True,
                                      message="同义词用户为空，跳过",
                                      sql_executed="-- 同义词用户为空，跳过")
        
        # 生成并执行授权
        grant_stmts = await oracle_service.generate_grant_statements(config.business_user, config.synonym_user)
        grant_ok = 0
        grant_fail = 0
        for sql in grant_stmts:
            try:
                await oracle_service.execute_sql_no_result(sql)
                log.append(f"OK | {sql}")
                grant_ok += 1
            except Exception as e:
                log.append(f"FAIL | {sql}\n  错误: {e}")
                grant_fail += 1
        
        # 生成并执行同义词
        synonym_stmts = await oracle_service.generate_synonym_statements(config.business_user, config.synonym_user)
        syn_ok = 0
        syn_fail = 0
        for sql in synonym_stmts:
            try:
                await oracle_service.execute_sql_no_result(sql)
                log.append(f"OK | {sql}")
                syn_ok += 1
            except Exception as e:
                log.append(f"FAIL | {sql}\n  错误: {e}")
                syn_fail += 1
        
        total_fail = grant_fail + syn_fail
        ok = total_fail < (grant_ok + syn_ok + total_fail) * 0.5  # 允许50%失败
        
        return self._timed_result(start, step_number=7, step_name="创建同义词", success=ok,
                                  message=f"授权: {grant_ok}成功/{grant_fail}失败, 同义词: {syn_ok}成功/{syn_fail}失败",
                                  sql_executed="\n".join(log),
                                  error="" if ok else f"失败数过多: {total_fail}")
    
    # ==================== 第八步 ====================
    async def _step8(self) -> StepResult:
        start = time.time()
        config = self.config
        log = []
        
        for priv in ["IMP_FULL_DATABASE", "EXP_FULL_DATABASE"]:
            sql = f"REVOKE {priv} FROM {config.business_user}"
            try:
                await oracle_service.execute_sql_no_result(sql)
                log.append(f"OK | {sql}")
            except Exception as e:
                err_msg = str(e)
                if "ORA-01951" in err_msg or "privilege" in err_msg.lower():
                    log.append(f"OK | {sql} (权限不存在，跳过)")
                else:
                    log.append(f"FAIL | {sql}\n  错误: {e}")
        
        ok = all(l.startswith("OK") for l in log)
        return self._timed_result(start, step_number=8, step_name="回收权限", success=ok,
                                  message="权限已回收",
                                  sql_executed="\n".join(log),
                                  error="" if ok else "\n".join(l for l in log if l.startswith("FAIL")))
    
    # ==================== 第九步 ====================
    async def _step9(self) -> StepResult:
        start = time.time()
        config = self.config
        log = []
        fail_count = 0
        
        for col, val in [("DOMAIN_CODE", config.domain_code), ("DOMAIN_NAME", config.domain_name)]:
            result = await oracle_service.execute_sql(
                "SELECT table_name FROM dba_tab_columns WHERE owner = :1 AND column_name = :2 AND data_type = 'VARCHAR2'",
                {"1": config.business_user.upper(), "2": col}
            )
            
            if result:
                for row in result:
                    sql = f"ALTER TABLE {config.business_user}.{row['TABLE_NAME']} MODIFY {col} DEFAULT '{val}'"
                    try:
                        await oracle_service.execute_sql_no_result(sql)
                        log.append(f"OK | {sql}")
                    except Exception as e:
                        log.append(f"FAIL | {sql}\n  错误: {e}")
                        fail_count += 1
        
        ok = fail_count < len(log) if log else True
        return self._timed_result(start, step_number=9, step_name="设置默认值", success=ok,
                                  message=f"修改 {len(log) - fail_count} 个表",
                                  sql_executed="\n".join(log),
                                  error="" if ok else f"{fail_count} 个表修改失败")
    
    # ==================== 第十步 ====================
    async def _step10(self) -> StepResult:
        start = time.time()
        config = self.config
        log = []
        
        # 创建STRSPLIT_TYPE类型
        try:
            sql = """CREATE OR REPLACE TYPE STRSPLIT_TYPE AS TABLE OF VARCHAR2(4000)"""
            await oracle_service.execute_sql_no_result(sql)
            log.append(f"OK | 创建STRSPLIT_TYPE类型")
        except Exception as e:
            log.append(f"FAIL | 创建STRSPLIT_TYPE类型\n  错误: {e}")
        
        # 编译无效对象
        result = await oracle_service.execute_sql(
            "SELECT owner, object_name, object_type FROM dba_objects WHERE owner = :1 AND status = 'INVALID'",
            {"1": config.business_user.upper()}
        )
        
        compiled = 0
        failed = 0
        if result:
            for row in result:
                obj_type = row["OBJECT_TYPE"]
                obj_name = row["OBJECT_NAME"]
                owner = row["OWNER"]
                
                if obj_type == "PACKAGE BODY":
                    sql = f"ALTER {obj_type} {owner}.{obj_name} COMPILE BODY"
                else:
                    sql = f"ALTER {obj_type} {owner}.{obj_name} COMPILE"
                
                try:
                    await oracle_service.execute_sql_no_result(sql)
                    log.append(f"OK | {sql}")
                    compiled += 1
                except Exception as e:
                    log.append(f"FAIL | {sql}\n  错误: {e}")
                    failed += 1
        
        # 重新编译存储过程（使用DBA_OBJECTS查找无效对象）
        result = await oracle_service.execute_sql(
            "SELECT object_name FROM dba_objects WHERE owner = :1 AND object_type = 'PROCEDURE' AND status = 'INVALID'",
            {"1": config.business_user.upper()}
        )
        
        if result:
            for row in result:
                sql = f"ALTER PROCEDURE {config.business_user}.{row['OBJECT_NAME']} COMPILE"
                try:
                    await oracle_service.execute_sql_no_result(sql)
                    log.append(f"OK | {sql}")
                    compiled += 1
                except Exception as e:
                    log.append(f"FAIL | {sql}\n  错误: {e}")
                    failed += 1
        
        ok = failed < compiled + failed if (compiled + failed) > 0 else True
        return self._timed_result(start, step_number=10, step_name="重新编译存过", success=ok,
                                  message=f"编译 {compiled} 个, 失败 {failed} 个",
                                  sql_executed="\n".join(log),
                                  error="" if ok else f"{failed} 个编译失败")
    
    # ==================== 第十二步 ====================
    async def _step12(self) -> StepResult:
        start = time.time()
        config = self.config
        log = []
        
        # 只查询实际存在的表的统计信息
        result = await oracle_service.execute_sql("""
            SELECT DISTINCT a.owner, a.table_name FROM DBA_TAB_STATISTICS a
            WHERE a.stattype_locked IN ('ALL', 'DATA', 'CACHE')
            AND a.owner = :1
        """, {"1": config.business_user.upper()})
        
        if not result:
            return self._timed_result(start, step_number=12, step_name="解锁表统计信息", success=True,
                                      message="无锁定统计信息，跳过",
                                      sql_executed="-- 无锁定统计信息")
        
        unlocked = 0
        skipped = 0
        failed = 0
        
        for row in result:
            # 先检查表是否存在
            check = await oracle_service.execute_sql(
                "SELECT COUNT(*) as cnt FROM dba_tables WHERE owner = :1 AND table_name = :2",
                {"1": row["OWNER"], "2": row["TABLE_NAME"]}
            )
            
            if not check or check[0]["CNT"] == 0:
                log.append(f"SKIP | {row['OWNER']}.{row['TABLE_NAME']} (表不存在)")
                skipped += 1
                continue
            
            owner = row['OWNER']
            table = row['TABLE_NAME']
            sql = f"BEGIN dbms_stats.unlock_table_stats(ownname => '\"{owner}\"', tabname => '\"{table}\"'); END;"
            
            try:
                await oracle_service.execute_sql_no_result(sql)
                log.append(f"OK | {sql}")
                unlocked += 1
            except Exception as e:
                log.append(f"FAIL | {sql}\n  错误: {e}")
                failed += 1
        
        ok = failed < (unlocked + failed) if (unlocked + failed) > 0 else True
        return self._timed_result(start, step_number=12, step_name="解锁表统计信息", success=ok,
                                  message=f"解锁 {unlocked}, 跳过 {skipped}, 失败 {failed}",
                                  sql_executed="\n".join(log),
                                  error="" if ok else f"{failed} 个解锁失败")


# 全局实例
deploy_engine = DeployEngine()
