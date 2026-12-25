"""建库建表 + 首次种子 + 跑一次每日更新。

在 backend 目录执行： python scripts/init_db.py
会先尝试创建数据库 haodian（utf8mb4），再建表、灌种子。
"""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import pymysql  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from app.config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER, masked_dsn  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.migrations import ensure_schema  # noqa: E402
from app.models import Activity, App, Checkin, Feedback, IngestLog, Plan, PlanItem  # noqa: E402
from app.services.daily import run_daily  # noqa: E402
from app.services.seed import seed_if_empty  # noqa: E402


def ensure_database() -> None:
    conn = pymysql.connect(host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD, charset="utf8mb4")
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
            )
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    ensure_database()
    ensure_schema(engine)
    with SessionLocal() as db:
        created = seed_if_empty(db)
        result = run_daily(db, "manual")
        counts = {
            m.__tablename__: db.scalar(select(func.count()).select_from(m)) or 0
            for m in (App, Activity, Plan, PlanItem, Checkin, Feedback, IngestLog)
        }
    print(f"数据库: {masked_dsn()}")
    print(f"种子数据: {'已写入' if created else '已存在，跳过'}")
    print(f"每日更新: {result}")
    print("数据量:")
    for table, count in counts.items():
        print(f"  {table:<12} {count} 行")


if __name__ == "__main__":
    main()
