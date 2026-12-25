"""活动入库：供每日抽取流水线 / 人工运营 / 外部脚本调用。

POST /api/ingest
{
  "source": "weibo-crawler",
  "activities": [
    {
      "app": "alipay", "title": "...", "category": "cash", "cadence": "daily",
      "summary": "...", "steps": ["..."], "reward_desc": "...",
      "reward_min": 0, "reward_max": 6.6, "est_minutes": 1,
      "requires_spend": false, "min_spend": 0, "requires_nfc": false,
      "requires_signup": false, "requires_invite": false, "region": "全国",
      "start_at": "2026-12-25", "end_at": "2026-12-31",
      "source_name": "支付宝官方微博", "source_url": "https://..."
    }
  ]
}
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ApiError
from ..schemas import IngestBody
from ..services.ingest import ingest_activities

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("")
def ingest(body: IngestBody, db: Session = Depends(get_db)) -> dict:
    if not body.activities:
        raise ApiError(400, "activities 不能为空")
    return ingest_activities(db, body.source, body.activities)
