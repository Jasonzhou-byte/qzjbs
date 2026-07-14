"""调试脚本：复现后端 spawn impdp 的真实环境，定位 UDI-00019 根因。"""
import os
import sys
import asyncio

# 1) 模拟 start.bat：把 instantclient 前置到 PATH
HERE = os.path.dirname(os.path.abspath(__file__))
ic = os.path.join(HERE, "instantclient")
os.environ["PATH"] = ic + os.pathsep + os.environ.get("PATH", "")
print("AFTER start.bat PATH first entry:", os.environ["PATH"].split(os.pathsep)[0])

# 2) 模拟 oracle_service 的 init_oracle_client
import oracledb
try:
    oracledb.init_oracle_client(lib_dir=ic)
    print("init_oracle_client OK")
except Exception as e:
    print("init_oracle_client err:", e)

print("ORACLE_HOME in env:", repr(os.environ.get("ORACLE_HOME")))

# 3) 复现 _build_impdp_command 的逻辑（与 deploy_engine 一致）
def auto_detect():
    for exe in ("impdp.exe", "sqlplus.exe", "oracle.exe"):
        for p in os.environ.get("PATH", "").split(os.pathsep):
            p = p.strip().rstrip(os.sep)
            if not p:
                continue
            if os.path.exists(os.path.join(p, exe)):
                home = os.path.dirname(p)
                if os.path.basename(home).lower() == "bin":
                    home = os.path.dirname(home)
                if os.path.exists(os.path.join(home, "bin", "impdp.exe")):
                    return home
    return ""

oh = auto_detect()
print("auto_detect ORACLE_HOME:", repr(oh))

# 构造干净 PATH（剔除 instantclient）
raw = os.environ.get("PATH", "")
cleaned = []
for p in raw.split(os.pathsep):
    p = p.strip().rstrip(os.sep)
    if not p:
        continue
    pl = p.lower()
    if pl.endswith("instantclient") or "\\instantclient" in pl or "/instantclient" in pl:
        continue
    cleaned.append(p)
server_bin = os.path.join(oh, "bin") if oh else ""
new_path = (server_bin + os.pathsep + os.pathsep.join(cleaned)) if oh else os.pathsep.join(cleaned)
prefix = (f'set ORACLE_HOME={oh} && set PATH={new_path} && ') if oh else ''
impdp_cmd = "impdp help=yes"
exec_cmd = f'cmd /c "{prefix}set NLS_LANG=AMERICAN_AMERICA.ZHS16GBK && {impdp_cmd}"'
print("EXEC_CMD:", exec_cmd)

async def run():
    # 测试1：用 cmd /c 内 set（当前方式）
    proc = await asyncio.create_subprocess_shell(
        exec_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    combined = (out.decode('utf-8', errors='replace') + err.decode('utf-8', errors='replace')).strip()
    print("=== TEST1 (cmd /c set) RETURNCODE:", proc.returncode)
    print("TEST1 OUTPUT:", combined[:400])

    # 测试2：用 env= 显式传干净环境（绕过继承）
    clean_env = dict(os.environ)
    if oh:
        clean_env["ORACLE_HOME"] = oh
    # 剔除 instantclient，server bin 置顶
    raw = os.environ.get("PATH", "")
    cleaned = []
    for p in raw.split(os.pathsep):
        p = p.strip().rstrip(os.sep)
        if not p:
            continue
        pl = p.lower()
        if pl.endswith("instantclient") or "\\instantclient" in pl or "/instantclient" in pl:
            continue
        cleaned.append(p)
    clean_env["PATH"] = (os.path.join(oh, "bin") + os.pathsep + os.pathsep.join(cleaned)) if oh else os.pathsep.join(cleaned)
    clean_env["NLS_LANG"] = "AMERICAN_AMERICA.ZHS16GBK"
    proc2 = await asyncio.create_subprocess_shell(
        "impdp help=yes",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=clean_env,
    )
    out2, err2 = await proc2.communicate()
    combined2 = (out2.decode('utf-8', errors='replace') + err2.decode('utf-8', errors='replace')).strip()
    print("=== TEST2 (env=) RETURNCODE:", proc2.returncode)
    print("TEST2 OUTPUT:", combined2[:400])

asyncio.run(run())
