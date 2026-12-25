"""活动刷新流水线：精选源 + 远程 feed_url + 公开资讯抽取 → 校验入库 → 过期下架 → 记录日志。

触发方式：
- manual：用户在订阅管理里点某个 App 的「更新」或「全部更新」
- auto：调度器按用户设置的每日时间执行
- add：新增自定义 App 后的首次拉取
"""
from __future__ import annotations

import json
import logging
import urllib.request
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..models import Activity, App, IngestLog
from ..utils import fmt_dt
from .feeds import load_feed
from .ingest import ingest_activities
from .web_extract import extract_for_app

log = logging.getLogger("haodian.refresh")

MAX_REMOTE_ITEMS = 100
MAX_REMOTE_BYTES = 300_000


def _curated_source(app: App) -> tuple[list[dict], dict | None]:
    try:
        data = load_feed(app.slug)
    except ValueError as exc:
        return [], {"name": "精选源", "kind": "curated", "fetched": 0, "accepted": 0, "note": str(exc), "failed": True}
    if data is None:
        return [], None
    items: list[dict] = []
    for raw in data["activities"]:
        if isinstance(raw, dict):
            item = dict(raw)
            item.setdefault("app", app.slug)
            items.append(item)
    updated_at = str(data.get("updated_at") or "")
    return items, {
        "name": f"精选源 {updated_at}".strip(),
        "kind": "curated",
        "fetched": len(items),
        "accepted": len(items),
        "note": str(data.get("source_note") or "")[:120],
        "failed": False,
    }


def _remote_source(app: App) -> tuple[list[dict], dict | None]:
    """远程精选源（app.feed_url）：与本地 feed 相同 JSON 结构。"""
    url = (app.feed_url or "").strip()
    if not url:
        return [], None
    base = {"name": "远程精选源", "kind": "feed_url", "fetched": 0, "accepted": 0, "note": "", "failed": False}
    if not url.startswith(("http://", "https://")):
        return [], {**base, "note": "feed_url 必须是 http/https 地址", "failed": True}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "haodian-refresh/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=7) as resp:
            raw = resp.read(MAX_REMOTE_BYTES)
        payload = json.loads(raw.decode("utf-8", "replace"))
        items_raw = payload.get("activities") if isinstance(payload, dict) else payload
        if not isinstance(items_raw, list):
            raise ValueError("缺少 activities 数组")
        items: list[dict] = []
        for raw_item in items_raw[:MAX_REMOTE_ITEMS]:
            if isinstance(raw_item, dict):
                item = dict(raw_item)
                item.setdefault("app", app.slug)
                items.append(item)
        return items, {**base, "fetched": len(items_raw), "accepted": len(items)}
    except Exception as exc:
        log.warning("远程精选源拉取失败 %s: %s", url, exc)
        return [], {**base, "note": f"远程源拉取失败（{type(exc).__name__}）", "failed": True}


