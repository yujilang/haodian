"""活动库接口。"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ApiError
from ..models import Activity, App, Feedback
from ..services.activity import decorate, plan_map, sort_for_library
from ..services.daily import run_daily
from ..utils import fmt_dt

router = APIRouter(prefix="/activities", tags=["activities"])


@router.get("")
def list_activities(
    filter: str = Query("all"),
    app_id: int = Query(0),
    db: Session = Depends(get_db),
) -> dict:
    run_daily(db, "on-demand")
    today = date.today()
    stmt = select(Activity, App).join(App, App.id == Activity.app_id).where(App.enabled.is_(True))
    if app_id:
        stmt = stmt.where(Activity.app_id == app_id)
    rows = db.execute(stmt).all()
    plans = plan_map(db)
    all_items = [decorate(activity, app, today, plans) for activity, app in rows]

    counts = {
        "all": len(all_items),
        "new": len([i for i in all_items if i["status"] == "active" and i["is_new"]]),
        "ending": len([i for i in all_items if i["ending_soon"]]),
        "free": len([i for i in all_items if i["status"] == "active" and not i["requires_spend"]]),
    }

    items = all_items
    if filter == "new":
        items = [i for i in all_items if i["status"] == "active" and i["is_new"]]
    elif filter == "ending":
        items = [i for i in all_items if i["ending_soon"]]
    elif filter == "free":
        items = [i for i in all_items if i["status"] == "active" and not i["requires_spend"]]

    return {"items": sort_for_library(items), "counts": counts, "filter": filter}


@router.get("/{activity_id}")
def get_activity(activity_id: int, db: Session = Depends(get_db)) -> dict:
    run_daily(db, "on-demand")
    row = db.execute(
        select(Activity, App).join(App, App.id == Activity.app_id).where(Activity.id == activity_id)
    ).first()
    if row is None:
        raise ApiError(404, "活动不存在")
    activity, app = row
    today = date.today()
    item = decorate(activity, app, today, plan_map(db))

    steps = activity.steps_json if isinstance(activity.steps_json, list) else []

    fb_rows = db.execute(
        select(Feedback.result, func.count()).where(Feedback.activity_id == activity_id).group_by(Feedback.result)
    ).all()
    feedbacks = {"got": 0, "no_entry": 0, "ended": 0, "changed": 0}
    for result, count in fb_rows:
        if result in feedbacks:
            feedbacks[result] = int(count)

    last = db.scalar(
        select(Feedback).where(Feedback.activity_id == activity_id).order_by(Feedback.id.desc()).limit(1)
    )
    last_feedback = {"result": last.result, "created_at": fmt_dt(last.created_at)} if last else None

    return {**item, "steps": [str(s) for s in steps], "feedbacks": feedbacks, "last_feedback": last_feedback}
