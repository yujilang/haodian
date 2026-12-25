"""精选活动源（app/data/feeds/*.json）：种子数据与手动/自动刷新共用的数据入口。

每个文件形如：
{
  "app": "alipay",
  "name": "支付宝",
  "updated_at": "2026-12-25",
  "source_note": "...",
  "activities": [ {与 POST /api/ingest 的 activity 同结构} ]
}
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger("haodian.feeds")

FEEDS_DIR = Path(__file__).resolve().parent.parent / "data" / "feeds"


def list_feed_slugs() -> list[str]:
    if not FEEDS_DIR.exists():
        return []
    return sorted(p.stem for p in FEEDS_DIR.glob("*.json"))


def load_feed(slug: str) -> dict | None:
    """读取单个 App 的精选源；文件不存在返回 None，格式错误抛出 ValueError。"""
    path = FEEDS_DIR / f"{slug}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"精选源 {path.name} 无法解析：{exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("activities"), list):
        raise ValueError(f"精选源 {path.name} 缺少 activities 数组")
    return data


def load_feed_activities(slug: str) -> list[dict]:
    """返回该 App 精选源里的活动列表（每条补上 app 字段）。"""
    data = load_feed(slug)
    if data is None:
        return []
    out: list[dict] = []
    for raw in data["activities"]:
        if isinstance(raw, dict):
            item = dict(raw)
            item.setdefault("app", slug)
            out.append(item)
    return out
