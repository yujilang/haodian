"""活动查询与派生字段计算（时薪、剩余天数、是否今日新增等）。"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, App, Plan
from ..utils import WEEKDAYS, diff_days, fmt_date, fmt_dt, js_round, round2


def plan_map(db: Session) -> dict[int, int]:
    """activity_id -> plan_id（仅 tracking 状态）。"""
    rows = db.execute(select(Plan.id, Plan.activity_id).where(Plan.state == "tracking")).all()
    return {activity_id: plan_id for plan_id, activity_id in rows}


def cadence_label(activity: Activity) -> str:
    if activity.cadence == "daily":
        return "每天"
    if activity.cadence == "weekly":
        return f"每周{WEEKDAYS[activity.weekday] if activity.weekday is not None else '一'}"
    return "限时"


def decorate(activity: Activity, app: App, today: date, plans: dict[int, int]) -> dict:
    """把数据库行变成前端需要的活动对象。"""
    current = datetime.now()
    money = activity.category in ("cash", "discount") and not activity.is_capped
    estimate = round2(activity.reward_max) if money else 0.0
    est_minutes = float(activity.est_minutes or 0)
    hourly = js_round(estimate / (est_minutes / 60)) if estimate > 0 and est_minutes > 0 else None

    days_left = diff_days(today, activity.end_at)
    active = activity.status == "active" and days_left >= 0
    is_new = (current - activity.published_at).total_seconds() < 24 * 3600
    plan_id = plans.get(activity.id)

    return {
        "id": activity.id,
        "app_id": activity.app_id,
        "app_slug": app.slug,
        "app_name": app.name,
        "app_color": app.color,
        "title": activity.title,
        "category": activity.category,
        "cadence": activity.cadence,
        "weekday": activity.weekday,
        "cadence_label": cadence_label(activity),
        "summary": activity.summary,
        "reward_desc": activity.reward_desc,
        "reward_min": round2(activity.reward_min),
        "reward_max": round2(activity.reward_max),
        "is_capped": bool(activity.is_capped),
        "estimate": estimate,
        "hourly": hourly,
        "est_minutes": est_minutes,
        "requires_spend": bool(activity.requires_spend),
        "min_spend": round2(activity.min_spend),
        "requires_nfc": bool(activity.requires_nfc),
        "requires_signup": bool(activity.requires_signup),
        "requires_invite": bool(activity.requires_invite),
        "region": activity.region,
        "start_at": fmt_date(activity.start_at),
        "end_at": fmt_date(activity.end_at),
        "source_name": activity.source_name,
        "source_url": activity.source_url,
        "status": "active" if active else ("ended" if activity.status == "active" else activity.status),
        "days_left": days_left,
        "is_new": is_new,
        "ending_soon": active and days_left <= 2,
        "in_plan": plan_id is not None,
        "plan_id": plan_id,
        "published_at": fmt_dt(activity.published_at),
    }


def all_enabled_activities(db: Session) -> list[tuple[Activity, App]]:
    """所有已订阅 App 的活动（不区分状态）。"""
    rows = db.execute(
        select(Activity, App)
        .join(App, App.id == Activity.app_id)
        .where(App.enabled.is_(True))
        .order_by(Activity.id)
    ).all()
    return [(a, ap) for a, ap in rows]


def sort_for_library(items: list[dict]) -> list[dict]:
    """进行中优先 → 时薪高优先 → 快截止优先。"""
    return sorted(
        items,
        key=lambda a: (
            0 if a["status"] == "active" else 1,
            -(a["hourly"] if a["hourly"] is not None else -1),
            a["days_left"],
        ),
    )
