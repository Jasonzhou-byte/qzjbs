# Pre-deployment Automation System - Windows Complete Version

## Quick Start

### Step 1: Extract

Extract the zip file to any folder

### Step 2: Setup (First Time)

Double-click `setup.bat` to install dependencies

### Step 3: Start

Double-click `start.bat` to start the system

Browser will open http://localhost:8000

## Contents

| Item | Description |
|------|-------------|
| `python/` | Python 3.11 portable runtime |
| `backend/` | Backend code |
| `frontend/dist/` | Frontend build files |
| `instantclient/` | Oracle Instant Client 19c |
| `offline_packages/python/` | Python dependency packages |
| `setup.bat` | One-click setup |
| `start.bat` | Start system |

## Features

- No Python installation required
- No Oracle client installation required
- All dependencies included
- One-click setup

## FAQ

### Q: setup.bat failed

A: Check internet connection or run as administrator

### Q: Oracle connection failed - DPY-3010 / DPY-6005

A: 该错误表示 oracledb 的 thin 模式不支持目标 Oracle 服务端版本（11g 等旧版）。
   本系统面向 Oracle 11g 前置机，必须使用 **thick 模式 + 19c Instant Client**。
   解决步骤：
   1. 确认 `instantclient/` 目录含 `oci.dll`（Windows）/ `libclntsh.so`（Linux）。
      - 缺失时可从本机已有客户端复制，例如 Windows 的
        `C:\Program Files (x86)\instantclient_19_x\` 或 `D:\app\...\product\11.2.0\dbhome_1\bin`。
      - 或到 https://www.oracle.com/database/technologies/instant-client.html 下载
        **Instant Client Basic 19.x**，解压后把文件放入 `instantclient/`。
   2. 在 Web 界面「系统配置」中确认 `oracle.thin_mode = false`，
      且 `oracle.instant_client_path` 留空（自动回退到项目自带 instantclient）或指向正确目录。
   3. 重启后端（start.bat）后重试连接。
   注意：thin 模式（纯 Python）不支持 11g，切勿改回 true。

### Q: Docker / Linux 模式下的 Oracle 客户端

A: Docker 模式通过 `docker exec` 进入 oracle11g 容器执行 impdp，容器已自带 Oracle Client，
   无需额外 Instant Client。SSH/Linux 模式在远程服务器执行 impdp，同样依赖服务器自身 Oracle Home。
   只有**运行 Python 后端的那台机器**需要 Instant Client（本项目已自带 Windows 版于 `instantclient/`，
   若后端部署到 Linux，请在该 Linux 机器安装 19c Instant Client 并配置 `oracle.instant_client_path`）。

### Q: Port 8000 occupied

A: Run in cmd:
```cmd
netstat -ano | findstr :8000
taskkill /PID <process_id> /F
```

---

**Version**: 1.0.0



--注意修改文件路径！！！
create user  dump_user  identified by test#369 ;
grant dba to dump_user;
--创建导入导出文件存放路径
create directory db_dump as 'E:\PHIMP\dump';
--创建数据库备份存放路径
create directory platformlib_bak as 'E:\PHIMP\platformlib_bak';
grant read,write on directory  db_dump to dump_user;