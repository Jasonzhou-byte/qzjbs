"""
环境检测API
"""
import platform
import socket
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.services.oracle_service import oracle_service
from app.core.config import get_config

router = APIRouter()


class OracleConnectionTest(BaseModel):
    host: str
    port: int = 1521
    sid: str
    username: str = "sys"
    password: str


@router.get("/detect")
async def detect_environment():
    """检测当前环境"""
    import subprocess
    
    os_type = platform.system()
    
    # 检测Docker
    docker_installed = False
    docker_version = None
    try:
        r = subprocess.run(["docker", "--version"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            docker_installed = True
            docker_version = r.stdout.strip()
    except:
        pass
    
    # 检测Oracle客户端：复用 oracle_service 的初始化逻辑（含 thick/thin 与路径回退）
    oracle_client_ok = False
    oracle_client_version = None
    try:
        from app.services.oracle_service import _init_oracle_client
        _init_oracle_client()
        oracle_client_ok = True
        oracle_client_version = "Instant Client (Thick mode)"
    except Exception as e:
        if "already been called" in str(e):
            oracle_client_ok = True
            oracle_client_version = "Instant Client (Thick mode)"
    
    return {
        "os_type": os_type,
        "os_version": platform.version(),
        "hostname": socket.gethostname(),
        "ip_address": socket.gethostbyname(socket.gethostname()),
        "oracle_client_installed": oracle_client_ok,
        "oracle_client_version": oracle_client_version,
        "docker_installed": docker_installed,
        "docker_version": docker_version
    }


@router.post("/test-connection")
async def test_oracle_connection(config: OracleConnectionTest):
    """测试Oracle连接"""
    try:
        await oracle_service.connect(
            host=config.host,
            port=config.port,
            sid=config.sid,
            username=config.username,
            password=config.password
        )
        
        db_version = await oracle_service.get_db_version()
        db_info = await oracle_service.get_db_info()
        
        oracle_service.close()
        
        return {
            "success": True,
            "db_version": db_version,
            "db_info": db_info
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


@router.post("/check-db-space")
async def check_db_space(config: OracleConnectionTest):
    """检查数据库空间使用情况"""
    try:
        await oracle_service.connect(
            host=config.host,
            port=config.port,
            sid=config.sid,
            username=config.username,
            password=config.password
        )
        
        # 获取总使用空间
        result = await oracle_service.execute_sql(
            "SELECT ROUND(SUM(bytes)/1024/1024/1024, 2) as size_gb FROM dba_data_files"
        )
        used_gb = float(result[0]["SIZE_GB"]) if result else 0
        
        # Oracle 11g XE 限制 11GB
        max_gb = 11
        free_gb = round(max_gb - used_gb, 2)
        usage_percent = round((used_gb / max_gb) * 100, 1)
        
        # 获取各表空间大小
        tablespaces_result = await oracle_service.execute_sql(
            "SELECT tablespace_name as name, ROUND(SUM(bytes)/1024/1024, 2) as size_mb FROM dba_data_files GROUP BY tablespace_name ORDER BY size_mb DESC"
        )
        tablespaces = [{"name": r["NAME"], "size_mb": float(r["SIZE_MB"])} for r in tablespaces_result] if tablespaces_result else []
        
        oracle_service.close()
        
        return {
            "used_gb": used_gb,
            "free_gb": free_gb,
            "usage_percent": usage_percent,
            "max_gb": max_gb,
            "tablespaces": tablespaces
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
