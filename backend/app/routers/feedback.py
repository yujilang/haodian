"""活动反馈：修正排序与下架失效活动。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import update
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ApiError
from ..models import Activity, Feedback
from ..schemas import FeedbackBody
from ..utils import now as now_dt

router = APIRouter(tags=["feedback"])

ALLOWED = ("got", "no_entry", "ended", "changed")
LABELS = {
    "got": "已记下：领到了",
    "no_entry": "已记下：没找到入口，会降低它的排序",
    "ended": "已记下：已结束，活动已下架",
    "changed": "已记下：规则变了，请留意更新",
}


@router.post("/feedback")
def create_feedback(body: FeedbackBody, db: Session = Depends(get_db)) -> dict:
    if body.result not in ALLOWED:
        raise ApiError(400, "不支持的反馈类型")
    activity = db.get(Activity, body.activity_id)
    if activity is None:
        raise ApiError(404, "活动不存在")

    current = now_dt()
    db.add(
        Feedback(
            activity_id=activity.id,
            result=body.result,
            note=(body.note or "")[:200],
            created_at=current,
        )
    )
    if body.result == "ended":
        db.execute(
            update(Activity)
            .where(Activity.id == activity.id, Activity.status == "active")
            .values(status="ended", updated_at=current)
        )
    db.commit()
    return {"ok": True, "message": LABELS[body.result]}
