"""首次运行的种子数据：订阅 App、精选活动源快照、示例计划与演示打卡。"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Activity, App, Checkin, Plan, PlanItem, Setting
from ..utils import fmt_date, month_day
from .feeds import list_feed_slugs, load_feed_activities
from .settings import KEY_LAST_RUN

log = logging.getLogger("haodian.seed")

# 订阅的 App（未订阅的 App 即使有活动也不会出现在羊毛库）
APPS = [
    {
        "slug": "alipay", "name": "支付宝", "color": "#1677FF", "enabled": True, "sort": 1,
        "source": "builtin", "aliases": "支付宝,Alipay,alipay",
        "bundle_id": "com.alipay.iphoneclient", "developer": "蚂蚁集团",
    },
    {
        "slug": "unionpay", "name": "云闪付", "color": "#E4393C", "enabled": False, "sort": 2,
        "source": "builtin", "aliases": "云闪付,银联云闪付",
        "bundle_id": "com.unionpay.chspos", "developer": "中国银联",
    },
    {
        "slug": "cmb", "name": "招商银行", "color": "#C8102E", "enabled": False, "sort": 3,
        "source": "builtin", "aliases": "招商银行,招行,掌上生活",
        "bundle_id": "com.cmbchina.ccd.pluto.cmbActivity", "developer": "招商银行",
    },
    {
        "slug": "meituan", "name": "美团", "color": "#FFB100", "enabled": False, "sort": 4,
        "source": "builtin", "aliases": "美团,美团外卖",
        "bundle_id": "com.meituan.imeituan", "developer": "北京三快在线科技有限公司",
    },
]

# 首次运行时预置 3 个“已选择”的示例计划，方便直接看到今日页；可在详情里移除
DEMO_PLAN_TITLES = [
    "疯狂碰友节 · 每日合成美食",
    "红包码 · 扫红包码领红包",
    "暖冬碰一下 · 支付立减 + 抽免单",
]


def content_hash(app_slug: str, title: str, start_at: str, end_at: str) -> str:
    raw = "|".join([app_slug, title, start_at, end_at])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


def seed_if_empty(db: Session) -> bool:
    if (db.scalar(select(func.count()).select_from(App)) or 0) > 0:
        return False

    today = datetime.now().date()
    current = datetime.now().replace(microsecond=0)

    app_by_slug: dict[str, int] = {}
    for a in APPS:
        app = App(**a)
        db.add(app)
        db.flush()
        app_by_slug[a["slug"]] = app.id

    activity_by_title: dict[str, int] = {}
    for slug in list_feed_slugs():
        if slug not in app_by_slug:
            log.warning("精选源 %s.json 没有对应的内置 App，已跳过", slug)
            continue
        for a in load_feed_activities(slug):
            app_slug = slug
            start = datetime.strptime(a["start_at"], "%Y-%m-%d").date()
            end = datetime.strptime(a["end_at"], "%Y-%m-%d").date()
            published = _dt(a.get("published_at") or fmt_date(today) + " 00:00:00")
            act = Activity(
                app_id=app_by_slug[app_slug],
                title=a["title"],
                category=a.get("category", "cash"),
                cadence=a.get("cadence", "once"),
                weekday=a.get("weekday"),
                summary=a.get("summary", ""),
                steps_json=a.get("steps", []),
                reward_desc=a.get("reward_desc", ""),
                reward_min=a.get("reward_min", 0),
                reward_max=a.get("reward_max", 0),
                is_capped=bool(a.get("is_capped", False)),
                est_minutes=a.get("est_minutes", 1),
                requires_spend=bool(a.get("requires_spend", False)),
                min_spend=a.get("min_spend", 0),
                requires_nfc=bool(a.get("requires_nfc", False)),
                requires_signup=bool(a.get("requires_signup", False)),
                requires_invite=bool(a.get("requires_invite", False)),
                region=a.get("region", "全国"),
                start_at=start,
                end_at=end,
                source_name=a.get("source_name", ""),
                source_url=a.get("source_url", ""),
                status="active",
                published_at=published,
                updated_at=published,
                content_hash=content_hash(app_slug, a["title"], a["start_at"], a["end_at"]),
                created_at=published,
            )
            db.add(act)
            db.flush()
            activity_by_title[a["title"]] = act.id

    # 示例计划 + 演示打卡
    for idx, title in enumerate(DEMO_PLAN_TITLES):
        activity_id = activity_by_title.get(title)
        if not activity_id:
            continue
        plan = Plan(activity_id=activity_id, state="tracking", created_at=current - timedelta(days=4))
        db.add(plan)
        db.flush()

        if idx == 0:
            item = PlanItem(
                plan_id=plan.id, activity_id=activity_id, date=today, state="done",
                done_at=current.replace(hour=8, minute=12, second=0), actual_amount=3.2,
            )
            db.add(item)
            db.flush()
            db.add(Checkin(
                activity_id=activity_id, plan_item_id=item.id, date=today, amount=3.2,
                created_at=current.replace(hour=8, minute=12, second=0),
            ))
            for offset, amount in ((3, 1.8), (2, 2.6), (1, 3.2)):
                d = today - timedelta(days=offset)
                db.add(Checkin(
                    activity_id=activity_id, plan_item_id=None, date=d, amount=amount,
                    created_at=datetime(d.year, d.month, d.day, 8, 15, 0),
                ))
        else:
            db.add(PlanItem(plan_id=plan.id, activity_id=activity_id, date=today, state="todo"))

    # 记录“上次自动更新=现在”，这样首次启动不会立刻触发一次自动更新，
    # 而是等到用户设置的时间（默认次日 06:00）再跑。
    db.add(Setting(key=KEY_LAST_RUN, value=current.strftime("%Y-%m-%d %H:%M:%S"), updated_at=current))

    db.commit()
    log.info(
        "已初始化 %s 个 App、%s 条活动、%s 个示例计划（%s）",
        len(APPS), len(activity_by_title), len(DEMO_PLAN_TITLES), month_day(today),
    )
    return True
