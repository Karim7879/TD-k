# intelligence.py — أخبار، مشاعر، تقويم اقتصادي، بنوك مركزية
import re, time, calendar
from datetime import datetime, timezone, timedelta

import requests

TOPICS = {  # الموضوع: (الوزن، نمط البحث)
    "central_bank": (1.0, r"\b(fed|fomc|powell|ecb|lagarde|rate (cut|hike|decision))\b"),
    "inflation": (0.9, r"\b(cpi|pce|ppi|inflation)\b"),
    "jobs": (0.8, r"\b(nfp|payrolls?|unemployment|jobless)\b"),
    "geopolitics": (0.8, r"\b(war|attack|sanctions?|missile|conflict|tariffs?)\b"),
    "gold_usd": (0.7, r"\b(gold|bullion|xau|dollar|dxy|yields?)\b"),
}
HAWK = r"\b(hawkish|rate hikes?|raise[sd]? (the )?(target|rates?)|tighten\w*|higher for longer|elevated inflation|restrictive)\b"
DOVE = r"\b(dovish|rate cuts?|lower(ed|s)? (the )?(target|rates?)|eas(e|ing)|accommodat\w+|weaken\w+ labor)\b"
UP = r"\b(safe.haven|rate cuts?|dovish|war|crisis|gold (rises|rall\w+|jumps|gains)|dollar (falls|weakens)|yields (fall|drop))\b"
DOWN = r"\b(rate hikes?|hawkish|gold (falls|drops|slides)|dollar (rises|strengthens|gains)|yields (rise|jump)|ceasefire)\b"
MAX_AGE_H = 48
FUTURE_SKEW_S = 300
ASSET_PATTERNS = {
    "XAUUSD": r"\b(gold|xau|bullion)\b",
    "EURUSD": r"\b(eur(e)?|euro)\b",
    "GBPUSD": r"\b(gbp|pound)\b",
    "USDJPY": r"\b(jpy|yen)\b",
    "USD": r"\b(usd|dollar|dxy)\b",
    "EUR": r"\b(eur(e)?|euro)\b",
    "GBP": r"\b(gbp|pound)\b",
    "JPY": r"\b(jpy|yen)\b",
}
_HORIZONS = {"1h": 2, "4h": 12, "1d": 48}
_cache = {}


def _cached(key, ttl, fn):
    if key not in _cache or time.time() - _cache[key][0] > ttl:
        _cache[key] = (time.time(), fn())
    return _cache[key][1]


def _n(pattern, text):
    return len(re.findall(pattern, text, re.I))


def linked_assets(text):
    """ربط العنوان بالأصول المؤثرة (مع تضاعف الدولار للذهب)."""
    found = [a for a, p in ASSET_PATTERNS.items() if re.search(p, text, re.I)]
    if re.search(r"\b(gold|xau|bullion)\b", text, re.I) and "USD" not in found:
        found.append("USD")
    return found or ["MARKET"]


def _horizon_score(items, half_life):
    total_w = total = 0.0
    for it in items:
        age = max(0.0, it.get("age_h", 0))
        w = it.get("weight", 0) * 0.5 ** (age / half_life)
        total_w += w
        total += it.get("sentiment", 0) * w
    return round(100 * total / total_w, 1) if total_w else 0.0


def _by_asset(items):
    out = {}
    for it in items:
        for asset in it.get("assets") or ["MARKET"]:
            cur = out.setdefault(asset, {"score": 0.0, "weight": 0.0, "count": 0})
            cur["weight"] += it.get("weight", 0)
            cur["score"] += it.get("sentiment", 0) * it.get("weight", 0)
            cur["count"] += 1
    for v in out.values():
        v["score"] = round(100 * v["score"] / v["weight"], 1) if v["weight"] else 0.0
    return out


