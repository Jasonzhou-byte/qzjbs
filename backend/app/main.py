"""
前置机自动化部署系统 - 主应用入口
"""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from contextlib import asynccontextmanager
from pathlib import Path

from app.api import deploy, environment, history, settings
from app.core.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="前置机自动化部署系统",
    description="Oracle前置机数据库自动化部署工具",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册API路由
app.include_router(environment.router, prefix="/api/environment", tags=["环境检测"])
app.include_router(deploy.router, prefix="/api/deploy", tags=["部署管理"])
app.include_router(history.router, prefix="/api/history", tags=["部署历史"])
app.include_router(settings.router, prefix="/api/settings", tags=["全局配置"])

# 静态文件目录
def get_frontend_dir():
    """获取前端静态文件目录"""
    base = Path(__file__).parent.parent.parent  # backend的上级目录
    cwd = Path(os.getcwd())
    
    search_paths = [
        base / "frontend" / "dist",
        base / "frontend",
        cwd / "frontend" / "dist",
        cwd / "frontend",
        cwd.parent / "frontend" / "dist",
        cwd.parent / "frontend",
        Path("frontend/dist"),
        Path("frontend"),
    ]
    
    for p in search_paths:
        if p.exists() and (p / "index.html").exists():
            return p.resolve()
    return None

frontend_dir = get_frontend_dir()
if frontend_dir:
    assets_dir = frontend_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")


@app.get("/")
async def root():
    """返回前端首页"""
    if frontend_dir:
        response = FileResponse(str(frontend_dir / "index.html"))
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        return response
    return {"message": "前置机自动化部署系统 API", "version": "1.0.0"}


@app.get("/health")
async def health():
    return {"status": "healthy"}


# SPA路由处理
@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    """处理Vue Router的history模式"""
    if full_path.startswith("api/"):
        return {"detail": "Not Found"}
    
    if frontend_dir:
        file_path = frontend_dir / full_path
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        
        # 返回index.html（SPA路由）
        response = FileResponse(str(frontend_dir / "index.html"))
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        return response
    
    return {"detail": "Not Found"}
