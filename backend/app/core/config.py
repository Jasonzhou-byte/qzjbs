"""
系统配置 - 支持数据库持久化和界面修改
"""
import json
from pathlib import Path
from typing import Optional
import sqlite3

# 默认配置
DEFAULT_CONFIG = {
    "oracle": {
        "instant_client_path": "",
        "default_port": 1521,
        "default_sid": "qhdb",
        "default_sys_password": "jqkj5350880",
        "thin_mode": False
    },
    # 执行模式：local(本机直接跑impdp) / docker(oracle11g容器) / ssh(远程服务器)
    # 决定 impdp 在哪里执行、ORACLE_HOME 用哪个、dump目录指向哪条路径
    "exec": {
        "mode": "local",
        # Windows 本机 Oracle 家目录；留空则自动读取系统环境变量 ORACLE_HOME
        "oracle_home_windows": "",
        # Linux 服务器 / oracle11g 容器 的 Oracle 家目录
        "oracle_home_linux": "/u01/app/oracle/product/11.2.0/xe"
    },
    "paths": {
        # 各模式下 DB DIRECTORY 对象应指向的路径（必须和 impdp 实际可读的路径一致）
        "dump_dir_linux": "/home/a/oracle-data/dump",
        "dump_dir_windows": "E:\\PHIMP\\dump",
        "dump_dir_docker": "/home/a/oracle-data/dump",
        "tablespace_dir_linux": "/u01/app/oracle/oradata/XE",
        "tablespace_dir_windows": "E:\\app\\Administrator\\oradata\\orcl",
        "backup_dir_linux": "/PHIMP/platformlib_bak",
        "backup_dir_windows": "E:\\PHIMP\\platformlib_bak",
        "backup_dir_docker": "/PHIMP/platformlib_bak"
    },
    "docker": {
        # 仅当 exec.mode=docker 时生效
        "enabled": False,
        "container_name": "oracle11g",
        "oracle_sid": "XE",
        "mount_source": "/home/a/oracle-data/dump",
        "mount_target": "/home/a/oracle-data/dump"
    },
    "ssh": {
        "enabled": False,
        "host": "",
        "port": 22,
        "username": "root",
        "password": "",
        "key_file": ""
    },
    "tablespace": {
        "initial_size": 100,
        "next_size": 50,
        "max_size": 2,
        "file_count": 2
    },
    "password": {
        "min_length": 8,
        "max_length": 16,
        "require_uppercase": True,
        "require_lowercase": True,
        "require_digit": True,
        "require_special": True
    },
    "deploy": {
        "default_version": "3.0",
        "default_os_type": "Linux",
        "dump_file_interface": "DI_INTERFACE_ONE_78_BASE.DUMP",
        "dump_file_qc": "DI_QC_ONE_N_78_BASE.DUMP",
        "dump_file_qc_tables": "DI_QC_ONE_TABLES_78_BASE.DUMP"
    }
}

CONFIG_DB_PATH = Path(__file__).parent.parent.parent / "data" / "config.db"


def _init_config_db():
    """初始化配置数据库"""
    CONFIG_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(CONFIG_DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def get_config() -> dict:
    """获取完整配置（合并默认值和数据库值）"""
    _init_config_db()
    config = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy

    conn = sqlite3.connect(CONFIG_DB_PATH)
    rows = conn.execute("SELECT key, value FROM config").fetchall()
    conn.close()

    for key, value in rows:
        try:
            parsed = json.loads(value)
        except:
            parsed = value

        # 支持嵌套key如 "oracle.instant_client_path"
        parts = key.split(".")
        target = config
        for part in parts[:-1]:
            if part not in target:
                target[part] = {}
            target = target[part]
        target[parts[-1]] = parsed

    return config


def set_config(key: str, value):
    """设置单个配置项"""
    _init_config_db()
    conn = sqlite3.connect(CONFIG_DB_PATH)
    if isinstance(value, (dict, list)):
        value_str = json.dumps(value, ensure_ascii=False)
    elif isinstance(value, bool):
        value_str = json.dumps(value)
    else:
        value_str = json.dumps(value) if not isinstance(value, str) else value
    conn.execute(
        "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
        (key, value_str)
    )
    conn.commit()
    conn.close()


def set_config_batch(items: dict):
    """批量设置配置项"""
    _init_config_db()
    conn = sqlite3.connect(CONFIG_DB_PATH)
    for key, value in items.items():
        if isinstance(value, (dict, list)):
            value_str = json.dumps(value, ensure_ascii=False)
        elif isinstance(value, bool):
            value_str = json.dumps(value)
        else:
            value_str = json.dumps(value) if not isinstance(value, str) else value
        conn.execute(
            "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
            (key, value_str)
        )
    conn.commit()
    conn.close()


def reset_config():
    """重置为默认配置"""
    _init_config_db()
    conn = sqlite3.connect(CONFIG_DB_PATH)
    conn.execute("DELETE FROM config")
    conn.commit()
    conn.close()


# 向后兼容的 settings 对象
class SettingsProxy:
    """兼容旧代码的配置代理"""
    def __getattr__(self, name):
        config = get_config()
        # 平铺查找
        for section in config.values():
            if isinstance(section, dict) and name in section:
                return section[name]
        if name in config:
            return config[name]
        raise AttributeError(f"Config has no attribute {name}")


settings = SettingsProxy()
