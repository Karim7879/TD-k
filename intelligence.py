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
_cache = {}

def _cached(key, ttl, fn):
    if key not in _cache or time.time() - _cache[key][0] > ttl:
        _cache[key] = (time.time(), fn())
    return _cache[key][1]

def _n(pattern, text):
    return len(re.findall(pattern, text, re.I))

def analyze_news(items, now=None):
    """items: [{source,title,ts}] — صلة، حداثة (نصف عمر 12 ساعة)، وحذف المكرر."""
    now = now or time.time()
    out, seen = [], []
    for it in items:
        words = set(re.findall(r"\w+", it["title"].lower()))
        if any(len(words & s) / max(1, len(words | s)) > 0.6 for s in seen):
            continue
        seen.append(words)
        topics = [k for k, (_, p) in TOPICS.items() if _n(p, it["title"])]
        if not topics:
            continue
        u, d = _n(UP, it["title"]), _n(DOWN, it["title"])
        age_h = max(0, now - (it.get("ts") or now - 86400)) / 3600
        weight = max(TOPICS[t][0] for t in topics) * 0.5 ** (age_h / 12)
        out.append({**it, "topics": topics, "weight": round(weight, 3),
                    "sentiment": (u - d) / (u + d) if u + d else 0.0})
    scored = sum(1 for x in out if x["sentiment"])
    total = sum(x["weight"] for x in out if x["sentiment"])
    score = 100 * sum(x["sentiment"] * x["weight"] for x in out) / total if total else 0.0
    score *= min(1.0, scored / 10)  # عدد قليل من الأخبار يعني ثقة أقل
    return {"score": round(score, 1), "items": sorted(out, key=lambda x: -x["weight"]),
            "scored": scored}

def fetch_news():
    def run():
        import feedparser
        from news_engine import FEEDS
        items = []
        for source, url in FEEDS:
            try:
                r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
                for e in feedparser.parse(r.content).entries[:10]:
                    t = e.get("published_parsed")
                    items.append({"source": source, "title": e.get("title", ""),
                                  "summary": e.get("summary", ""),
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
