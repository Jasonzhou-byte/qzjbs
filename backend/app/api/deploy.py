"""
部署管理API - 后台异步执行，支持实时日志推送和确认机制
"""
import asyncio
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from typing import Optional, Dict, List

from app.services.deploy_engine import deploy_engine, DeployConfig, DeployVersion, DeployStatus, VERSION_DEFAULTS

router = APIRouter()

# 确认机制：存储等待确认的部署
pending_confirmations: Dict[str, dict] = {}
confirmation_events: Dict[str, asyncio.Event] = {}
confirmation_results: Dict[str, str] = {}


class DeployRequest(BaseModel):
    version: str
    access_party_name: str
    access_party_code: str
    db_host: str
    db_port: int = 1521
    db_sid: str
    sys_password: str
    business_user: str
    business_password: str
    qc_user: str
    qc_password: str
    synonym_user: str
    synonym_password: str
    tablespace_path: str
    dump_dir: str
    domain_code: str
    domain_name: str
    os_type: str = "Linux"
    dump_file_interface: str = ""
    dump_file_qc: str = ""
    dump_file_qc_tables: str = ""


# 活跃的WebSocket连接
active_connections: Dict[str, List[WebSocket]] = {}

# 步骤日志缓存（WebSocket连上前暂存）
step_log_buffer: Dict[str, List[dict]] = {}


async def _broadcast(deploy_id: str, msg: dict):
    """广播消息给所有连接的WebSocket客户端"""
    # 同时存到缓存
    if deploy_id not in step_log_buffer:
        step_log_buffer[deploy_id] = []
    step_log_buffer[deploy_id].append(msg)
    
    if deploy_id in active_connections:
        dead = []
        for ws in active_connections[deploy_id]:
            try:
                await ws.send_json(msg)
            except:
                dead.append(ws)
        for ws in dead:
            active_connections[deploy_id].remove(ws)


async def _run_deploy_background(config: DeployConfig, deploy_id: str):
    """后台执行部署"""
    try:
        async def on_step(did, result):
            # 更新结果列表
            step_log_buffer.setdefault(did, []).append({
                "type": "step_complete",
                "step": result.step_number,
                "name": result.step_name,
                "success": result.success,
                "message": result.message,
                "start_time": result.start_time,
                "elapsed": result.elapsed
            })
        
        deploy_engine.on_step_complete = on_step
        
        deploy_engine.on_deploy_complete = lambda did: None
        
        deploy_engine.on_confirmation_needed = request_confirmation
        
        await deploy_engine.start_deploy(config, deploy_id=deploy_id)
        
    except Exception as e:
        print(f"部署异常: {e}")
    finally:
        # 通知前端部署完成
        step_log_buffer.setdefault(deploy_id, []).append({
            "type": "deploy_complete",
            "success": deploy_engine.status == DeployStatus.COMPLETED
        })


@router.get("/version-defaults/{version}")
async def get_version_defaults(version: str):
    version_map = {"1.0": DeployVersion.V1, "2.0": DeployVersion.V2, "3.0": DeployVersion.V3}
    if version not in version_map:
        raise HTTPException(status_code=400, detail="无效版本")
    return VERSION_DEFAULTS[version_map[version]]


@router.post("/start")
async def start_deploy(request: DeployRequest):
    """开始部署（后台异步执行）"""
    version_map = {"1.0": DeployVersion.V1, "2.0": DeployVersion.V2, "3.0": DeployVersion.V3}
    if request.version not in version_map:
        raise HTTPException(status_code=400, detail="无效的版本号")
    
    config = DeployConfig(
        version=version_map[request.version],
        access_party_name=request.access_party_name,
        access_party_code=request.access_party_code,
        db_host=request.db_host,
        db_port=request.db_port,
        db_sid=request.db_sid,
        sys_password=request.sys_password,
        business_user=request.business_user,
        business_password=request.business_password,
        qc_user=request.qc_user,
        qc_password=request.qc_password,
        synonym_user=request.synonym_user,
        synonym_password=request.synonym_password,
        tablespace_path=request.tablespace_path,
        dump_dir=request.dump_dir,
        domain_code=request.domain_code or request.access_party_code,
        domain_name=request.domain_name or request.access_party_name,
        os_type=request.os_type,
        dump_file_interface=request.dump_file_interface,
        dump_file_qc=request.dump_file_qc,
        dump_file_qc_tables=request.dump_file_qc_tables,
    )
    
    # 生成deploy_id并初始化缓存
    import uuid
    deploy_id = str(uuid.uuid4())
    deploy_engine.deploy_id = deploy_id
    deploy_engine.config = config
    deploy_engine.status = DeployStatus.PENDING
    deploy_engine.results = []
    step_log_buffer[deploy_id] = []
    
    # 后台启动部署
    asyncio.create_task(_run_deploy_background(config, deploy_id))
    
    return {"deploy_id": deploy_id, "status": "started", "message": "部署已启动"}


