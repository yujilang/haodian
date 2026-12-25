"""计划：加入 / 移出 / 打卡 / 跳过。"""
from __future__ import annotations

import math
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ApiError
from ..models import Activity, Checkin, Plan, PlanItem
from ..schemas import CheckinBody, PlanCreate, PlanRemove
from ..services.daily import run_daily
from ..utils import WEEKDAYS, diff_days, money_text, month_day, now as now_dt, round2

router = APIRouter(tags=["plans"])


@router.post("/plans")
def create_plan(body: PlanCreate, db: Session = Depends(get_db)) -> dict:
    today = date.today()
    activity = db.get(Activity, body.activity_id)
    if activity is None:
        raise ApiError(404, "活动不存在")
    days_left = diff_days(today, activity.end_at)
    if activity.status != "active" or days_left < 0:
        raise ApiError(400, "活动已经结束了")

    existing = db.scalar(select(Plan).where(Plan.activity_id == activity.id))
    if existing is not None:
        existing.state = "tracking"
    else:
        db.add(Plan(activity_id=activity.id, state="tracking", created_at=now_dt()))
    db.commit()

    daily = run_daily(db, "plan-add")

    has_today = db.scalar(
        select(PlanItem.id)
        .join(Plan, Plan.id == PlanItem.plan_id)
        .where(
            PlanItem.activity_id == activity.id,
            PlanItem.date == today,
            PlanItem.state == "todo",
            Plan.state == "tracking",
        )
        .limit(1)
    )
    if has_today:
        message = "已加入今日计划"
    elif activity.start_at > today:
        message = f"已加入，{month_day(activity.start_at)}开始提醒你"
    elif activity.cadence == "weekly":
        message = f"已加入，每周{WEEKDAYS[activity.weekday] if activity.weekday is not None else ''}提醒你"
    else:
        message = "已加入计划"
    return {"ok": True, "message": message, "created": daily["created"]}


@router.post("/plans/remove")
def remove_plan(body: PlanRemove, db: Session = Depends(get_db)) -> dict:
    result = db.execute(
        update(Plan).where(Plan.activity_id == body.activity_id, Plan.state == "tracking").values(state="dropped")
    )
    if not result.rowcount:
        raise ApiError(404, "还没有加入这个活动")
    db.commit()
    return {"ok": True, "message": "已移出计划，不再提醒"}


@router.post("/plan-items/{item_id}/checkin")
def checkin(item_id: int, body: CheckinBody, db: Session = Depends(get_db)) -> dict:
    item = db.get(PlanItem, item_id)
    if item is None:
        raise ApiError(404, "计划项不存在")
    if item.state != "todo":
        raise ApiError(409, "这一项已经处理过了")
    activity = db.get(Activity, item.activity_id)

    amount = body.amount
    if amount is None or not math.isfinite(amount) or amount < 0:
        amount = float(activity.reward_max or 0) if activity.category in ("cash", "discount") else 0.0
    amount = round2(amount)

    current = now_dt()
    item.state = "done"
    item.done_at = current
    item.actual_amount = amount
    db.add(
        Checkin(
            activity_id=item.activity_id,
            plan_item_id=item.id,
            date=item.date,
            amount=amount,
            created_at=current,
        )
    )
    db.commit()
    return {
        "ok": True,
        "amount": amount,
        "message": f"已入账 ¥{money_text(amount)}" if amount > 0 else "已完成打卡",
    }


@router.post("/plan-items/{item_id}/skip")
def skip_item(item_id: int, db: Session = Depends(get_db)) -> dict:
    result = db.execute(
        update(PlanItem).where(PlanItem.id == item_id, PlanItem.state == "todo").values(state="skipped")
    )
    if not result.rowcount:
        raise ApiError(409, "这一项已经处理过了")
    db.commit()
    return {"ok": True, "message": "今天先跳过"}
