"""日期、金额与格式化工具。"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"]


def today() -> date:
    return date.today()


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


def js_round(x: float) -> int:
    """模拟 JS Math.round（四舍五入，而非 Python 的银行家舍入）。"""
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def round2(n: float | Decimal | None) -> float:
    v = Decimal(str(float(n or 0))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(v)


def money_text(n: float | Decimal | None) -> str:
    """金额文案：整数不带小数（3.0 -> 3），与前端 ¥ 展示一致。"""
    v = round2(n)
    return str(int(v)) if v == int(v) else str(v)


def fmt_date(d: date) -> str:
    return d.strftime("%Y-%m-%d")


def fmt_dt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def month_day(d: date) -> str:
    return f"{d.month}月{d.day}日"


def weekday_of(d: date) -> int:
    """0=周日 … 6=周六（与 JS getDay() 一致）。"""
    return (d.weekday() + 1) % 7


def diff_days(a: date, b: date) -> int:
    return (b - a).days


def add_days(d: date, n: int) -> date:
    return d + timedelta(days=n)
