"""用户设置：自动更新的开关、时间与上次运行时间。"""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import Setting
from ..utils import fmt_dt

KEY_ENABLED = "auto_refresh_enabled"
KEY_TIME = "auto_refresh_time"
KEY_LAST_RUN = "auto_refresh_last_run"

DEFAULTS: dict[str, str] = {
    KEY_ENABLED: "1",
    KEY_TIME: "06:00",
    KEY_LAST_RUN: "",
}

TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
DT_FMT = "%Y-%m-%d %H:%M:%S"


def _raw(db: Session) -> dict[str, str]:
    values = dict(DEFAULTS)
    for row in db.scalars(select(Setting)).all():
        values[row.key] = row.value or ""
    return values


def _parse_time(value: str) -> time | None:
    m = TIME_RE.match(value or "")
    if not m:
        return None
    return time(int(m.group(1)), int(m.group(2)))


def _parse_dt(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, DT_FMT)
    except ValueError:
        return None


def compute_next_run(enabled: bool, time_str: str, last_run: datetime | None, now: datetime) -> datetime | None:
    """下一次自动更新时刻：每天 HH:MM；今天已跑过则顺延到明天。"""
    if not enabled:
        return None
    t = _parse_time(time_str) or time(6, 0)
    candidate = datetime.combine(now.date(), t)
    if last_run is not None and last_run.date() >= now.date():
        candidate = candidate + timedelta(days=1)
    return candidate


def get_settings(db: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now().replace(microsecond=0)
    raw = _raw(db)
    enabled = raw.get(KEY_ENABLED, "1") not in ("0", "false", "False", "")
    time_str = raw.get(KEY_TIME, "06:00")
    if not TIME_RE.match(time_str):
        time_str = "06:00"
    last_run = _parse_dt(raw.get(KEY_LAST_RUN, ""))
    next_run = compute_next_run(enabled, time_str, last_run, now)
    return {
        "auto_refresh_enabled": enabled,
        "auto_refresh_time": time_str,
        "last_auto_refresh_at": fmt_dt(last_run) if last_run else None,
        "next_refresh_at": fmt_dt(next_run) if next_run else None,
    }


def _set(db: Session, key: str, value: str, now: datetime) -> None:
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value, updated_at=now))
    else:
        row.value = value
        row.updated_at = now


def update_settings(
    db: Session,
    *,
    auto_refresh_enabled: bool | None = None,
    auto_refresh_time: str | None = None,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now().replace(microsecond=0)
    if auto_refresh_time is not None:
        text = auto_refresh_time.strip()
        if not TIME_RE.match(text):
            raise ApiError(422, "更新时间格式应为 HH:MM（24 小时制），例如 06:00 或 22:30")
        _set(db, KEY_TIME, text, now)
    if auto_refresh_enabled is not None:
        _set(db, KEY_ENABLED, "1" if auto_refresh_enabled else "0", now)
    db.commit()
    return get_settings(db, now=now)


def mark_auto_refresh_done(db: Session, now: datetime | None = None) -> None:
    """标记今天已自动更新过（由调度器在完成后调用）。"""
    now = now or datetime.now().replace(microsecond=0)
    _set(db, KEY_LAST_RUN, now.strftime(DT_FMT), now)
    db.commit()


def is_auto_due(db: Session, now: datetime | None = None) -> bool:
    """是否已到下一次自动更新时间。"""
    now = now or datetime.now().replace(microsecond=0)
    raw = _raw(db)
    enabled = raw.get(KEY_ENABLED, "1") not in ("0", "false", "False", "")
    if not enabled:
        return False
    time_str = raw.get(KEY_TIME, "06:00")
    if not TIME_RE.match(time_str):
        time_str = "06:00"
    last_run = _parse_dt(raw.get(KEY_LAST_RUN, ""))
    next_run = compute_next_run(enabled, time_str, last_run, now)
    return next_run is not None and now >= next_run
