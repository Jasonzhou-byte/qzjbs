"""
部署历史API
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
import aiosqlite

from app.core.database import DB_PATH

router = APIRouter()


class DeploymentRecord(BaseModel):
    id: int
    deploy_id: str
    version: str
    access_party_name: str
    access_party_code: Optional[str]
    db_host: str
    db_port: str
    db_sid: str
    business_user: str
    qc_user: str
    synonym_user: str
    status: str
    current_step: int
    started_at: str
    completed_at: Optional[str]
    error_message: Optional[str]


class DeployLog(BaseModel):
    id: int
    deploy_id: str
    step_number: int
    step_name: str
    status: str
    message: Optional[str]
    sql_executed: Optional[str]
    executed_at: str


@router.get("/list", response_model=List[DeploymentRecord])
async def get_deployments(limit: int = 50, offset: int = 0):
    """获取部署历史列表"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """SELECT * FROM deployments 
               ORDER BY started_at DESC 
               LIMIT ? OFFSET ?""",
            (limit, offset)
        )
        rows = await cursor.fetchall()
        
        return [
            DeploymentRecord(
                id=row["id"],
                deploy_id=row["deploy_id"],
                version=row["version"],
                access_party_name=row["access_party_name"],
                access_party_code=row["access_party_code"],
                db_host=row["db_host"],
                db_port=row["db_port"],
                db_sid=row["db_sid"],
                business_user=row["business_user"],
                qc_user=row["qc_user"],
                synonym_user=row["synonym_user"],
                status=row["status"],
                current_step=row["current_step"],
                started_at=row["started_at"],
                completed_at=row["completed_at"],
                error_message=row["error_message"]
            )
            for row in rows
        ]


@router.get("/{deploy_id}", response_model=DeploymentRecord)
async def get_deployment(deploy_id: str):
    """获取单个部署详情"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM deployments WHERE deploy_id = ?",
            (deploy_id,)
        )
        row = await cursor.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail="部署记录不存在")
        
        return DeploymentRecord(
            id=row["id"],
            deploy_id=row["deploy_id"],
            version=row["version"],
            access_party_name=row["access_party_name"],
            access_party_code=row["access_party_code"],
            db_host=row["db_host"],
            db_port=row["db_port"],
            db_sid=row["db_sid"],
            business_user=row["business_user"],
            qc_user=row["qc_user"],
            synonym_user=row["synonym_user"],
            status=row["status"],
            current_step=row["current_step"],
            started_at=row["started_at"],
            completed_at=row["completed_at"],
            error_message=row["error_message"]
        )


@router.get("/{deploy_id}/logs", response_model=List[DeployLog])
async def get_deployment_logs(deploy_id: str):
    """获取部署日志"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """SELECT * FROM deploy_logs 
               WHERE deploy_id = ? 
               ORDER BY executed_at ASC""",
            (deploy_id,)
        )
        rows = await cursor.fetchall()
        
        return [
            DeployLog(
                id=row["id"],
                deploy_id=row["deploy_id"],
                step_number=row["step_number"],
                step_name=row["step_name"],
                status=row["status"],
                message=row["message"],
                sql_executed=row["sql_executed"],
                executed_at=row["executed_at"]
            )
            for row in rows
        ]


@router.delete("/{deploy_id}")
async def delete_deployment(deploy_id: str):
    """删除部署记录"""
    async with aiosqlite.connect(DB_PATH) as db:
        # 先删除日志
        await db.execute(
            "DELETE FROM deploy_logs WHERE deploy_id = ?",
            (deploy_id,)
        )
        
        # 删除部署记录
        cursor = await db.execute(
            "DELETE FROM deployments WHERE deploy_id = ?",
            (deploy_id,)
        )
        
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="部署记录不存在")
        
        await db.commit()
        
        return {"message": "删除成功"}