@router.get("/status/{deploy_id}")
async def get_deploy_status(deploy_id: str):
    """获取部署状态（包含所有日志和待确认操作）"""
    if deploy_engine.deploy_id != deploy_id:
        raise HTTPException(status_code=404, detail="部署不存在")
    
    result = {
        "deploy_id": deploy_engine.deploy_id,
        "status": deploy_engine.status.value,
        "current_step": deploy_engine.current_step,
        "results": [
            {"step": r.step_number, "name": r.step_name, "success": r.success,
             "message": r.message, "sql": r.sql_executed, "error": r.error,
             "start_time": r.start_time, "elapsed": r.elapsed}
            for r in deploy_engine.results
        ],
        "logs": step_log_buffer.get(deploy_id, []),
        "waiting_confirmation": deploy_engine._confirm_event is not None and not deploy_engine._confirm_event.is_set()
    }
    
    # 如果正在等待确认，附加确认信息
    if result["waiting_confirmation"]:
        result["pending_confirmation"] = {
            "deploy_id": deploy_id,
            "confirm_type": "import",
            "message": "已有数据，是否覆盖导入？",
            "options": ["skip", "overwrite"]
        }
    
    return result


@router.post("/rollback/{deploy_id}")
async def rollback_deploy(deploy_id: str):
    if deploy_engine.deploy_id != deploy_id:
        raise HTTPException(status_code=404, detail="部署不存在")
    success = await deploy_engine.rollback()
    if success:
        return {"message": "回滚成功"}
    raise HTTPException(status_code=500, detail="回滚失败")


@router.websocket("/ws/{deploy_id}")
async def websocket_endpoint(websocket: WebSocket, deploy_id: str):
    """WebSocket实时推送部署进度"""
    await websocket.accept()
    
    if deploy_id not in active_connections:
        active_connections[deploy_id] = []
    active_connections[deploy_id].append(websocket)
    
    # 发送已缓存的历史日志
    if deploy_id in step_log_buffer:
        for msg in step_log_buffer[deploy_id]:
            try:
                await websocket.send_json(msg)
            except:
                pass
    
    # 发送待确认的确认请求
    if deploy_id in pending_confirmations:
        try:
            await websocket.send_json({
                "type": "confirmation_needed",
                "deploy_id": deploy_id,
                **pending_confirmations[deploy_id]
            })
        except:
            pass
    
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        if deploy_id in active_connections:
            active_connections[deploy_id].remove(websocket)


@router.post("/confirm/{deploy_id}")
async def confirm_action(deploy_id: str, action: str):
    """确认操作（覆盖导入/跳过）"""
    if action not in ["overwrite", "skip"]:
        raise HTTPException(status_code=400, detail="无效的操作，必须是 overwrite 或 skip")
    
    # 设置确认结果
    deploy_engine.set_confirmation(action)
    
    return {"status": "confirmed", "action": action}


async def request_confirmation(deploy_id: str, confirm_type: str, message: str, options: list) -> str:
    """请求用户确认，返回用户选择"""
    event = asyncio.Event()
    confirmation_events[deploy_id] = event
    pending_confirmations[deploy_id] = {
        "confirm_type": confirm_type,
        "message": message,
        "options": options
    }
    
    # 通过WebSocket通知前端
    await _broadcast(deploy_id, {
        "type": "confirmation_needed",
        "deploy_id": deploy_id,
        "confirm_type": confirm_type,
        "message": message,
        "options": options
    })
    
    # 等待用户确认（最多等300秒）
    try:
        await asyncio.wait_for(event.wait(), timeout=300)
        result = confirmation_results.pop(deploy_id, "skip")
        return result
    except asyncio.TimeoutError:
        # 超时默认跳过
        if deploy_id in pending_confirmations:
            del pending_confirmations[deploy_id]
        if deploy_id in confirmation_events:
            del confirmation_events[deploy_id]
        return "skip"


