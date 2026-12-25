"""请求体模型。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class PlanCreate(BaseModel):
    activity_id: int


class PlanRemove(BaseModel):
    activity_id: int


class CheckinBody(BaseModel):
    amount: float | None = None


class FeedbackBody(BaseModel):
    activity_id: int
    result: str
    note: str | None = ""


class AppPatch(BaseModel):
    enabled: bool = False


class AppValidateBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class AppCandidateIn(BaseModel):
    name: str = ""
    title: str = ""
    developer: str = ""
    bundle_id: str = ""
    icon_url: str = ""
    genre: str = ""
    track_url: str = ""
    source: str = ""


class AppCreateBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    candidate: AppCandidateIn | None = None


class SettingsPatch(BaseModel):
    auto_refresh_enabled: bool | None = None
    auto_refresh_time: str | None = None


class IngestBody(BaseModel):
    source: str = "manual"
    activities: list[dict[str, Any]] = Field(default_factory=list)
