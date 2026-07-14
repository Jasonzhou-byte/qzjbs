"""最终验证：复用 deploy_engine 的真实逻辑（env= 注入干净环境）。"""
import os, sys, asyncio
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend"))

# 模拟 start.bat：instantclient 前置 + oracledb.init_oracle_client（复现脏环境）
HERE = os.path.dirname(os.path.abspath(__file__))
ic = os.path.join(HERE, "instantclient")
os.environ["PATH"] = ic + os.pathsep + os.environ.get("PATH", "")
import oracledb
oracledb.init_oracle_client(lib_dir=ic)
print("脏环境已复现：ORACLE_HOME =", repr(os.environ.get("ORACLE_HOME")))

from app.services.deploy_engine import DeployEngine
eng = DeployEngine.__new__(DeployEngine)  # 不触发 __init__

# 模拟本地 Windows 的 _build_impdp_command 返回（纯命令）
print("auto ORACLE_HOME:", eng._auto_detect_oracle_home_windows())
clean_env = eng._build_clean_impdp_env()
print("clean ORACLE_HOME:", clean_env.get("ORACLE_HOME"))
print("clean PATH first:", clean_env["PATH"].split(os.pathsep)[0])
print("instantclient in PATH:", any("instantclient" in p.lower() for p in clean_env["PATH"].split(os.pathsep)))

async def run():
    proc = await asyncio.create_subprocess_shell(
        "impdp DI_INTERFACE_XNSDYRMYY/x DIRECTORY=DB_DUMP DUMPFILE=x.DUMP REMAP_SCHEMA=a:b TABLE_EXISTS_ACTION=REPLACE",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=clean_env,
    )
    out, err = await proc.communicate()
    combined = (out.decode('utf-8', errors='replace') + err.decode('utf-8', errors='replace')).strip()
    print("RETURNCODE:", proc.returncode)
    print("OUTPUT head:", combined[:300])

asyncio.run(run())