@router.get("/report/{deploy_id}")
async def get_deploy_report(deploy_id: str):
    """生成部署报告HTML"""
    from fastapi.responses import HTMLResponse
    import aiosqlite
    from app.core.database import DB_PATH
    
    # 从数据库读取部署信息
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM deployments WHERE deploy_id = ?", (deploy_id,)) as cursor:
            deploy = await cursor.fetchone()
        
        if not deploy:
            raise HTTPException(status_code=404, detail="部署不存在")
        
        # 读取步骤日志
        async with db.execute("SELECT * FROM deploy_logs WHERE deploy_id = ? ORDER BY step_number", (deploy_id,)) as cursor:
            logs = await cursor.fetchall()
    
    deploy = dict(deploy)
    status = deploy.get("status", "unknown")
    total_elapsed = deploy.get("total_elapsed", "") or ""
    
    # 构建步骤HTML
    steps_html = ""
    for log in logs:
        icon = "✅" if log["status"] == "success" else "❌"
        steps_html += f"""
        <div class="step {'success' if log['status'] == 'success' else 'failed'}">
            <div class="step-header">
                <span class="step-icon">{icon}</span>
                <span class="step-title">步骤{log['step_number']} [{log['step_name']}]</span>
            </div>
            <div class="step-message">{log['message']}</div>
        """
        if log["sql_executed"]:
            sql_lines = [l for l in log["sql_executed"].split("\n") if l.strip()][:5]
            if sql_lines:
                steps_html += '<div class="sql-block"><pre>'
                for line in sql_lines:
                    steps_html += f"{line[:100]}\n"
                steps_html += '</pre></div>'
        steps_html += "</div>"
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>部署报告</title>
        <style>
            body {{ font-family: "Microsoft YaHei", "SimHei", Arial, sans-serif; margin: 20px; color: #333; }}
            h1 {{ text-align: center; color: #1890ff; border-bottom: 2px solid #1890ff; padding-bottom: 10px; }}
            .info {{ background: #f5f7fa; padding: 15px; border-radius: 8px; margin: 20px 0; }}
            .info-row {{ display: flex; margin: 5px 0; }}
            .info-label {{ font-weight: bold; width: 120px; }}
            .step {{ border: 1px solid #eee; margin: 10px 0; padding: 12px; border-radius: 6px; }}
            .step.success {{ border-left: 4px solid #52c41a; background: #f6ffed; }}
            .step.failed {{ border-left: 4px solid #ff4d4f; background: #fff2f0; }}
            .step-header {{ display: flex; align-items: center; gap: 10px; font-weight: bold; }}
            .step-icon {{ font-size: 18px; }}
            .step-time {{ color: #999; font-size: 12px; }}
            .step-message {{ margin: 8px 0; color: #666; }}
            .sql-block {{ background: #f8f8f8; padding: 8px; border-radius: 4px; margin-top: 8px; }}
            .sql-block pre {{ margin: 0; font-size: 11px; white-space: pre-wrap; word-break: break-all; }}
            .print-btn {{ display: block; margin: 20px auto; padding: 10px 30px; background: #1890ff; color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 16px; }}
            @media print {{ .print-btn {{ display: none; }} }}
        </style>
    </head>
    <body>
        <button class="print-btn" onclick="window.print()">🖨️ 打印/保存为PDF</button>
        <h1>前置机部署报告</h1>
        <div class="info">
            <div class="info-row"><span class="info-label">部署ID:</span><span>{deploy_id}</span></div>
            <div class="info-row"><span class="info-label">状态:</span><span>{'✅ 成功' if status == 'completed' else '❌ 失败' if status == 'failed' else status}</span></div>
            <div class="info-row"><span class="info-label">版本:</span><span>{deploy.get('version', 'N/A')}</span></div>
            <div class="info-row"><span class="info-label">接入方:</span><span>{deploy.get('access_party_name', 'N/A')}</span></div>
            <div class="info-row"><span class="info-label">数据库:</span><span>{deploy.get('db_host', '')}:{deploy.get('db_port', '')}/{deploy.get('db_sid', '')}</span></div>
            <div class="info-row"><span class="info-label">业务库:</span><span>{deploy.get('business_user', 'N/A')}</span></div>
            <div class="info-row"><span class="info-label">校验库:</span><span>{deploy.get('qc_user', 'N/A')}</span></div>
            <div class="info-row"><span class="info-label">同义词:</span><span>{deploy.get('synonym_user', '无')}</span></div>
            <div class="info-row"><span class="info-label">总用时:</span><span>{total_elapsed}</span></div>
        </div>
        <h2>执行步骤详情</h2>
        {steps_html}
        <button class="print-btn" onclick="window.print()">🖨️ 打印/保存为PDF</button>
    </body>
    </html>
    """
    
    return HTMLResponse(content=html)