def analyze_news(items, now=None):
    """items: [{source,title,ts}] — صلة، حداثة (نصف عمر 12 ساعة)،
    فلترة زمنية (48 ساعة)، حذف المكرر، ربط بالأصول، وأطر زمنية.
    """
    now = now or time.time()
    out, seen, dropped = [], [], 0
    for it in items:
        title = (it.get("title") or "").strip()
        if not title:
            dropped += 1
            continue
        ts = it.get("ts")
        if ts is None:
            age_h = 12.0  # مصدر بلا طابع زمني يُعامَل كحد أقدم معروف
        else:
            age_h = max(0.0, (now - ts) / 3600)
            if ts > now + FUTURE_SKEW_S or age_h > MAX_AGE_H:
                dropped += 1
                continue
        words = set(re.findall(r"\w+", title.lower()))
        if any(len(words & s) / max(1, len(words | s)) > 0.6 for s in seen):
            dropped += 1
            continue
        seen.append(words)
        topics = [k for k, (_, p) in TOPICS.items() if _n(p, title)]
        if not topics:
            dropped += 1
            continue
        u, d = _n(UP, title), _n(DOWN, title)
        weight = max(TOPICS[t][0] for t in topics) * 0.5 ** (age_h / 12)
        out.append({**it, "title": title, "topics": topics, "weight": round(weight, 3),
                    "sentiment": (u - d) / (u + d) if u + d else 0.0,
                    "age_h": round(age_h, 2),
                    "assets": linked_assets(title)})
    scored = sum(1 for x in out if x["sentiment"])
    total = sum(x["weight"] for x in out if x["sentiment"])
    score = 100 * sum(x["sentiment"] * x["weight"] for x in out) / total if total else 0.0
    score *= min(1.0, scored / 10)  # عدد قليل من الأخبار يعني ثقة أقل
    by_asset = _by_asset(out)
    horizons = {h: _horizon_score(out, hl) for h, hl in _HORIZONS.items()}
    return {
        "score": round(score, 1),
        "items": sorted(out, key=lambda x: -x["weight"]),
        "scored": scored,
        "dropped": dropped,
        "max_age_h": MAX_AGE_H,
        "horizons": horizons,
        "by_asset": by_asset,
        "as_of": datetime.fromtimestamp(now, timezone.utc).isoformat(),
    }


def fetch_news():
    def run():
        import feedparser
        from news_engine import FEEDS
        items = []
        for source, url in FEEDS:
            try:
                r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
                for e in feedparser.parse(r.content).entries[:10]:
                    t = e.get("published_parsed") or e.get("updated_parsed")
                    items.append({"source": source, "title": e.get("title", ""),
                                  "summary": e.get("summary", ""),
                                  "link": e.get("link", ""),
                                  "ts": calendar.timegm(t) if t else None})
            except Exception:
                continue
        return items
    return _cached("news", 600, run)


def central_bank_stance(items):
    """تشدد (+100) مقابل تيسير (-100) من بيانات Fed و ECB."""
    out = {}
    for bank in ("Federal Reserve", "ECB"):
        texts = [f"{i['title']} {i.get('summary', '')}" for i in items if i["source"] == bank]
        h = sum(_n(HAWK, t) for t in texts)
        d = sum(_n(DOVE, t) for t in texts)
        out[bank] = {"score": round(100 * (h - d) / (h + d)) if h + d else 0,
                     "hawkish": h, "dovish": d, "documents": len(texts)}
    return out


def fetch_calendar():
    """None تعني أن المصدر غير متاح (وليست: لا توجد أحداث)."""
    def run():
        try:
            r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=8)
            r.raise_for_status()
            return [{**e, "when": datetime.fromisoformat(e["date"]).astimezone(timezone.utc)}
                    for e in r.json()]
        except Exception:
            return None
    return _cached("calendar", 3600, run)


def blackout(events, now=None, minutes=30):
    """أول حدث دولاري عالي التأثير ضمن ±minutes."""
    now = now or datetime.now(timezone.utc)
    for e in events or []:
        if (e.get("country") == "USD" and e.get("impact") == "High"
                and abs(e["when"] - now) <= timedelta(minutes=minutes)):
            return e
    return None