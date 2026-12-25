"""用户设置接口：每日自动更新的开关与时间。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import SettingsPatch
from ..services.settings import get_settings, update_settings

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def read_settings(db: Session = Depends(get_db)) -> dict:
    return get_settings(db)


@router.put("")
def put_settings(body: SettingsPatch, db: Session = Depends(get_db)) -> dict:
    return update_settings(
        db,
        auto_refresh_enabled=body.auto_refresh_enabled,
        auto_refresh_time=body.auto_refresh_time,
    )
