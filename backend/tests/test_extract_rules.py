"""规则测试：日期区间 / 金额 / 单条活动抽取（合成样例，不依赖网络）。"""
import sys
from datetime import date, datetime
from types import SimpleNamespace

sys.path.insert(0, ".")
from app.services.web_extract import _plausible_amount, extract_activity, extract_date_range  # noqa: E402

today = date(2026, 12, 25)
pub = date(2026, 12, 21)
cases = [
    ("活动时间：2026年12月20日至12月31日，每天可领。", (date(2026, 12, 20), date(2026, 12, 31))),
    ("本次活动即日起至12月31日结束。", (date(2026, 12, 21), date(2026, 12, 31))),
    ("活动期间（12月20日-12月31日）每天签到领红包。", (date(2026, 12, 20), date(2026, 12, 31))),
    ("报名时间：2026.12.20-12.31", (date(2026, 12, 20), date(2026, 12, 31))),
    ("领取截止12月31日", (date(2026, 12, 21), date(2026, 12, 31))),
    ("活动到1月15日截止", (date(2026, 12, 21), date(2027, 1, 15))),
    ("活动时间：2026年12月20日至2027年1月5日", (date(2026, 12, 20), date(2027, 1, 5))),
    ("活动时间：2026年9月1日至9月30日", None),
    ("每天都能领红包，快来参加。", None),
    ("活动时间：12月1日至12月31日，满100减20", (date(2026, 12, 1), date(2026, 12, 31))),
]
failed = 0
for txt, want in cases:
    got = extract_date_range(txt, today, pub)
    ok = (got == want) or (want is None and got is None)
    if not ok:
        failed += 1
    print("OK  " if ok else "FAIL", txt[:32], "=>", got)

amounts = [
    ("满100元减20元，每月一次", (100.0, 20.0)),
    ("最高立减5元", (0.0, 5.0)),
    ("抽99元支付宝红包", (0.0, 99.0)),
    ("满30减8元，最高优惠", (30.0, 8.0)),
    ("领取2~5元红包", (0.0, 5.0)),
]
for txt, want in amounts:
    got = _plausible_amount(txt)
    ok = got == want
    if not ok:
        failed += 1
    print("OK  " if ok else "FAIL", txt, "=>", got)

app = SimpleNamespace(name="支付宝", aliases="支付宝,Alipay", slug="alipay")
item = {
    "title": "支付宝碰一下红包活动开启，最高立减5元",
    "summary": "支付宝碰一下支付即可参与",
    "url": "https://example.com/a",
    "site": "示例新闻",
    "published": datetime(2026, 12, 24, 10, 0),
}
page = {
    "title": "支付宝碰一下红包活动开启",
    "text": "支付宝碰一下红包活动开启。活动时间：2026年12月24日至2026年12月31日，用户每天使用支付宝碰一下支付，最高立减5元，每天可参与1次。活动期间单笔实付满10元还能抽最高188元免单红包。",
}
act = extract_activity(app, item, page, datetime(2026, 12, 25, 22, 0))
print("activity:", {k: act[k] for k in ("title", "category", "cadence", "weekday", "reward_desc", "reward_max", "is_capped", "requires_spend", "requires_nfc", "start_at", "end_at", "source_name")} if act else None)
assert act is not None
assert act["start_at"] == "2026-12-24" and act["end_at"] == "2026-12-31"
assert act["cadence"] == "daily" and act["requires_nfc"] is True
# 没有期限的页面不应被接受
assert extract_activity(app, item, {"title": "", "text": "支付宝碰一下红包活动开启，最高立减5元，快来参加。"}, datetime(2026, 12, 25, 22, 0)) is None
print("FAILED:", failed)
sys.exit(1 if failed else 0)
