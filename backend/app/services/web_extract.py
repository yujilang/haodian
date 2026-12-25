"""公开资讯抽取（best-effort）：360 资讯搜索 → 抓正文 → 规则抽取活动 → 严格校验。

设计原则：宁缺毋滥。
- 只接受同时满足以下条件的条目：提到 App 名称（或别名）、含福利关键词、
  正文里有**明确的活动起止/截止日期**、截止日不早于今天、金额合理；
- 没有写明期限的新闻一律不入库，避免生成“假活动”与过期提醒；
- 网络失败或解析不到时返回空结果 + 说明，由上层用精选源兜底。
"""
from __future__ import annotations

import html
import logging
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree  # noqa: F401  (保留标准库依赖说明)
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from .app_catalog import catalog_queries

log = logging.getLogger("haodian.web")

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
SEARCH_URL = "https://news.so.com/ns"
BOOST_WORDS = "红包|立减|立减金|优惠券|神券|满减|补贴|返现|折扣|抽奖|抽取|免费领|签到|福利|礼包|免单|直降|特惠|立省|满\\s*\\d+\\s*减"
NEGATIVE_WORDS = "行拘|诈骗|骗局|警惕|套现|洗钱|招聘|兼职|处罚|罚款|被判|犯罪|辟谣"

_PUNCT_RE = re.compile(r"[\s,，。;；:：!！?？、\"“”'‘’()（）【】\[\]《》<>…·•\-—_/\\|]+")


# ---------- HTTP ----------

def _decode(raw: bytes, content_type: str = "") -> str:
    candidates: list[str] = []
    m = re.search(r"charset=[\"']?([\w-]+)", content_type or "", re.I)
    if m:
        candidates.append(m.group(1))
    head = raw[:4096].decode("ascii", "ignore")
    m2 = re.search(r"charset=[\"']?([\w-]+)", head, re.I)
    if m2:
        candidates.append(m2.group(1))
    candidates += ["utf-8", "gb18030"]
    for enc in candidates:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


