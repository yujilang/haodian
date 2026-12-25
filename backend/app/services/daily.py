"""每日更新任务（幂等，可随时调用）。

1. 活动过了 end_at 就下架（status = ended）
2. 按已选活动的节奏，为今天生成计划项（每天 / 每周几 / 限时一次顺延）
3. 昨天没做、且今天不会再出现的计划项，标记为过期
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import Activity, IngestLog, Plan, PlanItem
from ..utils import fmt_date, weekday_of


def run_daily(db: Session, source: str = "scheduler", today: date | None = None) -> dict:
    today = today or date.today()
    current = datetime.now().replace(microsecond=0)
    result = {"date": fmt_date(today), "expired": 0, "created": 0, "carried": 0, "missed": 0}

    # 1. 过期活动下架
    r = db.execute(
        update(Activity)
        .where(Activity.status == "active", Activity.end_at < today)
        .values(status="ended", updated_at=current)
    )
    result["expired"] = r.rowcount or 0

    # 2. 按节奏生成今天的计划项
    plans = db.execute(
        select(Plan.id, Plan.activity_id, Activity.cadence, Activity.weekday, Activity.start_at, Activity.end_at)
        .join(Activity, Activity.id == Plan.activity_id)
        .where(Plan.state == "tracking", Activity.status == "active")
    ).all()

    for p in plans:
        if today < p.start_at or today > p.end_at:
            continue
        exists = db.scalar(
            select(PlanItem.id).where(PlanItem.plan_id == p.id, PlanItem.date == today).limit(1)
        )
        if exists:
            continue

        if p.cadence == "daily" or (p.cadence == "weekly" and p.weekday == weekday_of(today)):
            db.add(PlanItem(plan_id=p.id, activity_id=p.activity_id, date=today, state="todo"))
            result["created"] += 1
        elif p.cadence == "once":
            last = db.scalar(
                select(PlanItem)
                .where(PlanItem.plan_id == p.id, PlanItem.state == "todo", PlanItem.date < today)
                .order_by(PlanItem.date.desc())
                .limit(1)
            )
            if last is not None:
                # 限时活动没做完：顺延到今天继续待办
                last.date = today
                result["carried"] += 1
            else:
                db.add(PlanItem(plan_id=p.id, activity_id=p.activity_id, date=today, state="todo"))
                result["created"] += 1
    db.flush()

    # 3. 过期未做的计划项
    r1 = db.execute(
        update(PlanItem).where(PlanItem.state == "todo", PlanItem.date < today).values(state="expired")
    )
    ended_ids = select(Activity.id).where(Activity.status == "ended")
    r2 = db.execute(
        update(PlanItem)
        .where(PlanItem.state == "todo", PlanItem.activity_id.in_(ended_ids))
        .values(state="expired")
    )
    result["missed"] = (r1.rowcount or 0) + (r2.rowcount or 0)

    if source != "on-demand" or result["created"] or result["expired"] or result["carried"] or result["missed"]:
        db.add(
            IngestLog(
                run_at=current,
                source=f"daily:{source}",
                added=0,
                updated=0,
                expired=result["expired"] + result["missed"],
                note=f"created={result['created']} carried={result['carried']}",
            )
        )
    db.commit()
    return result
