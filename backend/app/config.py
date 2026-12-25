"""全局配置：从 backend/.env 或环境变量读取。"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent

load_dotenv(BACKEND_DIR / ".env")

DB_HOST = os.getenv("HAODIAN_DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("HAODIAN_DB_PORT", "3306"))
DB_USER = os.getenv("HAODIAN_DB_USER", "haodian")
DB_PASSWORD = os.getenv("HAODIAN_DB_PASSWORD", "haodian123")
DB_NAME = os.getenv("HAODIAN_DB_NAME", "haodian")
APP_PORT = int(os.getenv("APP_PORT", "8787"))

DATABASE_URL = (
    f"mysql+pymysql://{quote_plus(DB_USER)}:{quote_plus(DB_PASSWORD)}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
)

# 前端构建产物（npm run build 输出到这里），由 FastAPI 统一托管
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

# SQLAlchemy 引擎参数
DEFAULT_CHARSET = "utf8mb4"


def masked_dsn() -> str:
    """给日志用的连接串（隐藏密码）。"""
    return f"mysql+pymysql://{DB_USER}:***@{DB_HOST}:{DB_PORT}/{DB_NAME}"
