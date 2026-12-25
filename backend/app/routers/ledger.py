"""账本接口：只统计已打卡的收益。"""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, App, Checkin
from ..services.daily import run_daily
from ..utils import WEEKDAYS, fmt_date, fmt_dt, js_round, round2, weekday_of

router = APIRouter(tags=["ledger"])


@router.get("/ledger")
def get_ledger(db: Session = Depends(get_db)) -> dict:
    run_daily(db, "on-demand")
    today = date.today()
    start = today - timedelta(days=6)

    by_day_rows = db.execute(
        select(Checkin.date, func.coalesce(func.sum(Checkin.amount), 0), func.count())
        .where(Checkin.date >= start, Checkin.date <= today)
        .group_by(Checkin.date)
    ).all()
    by_day = {d: (float(amount or 0), int(count or 0)) for d, amount, count in by_day_rows}

    days = []
    for i in range(7):
        d = start + timedelta(days=i)
        amount, count = by_day.get(d, (0.0, 0))
        days.append(
            {
                "date": fmt_date(d),
                "label": "今天" if d == today else f"周{WEEKDAYS[weekday_of(d)]}",
                "amount": round2(amount),
                "count": count,
                "is_today": d == today,
            }
        )

    total_amount, total_count = db.execute(
        select(func.coalesce(func.sum(Checkin.amount), 0), func.count())
    ).one()
    week_amount = db.scalar(select(func.coalesce(func.sum(Checkin.amount), 0)).where(Checkin.date >= start)) or 0

    eff_amount, eff_minutes = db.execute(
        select(func.coalesce(func.sum(Checkin.amount), 0), func.coalesce(func.sum(Activity.est_minutes), 0)).join(
            Activity, Activity.id == Checkin.activity_id
        )
    ).one()
    eff_amount, eff_minutes = float(eff_amount or 0), float(eff_minutes or 0)
    avg_hourly = js_round(eff_amount / (eff_minutes / 60)) if eff_minutes > 0 else None

    recent_rows = db.execute(
        select(Checkin, Activity.title, App.name, App.color)
        .join(Activity, Activity.id == Checkin.activity_id)
        .join(App, App.id == Activity.app_id)
        .order_by(Checkin.date.desc(), Checkin.created_at.desc(), Checkin.id.desc())
        .limit(40)
    ).all()
    recent = [
        {
            "id": c.id,
            "date": fmt_date(c.date),
            "amount": round2(c.amount),
            "created_at": fmt_dt(c.created_at),
            "title": title,
            "app_name": app_name,
            "app_color": app_color,
        }
        for c, title, app_name, app_color in recent_rows
    ]

    return {
        "totals": {"amount": round2(total_amount), "count": int(total_count or 0)},
        "week": round2(week_amount),
        "avg_hourly": avg_hourly,
        "days": days,
        "recent": recent,
        "range": {"start": fmt_date(start), "end": fmt_date(today)},
    }
