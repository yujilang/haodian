"""App 订阅接口：列表、开关订阅、名称核验、自定义添加、手动刷新。"""
from __future__ import annotations

import logging
from datetime import date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ApiError
from ..models import Activity, App, IngestLog
from ..schemas import AppCreateBody, AppPatch, AppValidateBody
from ..services.app_catalog import (
    catalog_entry,
    clean_name,
    find_catalog,
    make_slug,
    norm,
    pick_color,
    validate_app_name,
)
from ..services.refresh import refresh_all, refresh_app
from ..utils import fmt_dt

log = logging.getLogger("haodian.apps")

router = APIRouter(prefix="/apps", tags=["apps"])


def _active_count(db: Session, app_id: int, today: date) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Activity)
            .where(Activity.app_id == app_id, Activity.status == "active", Activity.end_at >= today)
        )
        or 0
    )


def _app_dict(app: App, active_count: int) -> dict:
    return {
        "id": app.id,
        "slug": app.slug,
        "name": app.name,
        "color": app.color,
        "enabled": bool(app.enabled),
        "sort": app.sort,
        "source": app.source or "builtin",
        "bundle_id": app.bundle_id or "",
        "developer": app.developer or "",
        "icon_url": app.icon_url or "",
        "last_refreshed_at": fmt_dt(app.last_refreshed_at) if app.last_refreshed_at else None,
        "last_refresh_note": app.last_refresh_note or "",
        "last_refresh_status": app.last_refresh_status or "",
        "active_count": int(active_count or 0),
    }


def _find_duplicate(db: Session, names: list[str], bundle_id: str = "") -> App | None:
    wanted = {norm(n) for n in names if n and norm(n)}
    bid = (bundle_id or "").strip()
    for app in db.scalars(select(App)).all():
        if bid and app.bundle_id and app.bundle_id == bid:
            return app
        app_names = {norm(app.name)} | {norm(a) for a in (app.aliases or "").split(",") if a.strip()}
        if wanted & app_names:
            return app
    return None


@router.get("")
def list_apps(db: Session = Depends(get_db)) -> dict:
    today = date.today()
    rows = db.execute(select(App).order_by(App.sort, App.id)).scalars().all()
    return {"apps": [_app_dict(app, _active_count(db, app.id, today)) for app in rows]}


@router.post("/validate")
def validate_app(body: AppValidateBody, db: Session = Depends(get_db)) -> dict:
    """拿用户输入的 App 名去内置目录 + App Store 搜索核验，返回候选（不写库）。"""
    try:
        result = validate_app_name(body.name)
    except ValueError as exc:
        raise ApiError(422, str(exc)) from exc

    names = [result["query"]]
    bundle_id = ""
    if result.get("best"):
        names.append(result["best"]["name"])
        bundle_id = result["best"].get("bundle_id", "")
    existing = _find_duplicate(db, names, bundle_id)
    result["existing"] = (
        {"id": existing.id, "name": existing.name, "enabled": bool(existing.enabled)} if existing else None
    )
    return result


@router.post("")
def create_app(body: AppCreateBody, db: Session = Depends(get_db)) -> dict:
    """添加自定义订阅 App：再次联网核验通过后才写入。"""
    name = clean_name(body.name)
    try:
        result = validate_app_name(name)
    except ValueError as exc:
        raise ApiError(422, str(exc)) from exc
    if not result["valid"]:
        raise ApiError(422, f"没有在网上找到叫「{name}」的 App，请检查名称是否正确")

    cand = None
    if body.candidate is not None and (body.candidate.bundle_id or body.candidate.name):
        wanted_bundle = (body.candidate.bundle_id or "").strip()
        wanted_name = norm(body.candidate.name)
        for c in result["candidates"]:
            if (wanted_bundle and c["bundle_id"] == wanted_bundle) or (wanted_name and norm(c["name"]) == wanted_name):
                cand = c
                break
        if cand is None:
            raise ApiError(422, "所选 App 与最新核验结果不一致，请重新核验后再添加")
    else:
        cand = result["best"]

    canon_name = (cand["name"] or name).strip()[:60] or name[:60]
    bundle_id = (cand.get("bundle_id") or "")[:80]

    existing = _find_duplicate(db, [name, canon_name, cand.get("name", "")], bundle_id)
    if existing is not None:
        if not existing.enabled:
            existing.enabled = True
            db.commit()
            return {
                "ok": True,
                "existing": True,
                "id": existing.id,
                "app": _app_dict(existing, _active_count(db, existing.id, date.today())),
                "message": f"「{existing.name}」已在列表里，已重新开启订阅",
            }
        raise ApiError(409, f"「{existing.name}」已经在订阅列表里了")

    catalog = find_catalog(canon_name, bundle_id) or catalog_entry(canon_name)
    base_slug = make_slug(canon_name, bundle_id, catalog)
    slug = base_slug
    suffix = 2
    while db.scalar(select(App.id).where(App.slug == slug)) is not None:
        slug = f"{base_slug[:34]}-{suffix}"
        suffix += 1

    aliases: list[str] = []
    raw_aliases = [canon_name, name]
    if catalog:
        raw_aliases += [catalog["name"], *catalog["aliases"]]
    for a in raw_aliases:
        a = clean_name(a)
        if a and a not in aliases:
            aliases.append(a)
    aliases_text = ",".join(aliases)[:200]

    max_sort = int(db.scalar(select(func.max(App.sort))) or 0)
    now = datetime.now().replace(microsecond=0)
    app = App(
        slug=slug,
        name=canon_name[:60],
        color=pick_color(canon_name, catalog),
        enabled=True,
        sort=max_sort + 1,
        source="builtin" if catalog else "custom",
        aliases=aliases_text,
        bundle_id=bundle_id,
        developer=(cand.get("developer") or "")[:120],
        icon_url=(cand.get("icon_url") or "")[:500],
        official_url=(cand.get("track_url") or "")[:500],
    )
    db.add(app)
    db.flush()
    db.add(
        IngestLog(
            run_at=now,
            source="app:add",
            added=0,
            updated=0,
            expired=0,
            note=f"{canon_name}（核验来源 {cand.get('source', '')}）"[:200],
        )
    )
    db.commit()
    db.refresh(app)
    log.info("新增订阅 App: %s (%s)", app.name, app.slug)
    return {
        "ok": True,
        "existing": False,
        "id": app.id,
        "app": _app_dict(app, 0),
        "message": f"已添加「{app.name}」，正在拉取活动…",
    }


@router.post("/refresh")
def refresh_all_apps(db: Session = Depends(get_db)) -> dict:
    """立即刷新所有已订阅 App 的活动。"""
    return refresh_all(db, "manual")


@router.post("/{app_id}/refresh")
def refresh_one_app(app_id: int, db: Session = Depends(get_db)) -> dict:
    """立即刷新单个 App 的活动（订阅管理里每个 App 的手动更新）。"""
    app = db.get(App, app_id)
    if app is None:
        raise ApiError(404, "App 不存在")
    return refresh_app(db, app, trigger="manual")


@router.patch("/{app_id}")
@router.post("/{app_id}/enabled", include_in_schema=False)
def patch_app(app_id: int, body: AppPatch, db: Session = Depends(get_db)) -> dict:
    app = db.get(App, app_id)
    if app is None:
        raise ApiError(404, "App 不存在")
    app.enabled = bool(body.enabled)
    db.commit()
    return {"ok": True, "id": app_id, "enabled": app.enabled}