def refresh_app(db: Session, app: App, trigger: str = "manual", now: datetime | None = None) -> dict:
    """刷新单个 App 的活动库，返回结果摘要（不抛业务异常）。"""
    now = now or datetime.now().replace(microsecond=0)
    today = now.date()

    raw: list[dict] = []
    sources: list[dict] = []
    had_error = False

    curated_items, curated_info = _curated_source(app)
    if curated_info is not None:
        raw += curated_items
        sources.append(curated_info)
        had_error = had_error or curated_info["failed"]

    remote_items, remote_info = _remote_source(app)
    if remote_info is not None:
        raw += remote_items
        sources.append(remote_info)
        had_error = had_error or remote_info["failed"]

    web_items, web_stats = extract_for_app(app, now=now)
    web_failed = bool(web_stats.get("error"))
    had_error = had_error or web_failed
    raw += web_items
    sources.append(
        {
            "name": "公开资讯抽取",
            "kind": "web",
            "fetched": web_stats.get("results", 0),
            "accepted": web_stats.get("accepted", 0),
            "note": web_stats.get("error") or web_stats.get("note") or "",
            "failed": web_failed,
        }
    )

    result = ingest_activities(db, f"refresh:{trigger}:{app.slug}", raw, write_log=False, commit=False)
    added, updated, failed = result["added"], result["updated"], result["failed"]

    # 该 App 下已过期的活动下架
    r = db.execute(
        update(Activity)
        .where(Activity.app_id == app.id, Activity.status == "active", Activity.end_at < today)
        .values(status="ended", updated_at=now)
    )
    expired = r.rowcount or 0

    total_active = int(
        db.scalar(
            select(func.count())
            .select_from(Activity)
            .where(Activity.app_id == app.id, Activity.status == "active", Activity.end_at >= today)
        )
        or 0
    )

    app.last_refreshed_at = now
    app.last_refresh_status = "failed" if (had_error and not raw) else ("partial" if had_error or failed else "ok")
    note_parts = [f"新增{added} · 更新{updated}"]
    if expired:
        note_parts.append(f"下架{expired}")
    if web_items:
        note_parts.append(f"资讯{len(web_items)}条")
    elif web_stats.get("note"):
        note_parts.append("资讯无新增")
    if had_error:
        note_parts.append("部分源不可用")
    note = " · ".join(note_parts)
    app.last_refresh_note = note[:300]

    db.add(
        IngestLog(
            run_at=now,
            source=f"refresh:{trigger}:{app.slug}"[:60],
            added=added,
            updated=updated,
            expired=expired,
            note=(note + (f" · 失败{failed}" if failed else ""))[:200],
        )
    )
    db.commit()

    if added or updated or expired:
        message = f"「{app.name}」已更新：新增 {added} · 更新 {updated}"
        if expired:
            message += f" · 下架 {expired}"
    else:
        message = f"「{app.name}」暂无新活动"

    return {
        "ok": True,
        "app_id": app.id,
        "app_name": app.name,
        "trigger": trigger,
        "added": added,
        "updated": updated,
        "expired": expired,
        "failed": failed,
        "web_accepted": len(web_items),
        "total_active": total_active,
        "status": app.last_refresh_status,
        "note": note,
        "sources": sources,
        "message": message,
        "refreshed_at": fmt_dt(now),
    }


def refresh_all(db: Session, trigger: str = "manual", now: datetime | None = None) -> dict:
    """依次刷新所有已订阅（enabled）的 App；单个失败不影响其它 App。"""
    now = now or datetime.now().replace(microsecond=0)
    apps = db.scalars(select(App).where(App.enabled.is_(True)).order_by(App.sort, App.id)).all()
    results: list[dict] = []
    for app in apps:
        try:
            results.append(refresh_app(db, app, trigger=trigger, now=now))
        except Exception as exc:  # 单个 App 失败不阻断整体
            db.rollback()
            log.exception("刷新 App 失败: %s", app.slug)
            results.append(
                {
                    "ok": False,
                    "app_id": app.id,
                    "app_name": app.name,
                    "trigger": trigger,
                    "added": 0,
                    "updated": 0,
                    "expired": 0,
                    "failed": 0,
                    "web_accepted": 0,
                    "total_active": 0,
                    "status": "failed",
                    "note": f"刷新失败：{type(exc).__name__}",
                    "sources": [],
                    "message": f"「{app.name}」刷新失败",
                    "refreshed_at": fmt_dt(now),
                }
            )

    added = sum(r["added"] for r in results)
    updated = sum(r["updated"] for r in results)
    expired = sum(r["expired"] for r in results)
    if not results:
        message = "还没有订阅任何 App"
    else:
        message = f"已更新 {len(results)} 个 App：新增 {added} · 更新 {updated}"
        if expired:
            message += f" · 下架 {expired}"
    return {
        "ok": True,
        "trigger": trigger,
        "count": len(results),
        "added": added,
        "updated": updated,
        "expired": expired,
        "apps": results,
        "message": message,
        "refreshed_at": fmt_dt(now),
    }
