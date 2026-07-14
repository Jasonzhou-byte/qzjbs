"""
环境检测服务
"""
import platform
import socket
import subprocess
from typing import Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class EnvironmentInfo:
    """环境信息"""
    os_type: str  # Windows/Linux
    os_version: str
    hostname: str
    ip_address: str
    oracle_client_installed: bool
    oracle_client_version: Optional[str]
    docker_installed: bool
    docker_version: Optional[str]


class EnvironmentService:
    """环境检测服务"""
    
    async def detect_environment(self) -> EnvironmentInfo:
        """检测当前环境"""
        os_type = platform.system()
        os_version = platform.version()
        hostname = socket.gethostname()
        ip_address = socket.gethostbyname(hostname)
        
        # 检测Oracle客户端
        oracle_installed, oracle_version = await self._check_oracle_client()
        
        # 检测Docker
        docker_installed, docker_version = await self._check_docker()
        
        return EnvironmentInfo(
            os_type=os_type,
            os_version=os_version,
            hostname=hostname,
            ip_address=ip_address,
            oracle_client_installed=oracle_installed,
            oracle_client_version=oracle_version,
            docker_installed=docker_installed,
            docker_version=docker_version
        )
    
    async def _check_oracle_client(self) -> tuple[bool, Optional[str]]:
        """检查Oracle客户端是否安装"""
        try:
            # 尝试运行sqlplus
            result = subprocess.run(
                ["sqlplus", "-V"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                version = result.stdout.strip().split("\n")[0]
                return True, version
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass
        
        # 检查环境变量
        import os
        oracle_home = os.environ.get("ORACLE_HOME")
        if oracle_home:
            return True, f"Oracle Home: {oracle_home}"
        
        return False, None
    
    async def _check_docker(self) -> tuple[bool, Optional[str]]:
        """检查Docker是否安装"""
        try:
            result = subprocess.run(
                ["docker", "--version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                version = result.stdout.strip()
                return True, version
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass
        
        return False, None
    
    async def test_oracle_connection(self, host: str, port: int, 
                                     sid: str, username: str, 
                                     password: str) -> Dict[str, Any]:
        """测试Oracle连接"""
        from app.services.oracle_service import oracle_service
        
        try:
            await oracle_service.connect(
                host=host,
                port=port,
                sid=sid,
                username=username,
                password=password
            )
            
            # 获取数据库版本
            result = await oracle_service.execute_sql("SELECT * FROM v$version WHERE ROWNUM = 1")
            db_version = result[0]["BANNER"] if result else "Unknown"
            
            # 获取数据库信息
            db_info = await self._get_database_info(oracle_service)
            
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
    
    async def _get_database_info(self, oracle_service) -> Dict[str, Any]:
        """获取数据库详细信息"""
        info = {}
        
        # 获取实例名
        result = await oracle_service.execute_sql("SELECT instance_name FROM v$instance")
        if result:
            info["instance_name"] = result[0]["INSTANCE_NAME"]
        
        # 获取数据库名
        result = await oracle_service.execute_sql("SELECT name FROM v$database")
        if result:
            info["database_name"] = result[0]["NAME"]
        
        # 获取表空间信息
        result = await oracle_service.execute_sql(
            "SELECT tablespace_name, status FROM dba_tablespaces"
        )
        if result:
            info["tablespaces"] = [row["TABLESPACE_NAME"] for row in result]
        
        # 获取数据文件路径
        result = await oracle_service.execute_sql(
            "SELECT file_name FROM dba_data_files WHERE ROWNUM = 1"
        )
        if result:
            info["datafile_path"] = result[0]["FILE_NAME"]
        
        return info


# 全局实例
environment_service = EnvironmentService()
