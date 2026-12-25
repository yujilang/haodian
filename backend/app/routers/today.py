"""今日计划接口。"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, App, Plan, PlanItem
from ..services.activity import all_enabled_activities, decorate, plan_map
from ..services.daily import run_daily
from ..utils import js_round, month_day, round2, weekday_of, WEEKDAYS

router = APIRouter(tags=["today"])


@router.get("/today")
def get_today(db: Session = Depends(get_db)) -> dict:
    run_daily(db, "on-demand")
    today = date.today()
    plans = plan_map(db)

    rows = db.execute(
        select(PlanItem, Activity, App)
        .join(Plan, Plan.id == PlanItem.plan_id)
        .join(Activity, Activity.id == PlanItem.activity_id)
        .join(App, App.id == Activity.app_id)
        .where(
            Plan.state == "tracking",
            PlanItem.date == today,
            PlanItem.state.in_(("todo", "done")),
        )
        .order_by(PlanItem.id)
    ).all()

    items: list[dict] = []
    for item, activity, app in rows:
        data = decorate(activity, app, today, plans)
        items.append(
            {
                "item_id": item.id,
                "state": item.state,
                "actual_amount": round2(item.actual_amount) if item.actual_amount is not None else None,
                **data,
            }
        )

    todo = sorted(
        [i for i in items if i["state"] == "todo"],
        key=lambda a: (-(a["hourly"] if a["hourly"] is not None else -1), a["days_left"]),
    )
    done = [i for i in items if i["state"] == "done"]

    earned = round2(sum(i["actual_amount"] or 0 for i in done))
    estimate = round2(sum(i["estimate"] or 0 for i in items))
    minutes = js_round(sum(i["est_minutes"] or 0 for i in todo) * 10) / 10

    library = [decorate(a, ap, today, plans) for a, ap in all_enabled_activities(db)]
    updates = {
        "new": len([i for i in library if i["status"] == "active" and i["is_new"]]),
        "ending": len([i for i in library if i["ending_soon"]]),
    }

    return {
        "date": today.strftime("%Y-%m-%d"),
        "month_day": month_day(today),
        "weekday_label": f"周{WEEKDAYS[weekday_of(today)]}",
        "items": {"must": todo[:3], "extra": todo[3:], "done": done},
        "summary": {
            "count": len(items),
            "done_count": len(done),
            "earned": earned,
            "estimate": estimate,
            "minutes": minutes,
            "progress": js_round(len(done) / len(items) * 100) if items else 0,
        },
        "updates": updates,
    }