def _http_get(url: str, timeout: float = 6.0, max_bytes: int = 450_000) -> str:
    if not url.startswith(("http://", "https://")):
        raise ValueError("仅支持公开 http/https 地址")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9", "Accept": "text/html,application/json,*/*"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(max_bytes)
        ctype = resp.headers.get("Content-Type", "")
    return _decode(raw, ctype)


def strip_html(fragment: str) -> str:
    s = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", fragment or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


# ---------- 360 资讯搜索 ----------

def parse_pub_time(text: str, now: datetime) -> datetime | None:
    t = (text or "").strip()
    if not t:
        return None
    m = re.match(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?(?:\s*(\d{1,2}):(\d{2}))?", t)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                            int(m.group(4) or 0), int(m.group(5) or 0))
        except ValueError:
            return None
    m = re.match(r"^(\d+)\s*(分钟|小时|天)前", t)
    if m:
        n = int(m.group(1))
        unit = {"分钟": "minutes", "小时": "hours", "天": "days"}[m.group(2)]
        return now - timedelta(**{unit: n})
    if t.startswith("昨天"):
        return now - timedelta(days=1)
    if t.startswith("刚刚"):
        return now
    m = re.match(r"^(\d{1,2})[-/月](\d{1,2})", t)
    if m:
        try:
            d = date(now.year, int(m.group(1)), int(m.group(2)))
            if d > now.date():
                d = date(now.year - 1, d.month, d.day)
            return datetime(d.year, d.month, d.day, 0, 0)
        except ValueError:
            return None
    return None


def search_news(query: str, now: datetime, limit: int = 8) -> tuple[list[dict], str]:
    """在 360 资讯（按时间排序）里搜索，返回标准化条目；失败返回 ([], 错误说明)。"""
    url = f"{SEARCH_URL}?{urllib.parse.urlencode({'q': query})}&rank=pdate"
    try:
        body = _http_get(url, timeout=6.0)
    except Exception as exc:
        log.warning("资讯搜索失败 %s: %s", query, exc)
        return [], f"资讯搜索暂时不可用（{type(exc).__name__}）"

    items: list[dict] = []
    for block in re.findall(r'<li class="res-list[^"]*"[^>]*>.*?</li>', body, re.S):
        m_url = re.search(r'data-url="(https?://[^"]+)"', block) or re.search(r'href="(https?://[^"]+)"', block)
        m_title = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S)
        if not m_url or not m_title:
            continue
        m_sum = re.search(r'<p class="[^"]*summary[^"]*">(.*?)</p>', block, re.S)
        m_site = re.search(r"<cite[^>]*>(.*?)</cite>", block, re.S)
        m_time = re.search(r'<span class="[^"]*time[^"]*">(.*?)</span>', block, re.S)
        title = strip_html(m_title.group(1)).lstrip(".… ")
        if len(title) < 6:
            continue
        items.append(
            {
                "title": title,
                "url": html.unescape(m_url.group(1)),
                "summary": strip_html(m_sum.group(1)) if m_sum else "",
                "site": strip_html(m_site.group(1)) if m_site else "",
                "time_text": strip_html(m_time.group(1)) if m_time else "",
                "published": parse_pub_time(strip_html(m_time.group(1)) if m_time else "", now),
            }
        )
        if len(items) >= limit:
            break
    return items, ""


# ---------- 正文抓取 ----------

def fetch_article(url: str, timeout: float = 6.0) -> dict:
    """抓取文章正文纯文本与标题。失败抛异常。"""
    raw = _http_get(url, timeout=timeout)
    m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    page_title = strip_html(m.group(1)) if m else ""
    text = strip_html(raw)
    return {"title": page_title, "text": text[:20000]}


# ---------- 日期抽取 ----------

def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _year_for(ref: date, month: int, day: int) -> int:
    """无年份的“M月D日”：默认取参考日期的年份；若比参考日期早 180 天以上，按跨年处理。"""
    cand = _safe_date(ref.year, month, day)
    if cand is None:
        return ref.year
    if cand < ref - timedelta(days=180):
        return ref.year + 1
    return ref.year


_P_FULL = re.compile(
    r"(20\d{2})年(\d{1,2})月(\d{1,2})日[^0-9]{0,8}?(?:至|到|—|–|-|~|－|−)\s*(?:(20\d{2})年)?(?:(\d{1,2})月)?(\d{1,2})日"
)
_P_RANGE = re.compile(
    r"(?<!\d)(\d{1,2})月(\d{1,2})日(?:[（(][^）)]{0,12}[）)])?\s*(?:至|到|—|–|-|~|－|−)\s*(?:(\d{1,2})月)?(\d{1,2})日"
)
_P_SINCE = re.compile(
    r"(?:即日起|活动期间|活动时间|报名时间|领取时间|参与时间|有效期)[^。；;\n]{0,16}?(?:至|到|—|–|-|~|－|−)\s*(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日"
)
_P_DEADLINE = re.compile(
    r"(?:截止|截至)(?:日期|时间|到)?[^0-9。；;\n]{0,8}?(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日"
)
_P_BEFORE = re.compile(r"(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日(?:前|之前)?\s*(?:截止|结束|截至)")
_P_NUMERIC = re.compile(
    r"(20\d{2})[./-](\d{1,2})[./-](\d{1,2})\s*[-~至到—–]\s*(?:(20\d{2})[./-])?(\d{1,2})[./-](\d{1,2})"
)


def extract_date_range(text: str, today: date, pub_date: date | None = None) -> tuple[date, date] | None:
    """从正文里抽取活动起止日期。只返回通过合理性校验的第一个结果。"""
    if not text:
        return None
    pub = pub_date or today
    found: list[tuple[date, date]] = []

    for m in _P_FULL.finditer(text):
        y1, m1, d1 = int(m.group(1)), int(m.group(2)), int(m.group(3))
        start = _safe_date(y1, m1, d1)
        if not start:
            continue
        y2 = int(m.group(4)) if m.group(4) else y1
        m2 = int(m.group(5)) if m.group(5) else m1
        end = _safe_date(y2, m2, int(m.group(6)))
        if end and end < start and not m.group(4):
            end = _safe_date(y2 + 1, m2, int(m.group(6)))
        if start and end:
            found.append((start, end))

    for m in _P_NUMERIC.finditer(text):
        y1, m1, d1 = int(m.group(1)), int(m.group(2)), int(m.group(3))
        start = _safe_date(y1, m1, d1)
        if not start:
            continue
        y2 = int(m.group(4)) if m.group(4) else y1
        end = _safe_date(y2, int(m.group(5)), int(m.group(6)))
        if end and end < start and not m.group(4):
            end = _safe_date(y2 + 1, int(m.group(5)), int(m.group(6)))
        if start and end:
            found.append((start, end))

    for m in _P_RANGE.finditer(text):
        m1, d1 = int(m.group(1)), int(m.group(2))
        m2 = int(m.group(3)) if m.group(3) else m1
        d2 = int(m.group(4))
        ys = _year_for(pub, m1, d1)
        start = _safe_date(ys, m1, d1)
        end = _safe_date(ys, m2, d2)
        if start and end and end < start:
            end = _safe_date(ys + 1, m2, d2)
        if start and end:
            found.append((start, end))

    for m in _P_SINCE.finditer(text):
        ye = int(m.group(1)) if m.group(1) else _year_for(pub, int(m.group(2)), int(m.group(3)))
        end = _safe_date(ye, int(m.group(2)), int(m.group(3)))
        if end is None:
            continue
        if m.group(1) is None and end < pub - timedelta(days=120):
            end = _safe_date(ye + 1, int(m.group(2)), int(m.group(3)))
        if end:
            start = min(pub, today)
            if end >= start:
                found.append((start, end))

    for pat in (_P_DEADLINE, _P_BEFORE):
        for m in pat.finditer(text):
            ye = int(m.group(1)) if m.group(1) else _year_for(pub, int(m.group(2)), int(m.group(3)))
            end = _safe_date(ye, int(m.group(2)), int(m.group(3)))
            if end is None:
                continue
            if m.group(1) is None and end < pub - timedelta(days=120):
                end = _safe_date(ye + 1, int(m.group(2)), int(m.group(3)))
            if end:
                start = min(pub, today)
                if end >= start:
                    found.append((start, end))

    for start, end in found:
        if end < start:
            continue
        if end < today or end > today + timedelta(days=400):
            continue
        if start > today + timedelta(days=60):
            continue
        if (end - start).days > 400:
            continue
        return start, end
    return None


# ---------- 金额与标签抽取 ----------

def _plausible_amount(text: str) -> tuple[float, float]:
    """返回 (min_spend, reward_max)。识别“满 X 减 Y”优先，其次取带福利语境的最大金额。"""
    m = re.search(r"满\s*(\d+(?:\.\d+)?)\s*元?\s*减\s*(\d+(?:\.\d+)?)\s*元?", text)
    if m:
        spend, cut = float(m.group(1)), float(m.group(2))
        if 0 < cut <= 2000 and 0 < spend <= 100000:
            return spend, cut

    best = 0.0
    for mm in re.finditer(r"(\d+(?:\.\d+)?)\s*元", text[:8000]):
        try:
            val = float(mm.group(1))
        except ValueError:
            continue
        if val <= 0 or val > 2000:
            continue
        before = text[max(0, mm.start() - 8): mm.start()]
        if re.search(r"(满|消费|支付|充值|订单|门槛|人均|原价|价值|售价|售价约)\s*$", before):
            continue
        around = text[max(0, mm.start() - 14): mm.end() + 8]
        if not re.search(BOOST_WORDS + r"|最高|至高|领|得|享|送|奖", around):
            continue
        best = max(best, val)
    return 0.0, best


def _quote_sentence(text: str, aliases: list[str], max_len: int = 130) -> str:
    """挑一句同时提到 App 与福利的句子作为摘要。"""
    for sent in re.split(r"[。！？!?\n]", text[:9000]):
        s = sent.strip(" ，,；;")
        if len(s) < 8 or len(s) > 200:
            continue
        if any(a and a in s for a in aliases) and re.search(BOOST_WORDS, s):
            return s[:max_len]
    return ""


def _title_bigrams(title: str) -> set[str]:
    t = _PUNCT_RE.sub("", title)
    return {t[i:i + 2] for i in range(max(0, len(t) - 1))}


def _similar(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def clean_title(title: str) -> str:
    s = re.sub(r"^[.\s…·•]+", "", title or "")
    s = re.sub(r"\s*[-_|—–]\s*(新浪财经|新浪网|网易|搜狐网?|腾讯网?|中华网|快科技|东方财富网?)\s*$", "", s)
    s = re.sub(r"\s+", " ", s).strip(" ,，。")
    return s[:60]


# ---------- 单条抽取 ----------

def extract_activity(app, item: dict, page: dict, now: datetime) -> dict | None:
    """从一条资讯 + 正文中抽取活动；不满足严格条件返回 None。"""
    aliases = [a.strip() for a in (app.name + "," + (app.aliases or "")).split(",") if a.strip()]
    if not aliases:
        return None

    search_title = clean_title(item.get("title", ""))
    summary = item.get("summary", "")
    page_text = page.get("text", "") or ""
    page_title = clean_title(page.get("title", "")) if page.get("title") else ""

    head = f"{search_title} {summary}"
    if not any(a in head for a in aliases):
        return None
    if not re.search(BOOST_WORDS, head):
        return None
    if re.search(NEGATIVE_WORDS, head):
        return None

    # 标题优先用正文页标题（如果它同样相关且不像站点名）
    title = search_title
    if page_title and 8 <= len(page_title) <= 60 and any(a in page_title for a in aliases) and re.search(BOOST_WORDS, page_title):
        title = page_title

    body = f"{summary} {page_text}"
    today = now.date()
    pub_date = item.get("published").date() if item.get("published") else today
    dates = extract_date_range(body, today, pub_date)
    if dates is None:
        return None
    start_at, end_at = dates

    # 抽取依据的文本：优先摘要 + 正文前部
    basis = f"{summary} {page_text[:6000]}"
    min_spend, amount = _plausible_amount(basis)

    if re.search(r"抽奖|抽\d|盲盒|刮刮乐|幸运|赢取|抽最高|有机会抽", basis[:3000]):
        category = "lottery"
    elif min_spend > 0 or re.search(r"满\s*\d+\s*减|立减|满减|折扣|直降|特惠", basis[:4000]):
        category = "discount"
    elif re.search(r"券", basis[:4000]):
        category = "coupon"
    else:
        category = "cash"

    capped = category == "lottery" or bool(re.search(r"最高|至高|有机会|随机|封顶|上限", basis[:4000]))
    period_days = (end_at - start_at).days
    weekday: int | None = None
    if re.search(r"每天|每日|天天|日签|签到", basis[:4000]) and period_days >= 2:
        cadence = "daily"
    else:
        wd = re.search(r"每周([一二三四五六日天])", basis[:4000])
        cadence_map = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 0, "天": 0}
        if wd:
            cadence, weekday = "weekly", cadence_map[wd.group(1)]
        else:
            cadence = "once"

    no_threshold = "无门槛" in basis[:4000]
    requires_spend = (not no_threshold) and (
        min_spend > 0 or category == "coupon" or bool(re.search(r"消费|下单|购买|实付|支付满", basis[:3000]))
    )
    if min_spend > 0:
        requires_spend = True

    if amount > 0:
        if category == "lottery":
            reward_desc = f"抽最高 ¥{amount:g} 奖励"
        elif min_spend > 0:
            reward_desc = f"满 {min_spend:g} 减 {amount:g}"
        elif capped:
            reward_desc = f"至高 ¥{amount:g}"
        else:
            reward_desc = f"¥{amount:g} 左右"
    else:
        reward_desc = "随机红包" if category == "cash" and "红包" in basis[:2000] else "优惠（金额以页面为准）"

    est_minutes = 1.5
    if re.search(r"签到|领取|扫一扫|扫码", basis[:1500]):
        est_minutes = 1.0
    elif re.search(r"抽奖|抢|支付|下单|合成", basis[:1500]):
        est_minutes = 2.0

    sentence = _quote_sentence(page_text, aliases) or _quote_sentence(summary, aliases)
    if not sentence:
        sentence = f"{title}（{start_at.month}月{start_at.day}日至{end_at.month}月{end_at.day}日）"[:130]
    if not sentence.endswith("。"):
        sentence = sentence.rstrip("，,；;") + "。"

    site = item.get("site") or "公开资讯"
    published_dt = item.get("published") or now

    return {
        "app": app.slug,
        "title": title[:160],
        "category": category,
        "cadence": cadence,
        "weekday": weekday,
        "summary": sentence[:4000],
        "steps": [
            f"打开{app.name}，搜索或进入该活动页面（活动时间 {start_at.month}/{start_at.day}–{end_at.month}/{end_at.day}）",
            "按活动规则完成操作，留意是否需要消费、报名或邀请好友",
            "完成后回薅点打卡，按实际到手金额入账",
        ],
        "reward_desc": reward_desc[:120],
        "reward_min": 0,
        "reward_max": amount,
        "is_capped": capped,
        "est_minutes": est_minutes,
        "requires_spend": requires_spend,
        "min_spend": min_spend,
        "requires_nfc": "碰一下" in basis[:3000] or "NFC" in basis[:3000],
        "requires_signup": bool(re.search(r"入会|开户|首绑|绑卡|报名|注册", basis[:3000])),
        "requires_invite": bool(re.search(r"邀请好友|拉新|好友助力|分享给好友", basis[:3000])),
        "region": "全国",
        "start_at": start_at.isoformat(),
        "end_at": end_at.isoformat(),
        "source_name": site[:80],
        "source_url": item.get("url", "")[:500],
        "published_at": published_dt.strftime("%Y-%m-%d %H:%M:%S"),
    }


# ---------- 对外入口 ----------

def extract_for_app(app, *, now: datetime | None = None, limit: int = 4, fetch_limit: int = 5) -> tuple[list[dict], dict]:
    """执行一次公开资讯抽取，返回 (活动列表, 诊断统计)。任何异常都降级为空结果。"""
    now = now or datetime.now().replace(microsecond=0)
    stats = {"queries": 0, "results": 0, "fetched": 0, "accepted": 0, "note": "", "error": ""}
    try:
        queries = catalog_queries(app)[:2]
        aliases = [a.strip() for a in (app.name + "," + (app.aliases or "")).split(",") if a.strip()]
        raw_items: list[dict] = []
        errors: list[str] = []
        for q in queries:
            stats["queries"] += 1
            found, err = search_news(q, now, limit=8)
            if err:
                errors.append(err)
            raw_items += found

        # 去重 + 时效/相关性预筛
        seen_urls: set[str] = set()
        candidates: list[dict] = []
        for it in raw_items:
            url = it.get("url", "")
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            head = f"{it.get('title', '')} {it.get('summary', '')}"
            if not any(a in head for a in aliases):
                continue
            if not re.search(BOOST_WORDS, head) or re.search(NEGATIVE_WORDS, head):
                continue
            pub = it.get("published")
            if pub is not None and (now - pub).days > 10:
                continue
            if pub is not None and (pub - now).days > 1:
                continue
            candidates.append(it)

        stats["results"] = len(candidates)
        candidates.sort(key=lambda x: x.get("published") or datetime.min, reverse=True)
        picked = candidates[:fetch_limit]

        pages: dict[str, dict] = {}
        if picked:
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = {pool.submit(fetch_article, it["url"]): it["url"] for it in picked}
                for fut, url in futures.items():
                    try:
                        pages[url] = fut.result(timeout=8)
                    except Exception:
                        pages[url] = {"title": "", "text": ""}
        stats["fetched"] = sum(1 for p in pages.values() if p.get("text"))

        accepted: list[dict] = []
        seen_titles: list[set[str]] = []
        for it in picked:
            page = pages.get(it["url"])
            if not page or not page.get("text"):
                continue
            try:
                act = extract_activity(app, it, page, now)
            except Exception:
                log.exception("抽取单条资讯失败: %s", it.get("url"))
                act = None
            if not act:
                continue
            grams = _title_bigrams(act["title"])
            if any(_similar(grams, prev) >= 0.62 for prev in seen_titles):
                continue
            seen_titles.append(grams)
            accepted.append(act)
            if len(accepted) >= limit:
                break

        stats["accepted"] = len(accepted)
        if errors and not accepted:
            stats["error"] = errors[0]
        elif not accepted:
            stats["note"] = "公开资讯里没有找到带明确活动期限的新活动"
        return accepted, stats
    except Exception as exc:  # 不让抽取问题影响刷新
        log.warning("公开资讯抽取异常: %s", exc)
        stats["error"] = f"公开资讯抽取异常（{type(exc).__name__}）"
        return [], stats
