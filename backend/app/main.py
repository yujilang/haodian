"""FastAPI 入口：初始化数据库、装配路由、托管前端构建产物、每日更新与自动刷新调度。"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import DATABASE_URL, FRONTEND_DIST
from .database import SessionLocal, engine
from .errors import ApiError
from .migrations import ensure_schema
from .routers import activities, apps, feedback, ingest, ledger, plans, settings, today
from .services.daily import run_daily
from .services.refresh import refresh_all
from .services.seed import seed_if_empty
from .services.settings import is_auto_due, mark_auto_refresh_done

logger = logging.getLogger("haodian")

# 计划项（每日任务、过期顺延）检查间隔
DAILY_INTERVAL_SECONDS = 30 * 60
# 自动更新调度检查间隔（用户可把时间设到任意分钟，15 秒粒度足够）
REFRESH_TICK_SECONDS = 15


def init_database() -> None:
    """补表补列（幂等）→ 首次灌种子 → 跑一次每日更新。"""
    added = ensure_schema(engine)
    with SessionLocal() as db:
        seed_if_empty(db)
        result = run_daily(db, "startup")
    logger.info("每日更新（启动）: %s%s", result, f" · 迁移新增列 {added}" if added else "")


def _scheduled_daily() -> None:
    with SessionLocal() as db:
        try:
            result = run_daily(db, "scheduler")
            logger.info("每日更新（定时）: %s", result)
        except Exception:  # 不让一次失败终止定时任务
            db.rollback()
            logger.exception("每日更新失败")


def _refresh_tick() -> dict | None:
    """到点则执行自动更新，并记录本次运行时间。"""
    with SessionLocal() as db:
        if not is_auto_due(db):
            return None
        logger.info("到达用户设置的自动更新时间，开始刷新所有已订阅 App")
        result = refresh_all(db, "auto")
        mark_auto_refresh_done(db)
        logger.info("自动更新完成: %s", result.get("message"))
        return result


async def _daily_loop() -> None:
    while True:
        await asyncio.sleep(DAILY_INTERVAL_SECONDS)
        try:
            await asyncio.to_thread(_scheduled_daily)
        except Exception:
            logger.exception("定时任务异常")


async def _refresh_loop() -> None:
    while True:
        await asyncio.sleep(REFRESH_TICK_SECONDS)
        try:
            await asyncio.to_thread(_refresh_tick)
        except Exception:
            logger.exception("自动更新调度异常")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_database()
    except Exception as exc:
        logger.error("数据库初始化失败（%s）：%s", DATABASE_URL.split("@")[-1], exc)
        raise
    daily_task = asyncio.create_task(_daily_loop())
    refresh_task = asyncio.create_task(_refresh_loop())
    try:
        yield
    finally:
        for task in (daily_task, refresh_task):
            task.cancel()
        for task in (daily_task, refresh_task):
            with suppress(asyncio.CancelledError):
                await task
        engine.dispose()


app = FastAPI(
    title="薅点 API",
    description="每天告诉你该薅哪几件：今日计划、活动库、打卡账本、订阅与自动更新",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- 统一错误格式 {"error": "..."} ----------
@app.exception_handler(ApiError)
async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": "请求参数不合法"})


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.exception_handler(Exception)
async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("未处理异常")
    return JSONResponse(status_code=500, content={"error": "服务出错了"})


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    return {"ok": True, "service": "haodian-api"}


for router in (
    today.router,
    apps.router,
    settings.router,
    activities.router,
    plans.router,
    ledger.router,
    feedback.router,
    ingest.router,
):
    app.include_router(router, prefix="/api")


# ---------- 托管前端构建产物（前后端分离开发、单端口交付） ----------
if (FRONTEND_DIST / "index.html").exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
else:

    @app.get("/", include_in_schema=False)
    def frontend_missing() -> JSONResponse:
        return JSONResponse(
            {
                "message": "前端尚未构建：请在 frontend 目录执行 npm install && npm run build",
                "api_docs": "/docs",
            }
        )
