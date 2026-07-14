"""
Oracle数据库服务 - 连接 Oracle 11g 前置机（使用 Thick 模式）
Thick 模式需 instantclient（项目自带 19c 版本，兼容 11g 服务端）；
Thin 模式（纯 Python）不支持 11g，会报 DPY-3010。
"""
import os
import sys
from typing import Optional, List, Dict
import oracledb


def _init_oracle_client():
    """初始化 oracledb 客户端。

    重要：本项目面向 Oracle 11g 前置机。oracledb 的 THIN 模式（纯 Python）
    要求服务端 12.1+，连 11g 会报 DPY-3010；因此 11g 场景必须用 THICK 模式，
    并加载一个 19c 的 instantclient（项目自带 instantclient/ 目录，兼容 11g 服务端）。

    策略：
      - 配置 oracle.thin_mode=true -> 用 thin（适用于 12.1+ 服务端）；
      - 配置 oracle.thin_mode=false（默认，适用于 11g）-> 用 thick，加载
        oracle.instant_client_path；若该路径为空或不存在，则自动回退到
        项目根目录下的 instantclient/（跨平台自动识别）。

    注意：init_oracle_client 只能调用一次，且必须在首次 connect 之前完成。
    """
    try:
        from app.core.config import get_config
        cfg = get_config()
        thin = cfg.get("oracle", {}).get("thin_mode", False)
    except Exception:
        thin = False

    if thin:
        # thin 模式无需初始化即可直接 connect
        print("OK: oracledb using THIN mode (no Oracle Client library required)")
        return True

    # thick 模式：加载 instantclient（兼容 11g 服务端）
    import os
    client_dir = ""
    try:
        from app.core.config import get_config as _gc
        client_dir = _gc().get("oracle", {}).get("instant_client_path", "")
    except Exception:
        client_dir = ""

    # 自动回退：若配置路径无效，则尝试项目根目录下的 instantclient
    if not (client_dir and os.path.exists(os.path.join(client_dir, "oci.dll"))):
        candidates = []
        # 项目根目录（backend 的上两级）：.../qzjbs/instantclient
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        candidates.append(os.path.join(project_root, "instantclient"))
        # Windows 常见安装位置
        if sys.platform.startswith("win"):
            candidates.append(r"C:\oracle\instantclient")
        for c in candidates:
            if os.path.exists(os.path.join(c, "oci.dll")):
                client_dir = c
                break

    if client_dir and os.path.exists(os.path.join(client_dir, "oci.dll")):
        try:
            oracledb.init_oracle_client(lib_dir=client_dir)
            print(f"OK: oracledb THICK mode from {client_dir}")
            return True
        except Exception as e:
            if "already been called" in str(e):
                return True
            print(f"Warning: thick init failed: {e}")
    print("Warning: oracledb THICK mode requested but no valid instantclient found, "
          "connection to 11g may fail with DPY-3010. Set oracle.instant_client_path correctly.")
    return True


# 初始化Oracle客户端
_oracle_initialized = _init_oracle_client()


class OracleService:
    """Oracle数据库操作服务"""
    
    def __init__(self):
        self.connection = None
        self.cursor = None
    
    async def connect(self, host: str, port: int, sid: str,
                      username: str = "sys", password: str = "",
                      mode: int = None) -> bool:
        """连接到Oracle数据库"""
        try:
            if mode is None:
                # SYS用户必须用SYSDBA模式
                if username.upper() == "SYS":
                    mode = oracledb.SYSDBA
                else:
                    mode = 0
            
            # 11g 服务端必须用 thick 模式（thin 会报 DPY-3010）。
            # 使用 makedsn 构造 SID 连接描述符，兼容 SYSDBA 等特权模式。
            dsn = oracledb.makedsn(host, port, sid=sid)
            self.connection = oracledb.connect(
                user=username,
                password=password,
                dsn=dsn,
                mode=mode
            )
            self.cursor = self.connection.cursor()
            return True
        except Exception as e:
            raise ConnectionError(f"Oracle连接失败: {str(e)}")
    
    async def execute_sql(self, sql: str, params: Optional[Dict] = None) -> Optional[List[Dict]]:
        """执行SQL语句"""
        if not self.cursor:
            raise ConnectionError("未连接到数据库")
        try:
            self.cursor.execute(sql, params or {})
            if sql.strip().upper().startswith("SELECT"):
                columns = [desc[0] for desc in self.cursor.description]
                rows = self.cursor.fetchall()
                return [dict(zip(columns, row)) for row in rows]
            else:
                self.connection.commit()
                return None
        except Exception as e:
            self.connection.rollback()
            raise Exception(f"SQL执行失败: {str(e)}")
    
    async def execute_sql_no_result(self, sql: str):
        """执行SQL不返回结果"""
        if not self.cursor:
            raise ConnectionError("未连接到数据库")
        try:
            self.cursor.execute(sql)
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            raise Exception(f"SQL执行失败: {str(e)}")
    
    async def check_user_exists(self, username: str) -> bool:
        result = await self.execute_sql(
            "SELECT COUNT(*) as cnt FROM dba_users WHERE username = :1",
            {"1": username.upper()}
        )
        return result[0]["CNT"] > 0
    
    async def check_tablespace_exists(self, tablespace_name: str) -> bool:
        result = await self.execute_sql(
            "SELECT COUNT(*) as cnt FROM dba_tablespaces WHERE tablespace_name = :1",
            {"1": tablespace_name.upper()}
        )
        return result[0]["CNT"] > 0
    
    async def get_db_version(self) -> str:
        result = await self.execute_sql("SELECT BANNER FROM v$version WHERE ROWNUM = 1")
        return result[0]["BANNER"] if result else "Unknown"
    
    async def get_db_info(self) -> Dict:
        info = {}
        try:
            r = await self.execute_sql("SELECT instance_name FROM v$instance")
            if r: info["instance_name"] = r[0]["INSTANCE_NAME"]
            r = await self.execute_sql("SELECT name FROM v$database")
            if r: info["database_name"] = r[0]["NAME"]
            r = await self.execute_sql("SELECT value FROM v$parameter WHERE name = 'service_names'")
            if r: info["service_names"] = r[0]["VALUE"]
        except:
            pass
        return info
    
    async def generate_grant_statements(self, source_user: str, target_user: str) -> list:
        """生成授权语句"""
        result = await self.execute_sql(
            "SELECT table_name FROM dba_tables WHERE owner = :1",
            {"1": source_user.upper()}
        )
        stmts = []
        if result:
            for row in result:
                table = row["TABLE_NAME"]
                stmts.append(f"GRANT SELECT,DELETE,INSERT,UPDATE ON {source_user}.{table} TO {target_user}")
        return stmts
    
    async def generate_synonym_statements(self, source_user: str, target_user: str) -> list:
        """生成同义词语句"""
        result = await self.execute_sql(
            "SELECT table_name FROM dba_tables WHERE owner = :1",
            {"1": source_user.upper()}
        )
        stmts = []
        if result:
            for row in result:
                table = row["TABLE_NAME"]
                stmts.append(f"CREATE OR REPLACE SYNONYM {target_user}.{table} FOR {source_user}.{table}")
        return stmts
    
    def close(self):
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()


# 全局实例
oracle_service = OracleService()
