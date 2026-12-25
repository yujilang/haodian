"""轻量迁移：为已有数据库补齐新增的表与列（幂等，可重复执行）。"""
from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from .models import Base

log = logging.getLogger("haodian.migrate")

# v2 -> v3：订阅 App 的核验信息、刷新状态与别名
APP_COLUMNS: dict[str, str] = {
    "source": "VARCHAR(16) NOT NULL DEFAULT 'builtin'",
    "aliases": "VARCHAR(200) NOT NULL DEFAULT ''",
    "bundle_id": "VARCHAR(80) NOT NULL DEFAULT ''",
    "developer": "VARCHAR(120) NOT NULL DEFAULT ''",
    "icon_url": "VARCHAR(500) NOT NULL DEFAULT ''",
    "official_url": "VARCHAR(500) NOT NULL DEFAULT ''",
    "feed_url": "VARCHAR(500) NOT NULL DEFAULT ''",
    "last_refreshed_at": "DATETIME NULL",
    "last_refresh_note": "VARCHAR(300) NOT NULL DEFAULT ''",
    "last_refresh_status": "VARCHAR(16) NOT NULL DEFAULT ''",
}


def ensure_schema(engine: Engine) -> list[str]:
    """建缺失的表（settings 等），并为旧库补列。返回本次新增的列名。"""
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    if "apps" not in inspector.get_table_names():
        return []
    existing = {col["name"] for col in inspector.get_columns("apps")}
    added: list[str] = []
    with engine.begin() as conn:
        for name, ddl in APP_COLUMNS.items():
            if name in existing:
                continue
            conn.execute(text(f"ALTER TABLE apps ADD COLUMN `{name}` {ddl}"))
            added.append(name)
    if added:
        log.info("已为 apps 表补齐列: %s", ", ".join(added))
    return added
