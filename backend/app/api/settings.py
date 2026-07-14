"""
全局配置API
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any

from app.core.config import get_config, set_config_batch, reset_config

router = APIRouter()


@router.get("/")
async def get_settings():
    """获取全部配置"""
    return get_config()


@router.put("/")
async def update_settings(items: Dict[str, Any]):
    """批量更新配置（支持嵌套key如 {"oracle":{"default_port":1522}}）"""
    flat = {}
    def _flatten(d, prefix=""):
        for k, v in d.items():
            key = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                _flatten(v, key)
            else:
                flat[key] = v
    _flatten(items)
    set_config_batch(flat)
    return get_config()


@router.post("/reset")
async def reset_settings():
    """重置为默认配置"""
    reset_config()
    return get_config()


@router.post("/sync-dump-files")
async def sync_dump_files():
    """同步dump文件到Docker容器"""
    import subprocess
    import asyncio
    
    config = get_config()
    docker = config.get("docker", {})
    
    if not docker.get("enabled"):
        return {"success": False, "message": "Docker未启用"}
    
    container = docker.get("container_name", "")
    source = docker.get("mount_source", "")
    target = docker.get("mount_target", "")
    
    if not container or not source or not target:
        return {"success": False, "message": "请填写完整的Docker配置（容器名称、源路径、目标路径）"}
    
    try:
        # 1. 在容器内创建目录
        proc = await asyncio.create_subprocess_exec(
            "docker", "exec", container, "mkdir", "-p", target,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        await proc.communicate()
        
        # 2. 拷贝dump文件到容器
        proc = await asyncio.create_subprocess_exec(
            "docker", "cp", source, f"{container}:{target.rsplit('/', 1)[0]}",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await proc.communicate()
        
        if proc.returncode != 0:
            return {"success": False, "message": f"拷贝失败: {stderr.decode()}"}
        
        # 3. 验证文件
        proc = await asyncio.create_subprocess_exec(
            "docker", "exec", container, "ls", "-lh", target,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await proc.communicate()
        file_list = stdout.decode().strip()
        
        return {"success": True, "message": f"同步成功\n{file_list}"}
        
    except Exception as e:
        return {"success": False, "message": f"同步失败: {str(e)}"}
