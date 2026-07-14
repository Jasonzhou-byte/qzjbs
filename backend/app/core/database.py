"""
数据库连接管理 - 部署历史存储
"""
import sqlite3
from pathlib import Path
import aiosqlite

DB_PATH = Path(__file__).parent.parent.parent / "data" / "deployments.db"


async def init_db():
    """初始化数据库"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS deployments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deploy_id TEXT UNIQUE NOT NULL,
                version TEXT NOT NULL,
                access_party_name TEXT NOT NULL,
                access_party_code TEXT,
                db_host TEXT NOT NULL,
                db_port TEXT NOT NULL,
                db_sid TEXT NOT NULL,
                business_user TEXT NOT NULL,
                qc_user TEXT NOT NULL,
                synonym_user TEXT NOT NULL,
                tablespace_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                current_step INTEGER DEFAULT 0,
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP,
                total_elapsed TEXT,
                error_message TEXT,
                rollback_info TEXT
            )
        """)
        
        # 检查并添加缺失的列
        try:
            await db.execute("ALTER TABLE deployments ADD COLUMN total_elapsed TEXT")
        except:
            pass  # 列已存在
        
        await db.execute("""
            CREATE TABLE IF NOT EXISTS deploy_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deploy_id TEXT NOT NULL,
                step_number INTEGER NOT NULL,
                step_name TEXT NOT NULL,
                status TEXT NOT NULL,
                message TEXT,
                sql_executed TEXT,
                executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (deploy_id) REFERENCES deployments(deploy_id)
            )
        """)
        await db.commit()
