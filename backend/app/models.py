"""MySQL 表模型（SQLAlchemy 2.0）。"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

MYSQL_TABLE = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_0900_ai_ci",
}


class Base(DeclarativeBase):
    pass


class App(Base):
    """用户订阅的 App。"""

    __tablename__ = "apps"
    __table_args__ = (MYSQL_TABLE,)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    color: Mapped[str] = mapped_column(String(16), nullable=False, default="#2563EB")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 来源：builtin 内置 / custom 用户自定义添加（经目录或 App Store 核验）
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="builtin")
    # 逗号分隔的别名（用于核验、搜索与抽取时的名称匹配）
    aliases: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    bundle_id: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    developer: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    icon_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    official_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    # 可选的远程精选源（JSON，格式同 app/data/feeds/*.json）
    feed_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_refresh_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    # ok / partial / failed / ''
    last_refresh_status: Mapped[str] = mapped_column(String(16), nullable=False, default="")


class Setting(Base):
    """键值设置：自动更新的开关、时间与上次运行时间。"""

    __tablename__ = "settings"
    __table_args__ = (MYSQL_TABLE,)

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Activity(Base):
    """活动库：后台每天从公开来源抽取、校验后写入。"""

    __tablename__ = "activities"
    __table_args__ = (
        Index("idx_activities_app", "app_id"),
        Index("idx_activities_status", "status", "end_at"),
        MYSQL_TABLE,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    # cash 现金红包 / discount 立减 / coupon 券 / points 积分 / lottery 抽奖
    category: Mapped[str] = mapped_column(String(16), nullable=False, default="cash")
    # daily 每天 / weekly 每周几 / once 限时一次
    cadence: Mapped[str] = mapped_column(String(16), nullable=False, default="once")
    weekday: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    steps_json: Mapped[list] = mapped_column("steps_json", JSON, nullable=False, default=list)
    reward_desc: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    reward_min: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    # 计入“预计”的奖励上限；0 表示金额随机 / 非现金
    reward_max: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    # 1 = 官方只给“最高 / 抽奖”上限（如最高 88 元红包），不参与时薪与预计
    is_capped: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    est_minutes: Mapped[float] = mapped_column(Numeric(5, 1), nullable=False, default=1)
    requires_spend: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    min_spend: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    requires_nfc: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_signup: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_invite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    region: Mapped[str] = mapped_column(String(60), nullable=False, default="全国")
    start_at: Mapped[date] = mapped_column(Date, nullable=False)
    end_at: Mapped[date] = mapped_column(Date, nullable=False)
    source_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    source_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    # 首次收录时间（用于判断“今日新增”）
    published_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Plan(Base):
    """用户点选的活动：周期活动订阅一次长期跟踪，限时活动只跟一次。"""

    __tablename__ = "plans"
    __table_args__ = (MYSQL_TABLE,)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), nullable=False, unique=True)
    # tracking / dropped
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="tracking")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class PlanItem(Base):
    """今日计划里的每一项（由 plans 按节奏每天生成）。"""

    __tablename__ = "plan_items"
    __table_args__ = (
        UniqueConstraint("plan_id", "date", name="uq_plan_items_plan_date"),
        Index("idx_items_date", "date", "state"),
        MYSQL_TABLE,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), nullable=False)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    # todo / done / skipped / expired
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="todo")
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    actual_amount: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)


class Checkin(Base):
    """打卡 = 收益确认，账本从这张表算。"""

    __tablename__ = "checkins"
    __table_args__ = (Index("idx_checkins_date", "date"), MYSQL_TABLE)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), nullable=False)
    plan_item_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Feedback(Base):
    """用户反馈：系统永远拿不到“你账号能不能领”，只能靠这个回收。"""

    __tablename__ = "feedbacks"
    __table_args__ = (MYSQL_TABLE,)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), nullable=False)
    # got / no_entry / ended / changed
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class IngestLog(Base):
    """每日更新 / 入库流水日志。"""

    __tablename__ = "ingest_log"
    __table_args__ = (MYSQL_TABLE,)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    source: Mapped[str] = mapped_column(String(60), nullable=False)
    added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expired: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
