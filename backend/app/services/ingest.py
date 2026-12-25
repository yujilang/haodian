"""活动入库公共服务：校验、去重（content_hash）、新增/更新，供 /api/ingest 与刷新流水线共用。"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, App, IngestLog
from ..utils import fmt_date, round2

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CADENCES = ("daily", "weekly", "once")


def _date(value: Any, field: str) -> date:
    text = str(value or "")
    if not DATE_RE.match(text):
        raise ValueError(f"{field} 需要 YYYY-MM-DD")
    return date.fromisoformat(text)


def _flag(raw: dict, key: str) -> bool:
    v = raw.get(key)
    return bool(v) and v not in ("0", "false", "False")


def ingest_activities(
    db: Session,
    source: str,
    activities: list[dict],
    *,
    write_log: bool = True,
    commit: bool = True,
) -> dict:
    """把一批原始活动写入活动库。

    - 单条失败不影响整批，错误收进 errors；
    - 以 content_hash(app+title+start+end) 去重，重复则更新字段（不重置 published_at）；
    - 已过 end_at 的条目直接以 ended 状态入库。
    """
    app_by_slug = {slug: app_id for slug, app_id in db.execute(select(App.slug, App.id)).all()}
    today = date.today()
    current = datetime.now().replace(microsecond=0)

    errors: list[dict] = []
    added = 0
    updated = 0

    for raw in activities or []:
        title_raw = raw.get("title") if isinstance(raw, dict) else ""
        try:
            if not isinstance(raw, dict):
                raise ValueError("格式不对")

            app_slug = str(raw.get("app") or "").strip()
            app_id = app_by_slug.get(app_slug)
            if app_id is None:
                raise ValueError(f"未知 app: {app_slug or '(空)'}")

            title = str(raw.get("title") or "").strip()
            if not title:
                raise ValueError("缺少 title")
            if len(title) > 160:
                raise ValueError("title 超过 160 字")

            start_at = _date(raw.get("start_at"), "start_at")
            end_at = _date(raw.get("end_at"), "end_at")
            if end_at < start_at:
                raise ValueError("end_at 早于 start_at")

            cadence = raw.get("cadence") if raw.get("cadence") in CADENCES else "once"
            try:
                weekday = int(raw["weekday"]) if raw.get("weekday") is not None else None
            except (TypeError, ValueError):
                weekday = None
            if weekday is not None and not (0 <= weekday <= 6):
                weekday = None

            steps = []
            if isinstance(raw.get("steps"), list):
                steps = [str(s) for s in raw["steps"]][:5]

            hash_value = _content_hash(app_slug, title, fmt_date(start_at), fmt_date(end_at))
            status = "ended" if end_at < today else "active"

            def num(key: str, default: float = 0.0) -> float:
                try:
                    return float(raw.get(key, default))
                except (TypeError, ValueError):
                    return default

            fields = {
                "app_id": app_id,
                "title": title,
                "category": str(raw.get("category") or "cash")[:16],
                "cadence": cadence,
                "weekday": weekday,
                "summary": str(raw.get("summary") or "")[:4000],
                "steps_json": steps,
                "reward_desc": str(raw.get("reward_desc") or "")[:120],
                "reward_min": round2(max(0.0, num("reward_min"))),
                "reward_max": round2(max(0.0, num("reward_max"))),
                "is_capped": _flag(raw, "is_capped"),
                "est_minutes": max(0.0, min(num("est_minutes", 1.0), 9999.9)),
                "requires_spend": _flag(raw, "requires_spend"),
                "min_spend": round2(max(0.0, num("min_spend"))),
                "requires_nfc": _flag(raw, "requires_nfc"),
                "requires_signup": _flag(raw, "requires_signup"),
                "requires_invite": _flag(raw, "requires_invite"),
                "region": str(raw.get("region") or "全国")[:60],
                "start_at": start_at,
                "end_at": end_at,
                "source_name": str(raw.get("source_name") or "")[:80],
                "source_url": str(raw.get("source_url") or "")[:500],
                "status": status,
                "updated_at": current,
            }

            with db.begin_nested():
                existing = db.scalar(select(Activity).where(Activity.content_hash == hash_value))
                if existing is not None:
                    for key, value in fields.items():
                        setattr(existing, key, value)
                    updated += 1
                else:
                    db.add(
                        Activity(
                            **fields,
                            content_hash=hash_value,
                            published_at=current,
                            created_at=current,
                        )
                    )
                    added += 1
        except Exception as exc:  # 单条失败不影响整批
            errors.append({"title": str(title_raw or ""), "error": str(exc)})

    if write_log:
        db.add(
            IngestLog(
                run_at=current,
                source=f"ingest:{source}"[:60],
                added=added,
                updated=updated,
                expired=0,
                note=f"errors={len(errors)}" if errors else "",
            )
        )
    if commit:
        db.commit()
    return {"ok": True, "added": added, "updated": updated, "failed": len(errors), "errors": errors}


def _content_hash(app_slug: str, title: str, start_at: str, end_at: str) -> str:
    import hashlib

    raw = "|".join([app_slug, title, start_at, end_at])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()
