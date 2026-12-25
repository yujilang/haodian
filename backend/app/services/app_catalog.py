"""App 名称核验：内置中文 App 目录 + App Store（iTunes Search API）联网搜索。

用户输入一个 App 名称后，后台同时查两处：
1. 内置目录：常见支付 / 银行 / 生活消费类 App 的规范名称、别名、开发者、iOS bundle id；
2. App Store 中国区搜索：拿用户输入的名称去 iTunes Search API 搜索，按名称吻合度打分。

只有得分 >= 70（规范名一致、前缀一致、或完整包含）才算“核验通过”；
候选会返回给前端让用户确认，避免同名 App 误订。
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import unicodedata
import urllib.parse
import urllib.request

log = logging.getLogger("haodian.catalog")

PASS_SCORE = 70
ITUNES_URL = "https://itunes.apple.com/search"
STORE_TTL_SECONDS = 600

# 常见中文 App 目录：slug / 规范名 / 别名 / 主题色 / 开发者 / bundle id / 抽取时的公开资讯查询词
CATALOG: list[dict] = [
    {"slug": "alipay", "name": "支付宝", "aliases": ["支付宝", "Alipay"], "color": "#1677FF", "developer": "蚂蚁集团", "bundle_id": "com.alipay.iphoneclient", "genre": "生活", "queries": ["支付宝 红包 活动", "支付宝 立减 优惠"]},
    {"slug": "unionpay", "name": "云闪付", "aliases": ["云闪付", "银联云闪付"], "color": "#E4393C", "developer": "中国银联", "bundle_id": "com.unionpay.chspos", "genre": "财务", "queries": ["云闪付 红包 活动", "云闪付 立减 优惠"]},
    {"slug": "cmb", "name": "招商银行", "aliases": ["招商银行", "招行", "掌上生活"], "color": "#C8102E", "developer": "招商银行", "bundle_id": "com.cmbchina.ccd.pluto.cmbActivity", "genre": "财务", "queries": ["招商银行 立减金 活动", "招商银行 红包 活动"]},
    {"slug": "meituan", "name": "美团", "aliases": ["美团", "美团外卖"], "color": "#FFB100", "developer": "北京三快在线科技有限公司", "bundle_id": "com.meituan.imeituan", "genre": "生活", "queries": ["美团 神券 活动", "美团外卖 红包 活动"]},
    {"slug": "wechat", "name": "微信", "aliases": ["微信", "微信支付", "WeChat"], "color": "#07C160", "developer": "腾讯", "bundle_id": "com.tencent.xin", "genre": "社交", "queries": ["微信支付 立减 活动", "微信 红包 活动"]},
    {"slug": "taobao", "name": "淘宝", "aliases": ["淘宝", "Taobao"], "color": "#FF5000", "developer": "阿里巴巴", "bundle_id": "com.taobao.taobao4iphone", "genre": "购物", "queries": ["淘宝 红包 活动", "淘宝 签到 红包"]},
    {"slug": "jd", "name": "京东", "aliases": ["京东", "JD"], "color": "#E1251B", "developer": "北京京东世纪贸易有限公司", "bundle_id": "com.360buy.jdmobile", "genre": "购物", "queries": ["京东 红包 活动", "京东 优惠券 活动"]},
    {"slug": "pdd", "name": "拼多多", "aliases": ["拼多多"], "color": "#E02E24", "developer": "上海寻梦信息技术有限公司", "bundle_id": "com.xunmeng.pinduoduo", "genre": "购物", "queries": ["拼多多 红包 活动", "拼多多 优惠券 活动"]},
    {"slug": "douyin", "name": "抖音", "aliases": ["抖音", "抖音极速版"], "color": "#161823", "developer": "北京抖音科技有限公司", "bundle_id": "com.ss.iphone.ugc.Aweme", "genre": "娱乐", "queries": ["抖音 红包 活动", "抖音 优惠券 活动"]},
    {"slug": "kuaishou", "name": "快手", "aliases": ["快手", "快手极速版"], "color": "#FF4906", "developer": "北京快手科技有限公司", "bundle_id": "com.jiangjia.gif", "genre": "娱乐", "queries": ["快手 红包 活动"]},
    {"slug": "didi", "name": "滴滴出行", "aliases": ["滴滴", "滴滴出行"], "color": "#FF7F41", "developer": "北京小桔科技有限公司", "bundle_id": "com.xiaojukeji.didi", "genre": "出行", "queries": ["滴滴 优惠券 活动", "滴滴出行 打车券"]},
    {"slug": "eleme", "name": "饿了么", "aliases": ["饿了么"], "color": "#0099FF", "developer": "上海拉扎斯信息科技有限公司", "bundle_id": "me.ele.ios.eleme", "genre": "生活", "queries": ["饿了么 红包 活动", "饿了么 优惠券"]},
    {"slug": "amap", "name": "高德地图", "aliases": ["高德", "高德地图"], "color": "#00A0E9", "developer": "高德软件有限公司", "bundle_id": "com.autonavi.amapiphonepro", "genre": "出行", "queries": ["高德 打车 优惠 活动"]},
    {"slug": "hema", "name": "盒马", "aliases": ["盒马", "盒马鲜生"], "color": "#1E88E5", "developer": "上海盒马网络科技有限公司", "bundle_id": "com.wudaokou.hippo", "genre": "生活", "queries": ["盒马 优惠 活动", "盒马 红包 活动"]},
    {"slug": "luckin", "name": "瑞幸咖啡", "aliases": ["瑞幸", "瑞幸咖啡", "luckin"], "color": "#123B8C", "developer": "瑞幸咖啡", "bundle_id": "com.luckin.client.luckincoffee", "genre": "美食", "queries": ["瑞幸 优惠券 活动", "瑞幸咖啡 9.9 活动"]},
    {"slug": "boc", "name": "中国银行", "aliases": ["中国银行", "中行"], "color": "#B01F24", "developer": "中国银行", "bundle_id": "cn.boc.mobilebank", "genre": "财务", "queries": ["中国银行 立减金 活动", "中国银行 优惠 活动"]},
    {"slug": "icbc", "name": "中国工商银行", "aliases": ["工商银行", "工行", "中国工商银行"], "color": "#C7000B", "developer": "中国工商银行", "bundle_id": "com.icbc.mobilebank", "genre": "财务", "queries": ["工商银行 立减金 活动", "工商银行 优惠 活动"]},
    {"slug": "ccb", "name": "中国建设银行", "aliases": ["建设银行", "建行", "中国建设银行"], "color": "#0055A6", "developer": "中国建设银行", "bundle_id": "com.ccb.ccbiphonebank", "genre": "财务", "queries": ["建设银行 立减金 活动", "建设银行 优惠 活动"]},
    {"slug": "abc", "name": "中国农业银行", "aliases": ["农业银行", "农行", "中国农业银行"], "color": "#00843D", "developer": "中国农业银行", "bundle_id": "com.abc.mobilebank", "genre": "财务", "queries": ["农业银行 立减金 活动", "农业银行 优惠 活动"]},
    {"slug": "bocom", "name": "交通银行", "aliases": ["交通银行", "交行"], "color": "#005BAC", "developer": "交通银行", "bundle_id": "com.bankcomm.mobilebank", "genre": "财务", "queries": ["交通银行 立减金 活动", "交通银行 优惠 活动"]},
    {"slug": "psbc", "name": "邮储银行", "aliases": ["邮储银行", "邮政储蓄银行"], "color": "#00843D", "developer": "中国邮政储蓄银行", "bundle_id": "com.psbc.mobilebank", "genre": "财务", "queries": ["邮储银行 立减金 活动", "邮储银行 优惠 活动"]},
    {"slug": "pab", "name": "平安银行", "aliases": ["平安银行", "平安口袋银行"], "color": "#F05A23", "developer": "平安银行", "bundle_id": "com.pingan.bank", "genre": "财务", "queries": ["平安银行 立减金 活动", "平安银行 优惠 活动"]},
    {"slug": "spdb", "name": "浦发银行", "aliases": ["浦发银行", "浦发"], "color": "#0A3D91", "developer": "上海浦东发展银行", "bundle_id": "com.spdb.mobilebank", "genre": "财务", "queries": ["浦发银行 立减金 活动", "浦发银行 优惠 活动"]},
    {"slug": "citic", "name": "中信银行", "aliases": ["中信银行", "中信"], "color": "#D71920", "developer": "中信银行", "bundle_id": "com.citic.bank", "genre": "财务", "queries": ["中信银行 立减金 活动", "中信银行 优惠 活动"]},
    {"slug": "cib", "name": "兴业银行", "aliases": ["兴业银行"], "color": "#0B4EA2", "developer": "兴业银行", "bundle_id": "com.cib.bank", "genre": "财务", "queries": ["兴业银行 立减金 活动", "兴业银行 优惠 活动"]},
    {"slug": "cebbank", "name": "中国光大银行", "aliases": ["光大银行", "光大"], "color": "#7B2D8E", "developer": "中国光大银行", "bundle_id": "com.cebbank.bank", "genre": "财务", "queries": ["光大银行 立减金 活动", "光大银行 优惠 活动"]},
    {"slug": "cgb", "name": "广发银行", "aliases": ["广发银行", "广发"], "color": "#E60012", "developer": "广发银行", "bundle_id": "com.cgb.bank", "genre": "财务", "queries": ["广发银行 立减金 活动", "广发银行 优惠 活动"]},
    {"slug": "xhs", "name": "小红书", "aliases": ["小红书"], "color": "#FF2442", "developer": "行吟信息科技（上海）有限公司", "bundle_id": "com.xingin.xhs", "genre": "社交", "queries": ["小红书 红包 活动"]},
    {"slug": "xianyu", "name": "闲鱼", "aliases": ["闲鱼"], "color": "#FFDA00", "developer": "浙江阿里巴巴闲鱼网络科技有限公司", "bundle_id": "com.taobao.idlefish", "genre": "购物", "queries": ["闲鱼 红包 活动", "闲鱼 优惠 活动"]},
    {"slug": "ctrip", "name": "携程旅行", "aliases": ["携程", "携程旅行"], "color": "#2577E3", "developer": "携程旅行网", "bundle_id": "com.ctrip.Touch", "genre": "旅游", "queries": ["携程 优惠券 活动", "携程 补贴 活动"]},
    {"slug": "sf", "name": "顺丰速运", "aliases": ["顺丰", "顺丰速运"], "color": "#111111", "developer": "顺丰速运", "bundle_id": "com.sf-express.iphonepro", "genre": "生活", "queries": ["顺丰 优惠券 活动"]},
    {"slug": "bestpay", "name": "翼支付", "aliases": ["翼支付"], "color": "#F04E23", "developer": "天翼电子商务有限公司", "bundle_id": "com.chinatelecom.bestpayclient", "genre": "财务", "queries": ["翼支付 红包 活动", "翼支付 优惠 活动"]},
]

CATALOG_BY_SLUG = {c["slug"]: c for c in CATALOG}
COLOR_PALETTE = ["#2563EB", "#7C3AED", "#DB2777", "#EA580C", "#0D9488", "#4F46E5", "#B45309", "#0891B2", "#BE123C", "#15803D"]

_STORE_CACHE: dict[str, tuple[float, list[dict]]] = {}


# ---------- 规范化与工具 ----------

def norm(text: str) -> str:
    """全角转半角、转小写、去掉空白与常见装饰符号，便于名称比较。"""
    s = unicodedata.normalize("NFKC", text or "").lower()
    return re.sub(r"[\s·•・\-—–_\-:：,，.。!！?？'\"“”‘’（）()\[\]【】]+", "", s)


def clean_name(name: str) -> str:
    s = unicodedata.normalize("NFKC", name or "")
    return re.sub(r"\s+", " ", s).strip()


def _split_store_title(track_name: str) -> str:
    """App Store 标题通常是「支付宝-你的生活伙伴」，取破折号前的规范名。"""
    parts = re.split(r"\s*[-—–:：|]\s*", track_name or "", maxsplit=1)
    return (parts[0] or track_name or "").strip()


def catalog_entry(slug_or_name: str) -> dict | None:
    if slug_or_name in CATALOG_BY_SLUG:
        return CATALOG_BY_SLUG[slug_or_name]
    q = norm(slug_or_name)
    for c in CATALOG:
        if q == norm(c["name"]) or q in {norm(a) for a in c["aliases"]}:
            return c
    return None


def catalog_queries(app) -> list[str]:
    """取 App 对应的公开资讯查询词（优先用内置目录，其次用名称拼）。"""
    entry = catalog_entry(app.slug)
    if entry and entry.get("queries"):
        return list(entry["queries"])
    return [f"{app.name} 红包 活动", f"{app.name} 优惠 活动"]


def find_catalog(name: str = "", bundle_id: str = "") -> dict | None:
    """按 bundle_id 或规范名/别名找内置目录条目。"""
    bid = (bundle_id or "").strip()
    if bid:
        for c in CATALOG:
            if c["bundle_id"] == bid:
                return c
    q = norm(name)
    if not q:
        return None
    for c in CATALOG:
        if q == norm(c["name"]) or q in {norm(a) for a in c["aliases"]}:
            return c
    return None


def is_valid_name(name: str) -> tuple[bool, str]:
    if not name:
        return False, "请输入 App 名称"
    if len(name) > 30:
        return False, "App 名称太长了，请输入 30 个字以内的名称"
    if not re.search(r"[\u4e00-\u9fffA-Za-z]", name):
        return False, "请输入 App 的名称（中文或英文）"
    return True, ""


def pick_color(name: str, catalog: dict | None = None) -> str:
    if catalog and catalog.get("color"):
        return catalog["color"]
    digest = hashlib.sha1(norm(name).encode("utf-8")).hexdigest()
    return COLOR_PALETTE[int(digest[:4], 16) % len(COLOR_PALETTE)]


def make_slug(name: str, bundle_id: str = "", catalog: dict | None = None) -> str:
    if catalog:
        return catalog["slug"]
    seed = bundle_id or norm(name)
    return "app-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8]


# ---------- App Store 联网搜索 ----------

def _fetch_store(name: str) -> list[dict]:
    """调用 iTunes Search API（中国大陆区）。失败抛异常，由上层降级。"""
    now = time.time()
    cached = _STORE_CACHE.get(name)
    if cached and now - cached[0] < STORE_TTL_SECONDS:
        return cached[1]
    params = urllib.parse.urlencode(
        {"term": name, "country": "cn", "entity": "software", "limit": 6, "lang": "zh_cn"}
    )
    req = urllib.request.Request(
        f"{ITUNES_URL}?{params}",
        headers={"User-Agent": "haodian-app-validator/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=6) as resp:
        payload = json.loads(resp.read().decode("utf-8", "replace"))
    results = payload.get("results") if isinstance(payload, dict) else []
    cleaned: list[dict] = []
    for r in results or []:
        if not isinstance(r, dict) or not r.get("trackName"):
            continue
        cleaned.append(
            {
                "name": _split_store_title(str(r.get("trackName"))),
                "title": str(r.get("trackName")),
                "developer": str(r.get("sellerName") or r.get("artistName") or ""),
                "bundle_id": str(r.get("bundleId") or ""),
                "icon_url": str(r.get("artworkUrl512") or r.get("artworkUrl100") or ""),
                "genre": str(r.get("primaryGenreName") or ""),
                "track_url": str(r.get("trackViewUrl") or ""),
                "rating_count": int(r.get("userRatingCount") or 0),
                "average_rating": float(r.get("averageUserRating") or 0),
            }
        )
    _STORE_CACHE[name] = (now, cleaned)
    return cleaned


def _score_store_item(query_norm: str, item: dict) -> int:
    name_norm = norm(item["name"])
    title_norm = norm(item.get("title", ""))
    if not name_norm:
        return 0
    if query_norm == name_norm:
        return 100
    if len(query_norm) >= 2 and (name_norm.startswith(query_norm) or query_norm.startswith(name_norm)):
        return 88
    if len(query_norm) >= 2 and query_norm in title_norm:
        return 78
    return 0


def _candidate(source: str, *, name: str, title: str = "", developer: str = "", bundle_id: str = "",
               icon_url: str = "", genre: str = "", track_url: str = "", rating_count: int = 0,
               score: int = 0, color: str = "") -> dict:
    return {
        "name": name,
        "title": title or name,
        "developer": developer,
        "bundle_id": bundle_id,
        "icon_url": icon_url,
        "genre": genre,
        "track_url": track_url,
        "rating_count": rating_count,
        "source": source,
        "color": color,
        "score": score,
    }


def validate_app_name(name: str) -> dict:
    """核验用户输入的 App 名称。返回候选列表与是否通过。"""
    query = clean_name(name)
    ok, reason = is_valid_name(query)
    if not ok:
        raise ValueError(reason)
    qn = norm(query)
    checked: list[str] = ["内置 App 目录"]
    notes: list[str] = []
    by_key: dict[str, dict] = {}

    # 1) 内置目录
    for c in CATALOG:
        names = [c["name"], *c["aliases"]]
        score = 0
        for n in names:
            nn = norm(n)
            if not nn:
                continue
            if nn == qn:
                score = 100
                break
            if score < 88 and len(qn) >= 2 and (nn.startswith(qn) or qn.startswith(nn)):
                score = 88
            elif score < 78 and len(qn) >= 2 and qn in nn and len(nn) <= 10:
                score = 78
        if score < PASS_SCORE:
            continue
        cand = _candidate(
            "catalog", name=c["name"], developer=c["developer"], bundle_id=c["bundle_id"],
            genre=c["genre"], score=score, color=c["color"],
        )
        by_key[c["bundle_id"] or norm(c["name"])] = cand
    # 预先登记“规范名”键：App Store 里同名的 App 会合并到目录候选上（补图标 / 评分，不重复出现）
    for cand in list(by_key.values()):
        by_key["name:" + norm(cand["name"])] = cand

    # 2) App Store 联网搜索
    store_ok = True
    try:
        store_items = _fetch_store(query)
        checked.append("App Store 搜索（中国大陆区）")
    except Exception as exc:  # 网络/解析失败时降级到内置目录
        store_items = []
        store_ok = False
        notes.append(f"App Store 搜索暂时不可用（{type(exc).__name__}），本次只用内置目录核验")
        log.warning("iTunes 搜索失败: %s", exc)

    for item in store_items:
        score = _score_store_item(qn, item)
        if score < PASS_SCORE:
            continue
        # 按“规范名”去重：同名 App Store 结果只保留评分最高的一个；命中目录则合并
        name_key = "name:" + norm(item["name"])
        cand = by_key.get(name_key)
        if cand is not None:
            if cand["source"] in ("app_store", "catalog", "catalog+app_store"):
                cand["source"] = "catalog+app_store" if ("catalog" in cand["source"] or cand["source"] == "catalog") else "app_store"
            cand["icon_url"] = cand["icon_url"] or item.get("icon_url", "")
            cand["track_url"] = cand["track_url"] or item.get("track_url", "")
            cand["title"] = cand["title"] if cand["source"].startswith("catalog") else (item.get("title") or cand["title"])
            if item.get("rating_count", 0) > cand.get("rating_count", 0):
                cand["rating_count"] = item["rating_count"]
            cand["score"] = max(cand["score"], score)
        else:
            by_key[name_key] = _candidate(
                "app_store", name=item["name"], title=item.get("title", ""), developer=item.get("developer", ""),
                bundle_id=item.get("bundle_id", ""), icon_url=item.get("icon_url", ""), genre=item.get("genre", ""),
                track_url=item.get("track_url", ""), rating_count=item.get("rating_count", 0), score=score,
                color=pick_color(item["name"]),
            )

    # 同一候选可能挂在多个键下（bundle_id / 规范名），按对象身份去重
    unique: dict[int, dict] = {}
    for cand in by_key.values():
        unique.setdefault(id(cand), cand)
    candidates = sorted(unique.values(), key=lambda c: (-c["score"], -c["rating_count"]))
    candidates = [c for c in candidates if c["score"] >= PASS_SCORE][:4]
    best = candidates[0] if candidates else None
    valid = best is not None
    confidence = "high" if best and best["score"] >= 88 else ("medium" if best else "none")

    if valid and best:
        origin = {"catalog": "内置目录", "app_store": "App Store", "catalog+app_store": "内置目录与 App Store"}[best["source"]]
        note = f"已在{origin}核验：{best['name']}" + (f"（{best['developer']}）" if best.get("developer") else "")
    elif not store_ok:
        note = "内置目录没有收录这个 App，且 App Store 暂时无法访问，请稍后再试"
    else:
        note = "内置目录与 App Store 都没有找到匹配的 App，请检查名称是否与商店里的名称一致"

    return {
        "query": query,
        "valid": valid,
        "confidence": confidence,
        "best": best,
        "candidates": candidates,
        "checked": checked,
        "store_available": store_ok,
        "note": note,
    }
