# news_engine.py — أخبار من مصادر رسمية + AI + تقويم اقتصادي
import calendar
import json
import os
import re
import time
from ai import http as requests
import feedparser
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from config import AI_PROVIDER, OPENROUTER_API_KEY, OPENROUTER_MODEL, GROQ_API_KEY
from intelligence import linked_assets

FEEDS = [
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("ECB", "https://www.ecb.europa.eu/rss/press.html"),
    ("Google News: Gold", "https://news.google.com/rss/search?q=gold+price+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News: Fed", "https://news.google.com/rss/search?q=federal+reserve+OR+inflation+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News: Forex", "https://news.google.com/rss/search?q=forex+dollar+OR+euro+OR+yen+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News: Geopolitics", "https://news.google.com/rss/search?q=geopolitics+markets+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("CNBC Economy", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("ForexLive", "https://www.forexlive.com/feed/news"),
    ("FXStreet", "https://www.fxstreet.com/rss/news"),
    ("Investing Forex", "https://www.investing.com/rss/news_1.rss"),
    ("Kitco Gold", "https://www.kitco.com/rss/gold.xml"),
]

BULLISH_KW = [
    "gold rally", "gold rises", "safe haven", "inflation", "dollar weakens",
    "fed cuts", "rate cut", "geopolitical", "war", "crisis", "recession",
    "yields fall", "dxy drops", "bullion", "record high",
]
BEARISH_KW = [
    "gold falls", "gold drops", "dollar strengthens", "fed hikes", "rate hike",
    "yields rise", "risk on", "strong dollar", "dxy rises", "gold selloff",
    "profit taking", "hawkish",
]
CRITICAL_KW = ["fomc", "federal open market committee", "monetary policy", "rate decision"]
HIGH_KW = ["cpi", "inflation data", "nfp", "non-farm", "gdp", "unemployment", "powell", "lagarde"]
MAX_AGE_H = 24
FUTURE_SKEW_S = 300

_NEWS_CACHE = {"t": 0, "res": None}


def classify_assets(title):
    return linked_assets(title)


def link_news_to_assets(news_list):
    out = {}
    for n in news_list:
        for asset in n.get("assets") or classify_assets(n["title"]):
            out.setdefault(asset, []).append(n)
    return out


def _filter_time(ts, now=None):
    """(ts, age_h, ok) — المستقبل يُستثنى؛ بلا طابع يُعامَل 12 ساعة."""
    now = now or time.time()
    if ts is None:
        return None, 12.0, True
    if ts > now + FUTURE_SKEW_S:
        return None, 12.0, False
    return ts, (now - ts) / 3600, True

def _has(title, words):
    """مطابقة كلمة كاملة: war لا تطابق award."""
    t = title.lower()
    return any(re.search(rf"\b{re.escape(w)}\b", t) for w in words)

OFFICIAL = ("Federal Reserve", "ECB")

def _importance(title, age_h=0, source=""):
    # الوسم يوقف الإشارات: للبيانات الرسمية الحديثة فقط (المواعيد المجدولة يغطيها التقويم)
    if source not in OFFICIAL or age_h > 2:
        return ""
    if _has(title, CRITICAL_KW):
        return "🔥 حرج"
    if _has(title, HIGH_KW):
        return "⚠️ مهم"
    return ""

def fetch_all_news(limit_per_feed=6):
    per_feed, seen = [], set()
    for source, url in FEEDS:
        items = []
        try:
            r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            for entry in feedparser.parse(r.content).entries:
                title = entry.get("title", "").strip()
                t = entry.get("published_parsed") or entry.get("updated_parsed")
                ts = calendar.timegm(t) if t else None
                ts, age_h, ok = _filter_time(ts)
                if ok and title and title not in seen and age_h <= MAX_AGE_H:
                    seen.add(title)
                    items.append({"source": source, "title": title, "age_h": age_h,
                                  "ts": ts, "link": entry.get("link", ""),
                                  "assets": classify_assets(title)})
        except Exception as e:
            print(f"📰 {source}: فشل ({type(e).__name__})")
        items = sorted(items, key=lambda x: x["age_h"])[:limit_per_feed]
        print(f"📰 {source}: {len(items)} خبر")
        per_feed.append(items)
    # خبر من كل مصدر بالتناوب حتى يرى التحليل كل المصادر
    return [f[i] for i in range(limit_per_feed) for f in per_feed if i < len(f)]

def _fallback_vader(news_list):
    analyzer = SentimentIntensityAnalyzer()
    results = []
    total = 0.0
    for item in news_list:
        t = item["title"].lower()
        v = analyzer.polarity_scores(item["title"])["compound"]
        boost = sum(0.25 for kw in BULLISH_KW if _has(t, [kw])) - sum(0.25 for kw in BEARISH_KW if _has(t, [kw]))
        score = max(-1.0, min(1.0, v + boost))
        results.append({**item, "score": score})
        total += score
    avg = total / len(results) if results else 0.0
    return results, avg, "VADER + كلمات مفتاحية"

def _extract_json(text):
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
    return None

def _publisher(item):
    """عناوين Google News تنتهي باسم الناشر."""
    title, source = item["title"], item["source"]
    if source.startswith("Google News") and " - " in title:
        title, source = title.rsplit(" - ", 1)
    return title, source

def _ai_analyze(news_list):
    if not OPENROUTER_API_KEY:
        print("AI: لا يوجد OPENROUTER_API_KEY")
        return None
    titles = "\n".join(f"{i}. {n['title']}" for i, n in enumerate(news_list[:30]))
    prompt = (
        "You are a gold and forex analyst. From these headlines pick the 6 most market-moving for XAUUSD "
        "(skip irrelevant and duplicate ones). For each give a one or two sentence summary in Arabic and in English, "
        "based only on the headline, and its impact on gold. Return JSON only:\n"
        '{"items":[{"n":0,"ar":"...","en":"...","impact":"positive|negative|neutral"}]}\n\n' + titles
    )
    headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}", "X-Title": "TD-K Gold"}
    for model in dict.fromkeys([OPENROUTER_MODEL, "openrouter/free"]):
        try:
            r = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, timeout=60,
                              json={"model": model, "temperature": 0.1,
                                    "messages": [{"role": "user", "content": prompt}]})
            if r.status_code != 200:
                print(f"AI [{model}]: HTTP {r.status_code} {r.text[:150]}")
                continue
            data = _extract_json(r.json()["choices"][0]["message"]["content"])
            digest = []
            for x in data["items"][:6]:
                n = news_list[int(x["n"])]
                title, source = _publisher(n)
                score = {"positive": 1, "negative": -1}.get(x.get("impact"), 0)
                digest.append({"ar": x["ar"], "en": x["en"], "title": title, "source": source,
                               "score": score, "age_h": n["age_h"], "origin": n["source"],
                               "link": n.get("link", "")})
            if digest:
                return digest
        except Exception as e:
            print(f"AI error [{model}]:", type(e).__name__, e)
    return None

def _clean(text):
    """رموز تنسيق تيليغرام داخل العنوان تُفسد الرسالة كلها."""
    return re.sub(r"[\[\]_*`]", " ", text) if text else text

def _linked(name, url):
    """اسم المصدر رابطاً أزرق يمكن الضغط عليه."""
    name = _clean(name)
    if not url.startswith("http"):
        return name
    return f"[{name}]({url.replace('(', '%28').replace(')', '%29')})"

def _build_summary():
    news = fetch_all_news()
    if not news:
        return {"avg": 0.0, "bullish": [], "bearish": [], "digest": [], "count": 0,
                "reason": "لا توجد أخبار", "mode": "fallback",
                "fallback_reason": "لا توجد أخبار", "by_asset": {}, "assets": []}
    ai_digest = _ai_analyze(news)
    if ai_digest:
        digest = ai_digest
        avg = sum(n["score"] for n in digest) / len(digest)
        reason = "تحليل بالذكاء الاصطناعي"
        mode, fallback_reason = "ai", None
    else:
        scored, avg, reason = _fallback_vader(news)
        digest = []
        for n in sorted(scored, key=lambda x: -abs(x["score"]))[:6]:
            title, source = _publisher(n)
            digest.append({"ar": None, "en": title, "title": title, "source": source,
                           "score": n["score"], "age_h": n["age_h"], "origin": n["source"],
                           "link": n.get("link", ""), "ts": n.get("ts")})
        mode, fallback_reason = "fallback", "AI غير متاح: VADER + كلمات مفتاحية"
    for n in digest:
        n["importance"] = _importance(n["title"], n["age_h"], n["origin"])
        n["assets"] = classify_assets(n["title"])
        n["source"] = _linked(n["source"], n.get("link", ""))
        n["ar"], n["en"] = _clean(n["ar"]), _clean(n["en"])
    return {
        "avg": avg, "count": len(news), "reason": reason, "mode": mode,
        "fallback_reason": fallback_reason, "digest": digest,
        "by_asset": link_news_to_assets(digest),
        "assets": sorted(link_news_to_assets(digest).keys()),
        "bullish": [n for n in digest if n["score"] > 0.1],
        "bearish": [n for n in digest if n["score"] < -0.1],
    }

def get_news_summary():
    """تُحفظ النتيجة ساعة في Supabase حتى لا تُستهلك حصة الذكاء الاصطناعي المجانية."""
    now = time.time()
    if _NEWS_CACHE["res"] and now - _NEWS_CACHE["t"] < 600:
        return _NEWS_CACHE["res"]
    try:
        from db import load_json
        saved = load_json("news_cache")
    except Exception:
        saved = None
    if saved and now - saved["t"] < 3600:
        res, t = saved["res"], saved["t"]
    else:
        res, t = _build_summary(), now
        try:
            from db import save_json
            save_json("news_cache", {"t": t, "res": res})
        except Exception as e:
            print("news cache:", type(e).__name__)
    _NEWS_CACHE.update(t=now, res=res)
    return res

TEXT = {
    "ar": {"head": "📰 *أهم أخبار السوق — TD-K*", "source": "المصدر", "impact": "التأثير على الذهب",
           1: "إيجابي 🟢", -1: "سلبي 🔴", 0: "محايد ⚪", "none": "لا توجد أخبار حالياً",
           "noai": "⚠️ الذكاء الاصطناعي غير متاح الآن: العناوين بالإنجليزية والتقييم تقريبي", "foot": "⚠️ تحليل آلي — ليست نصيحة مالية"},
    "en": {"head": "📰 *Top market news — TD-K*", "source": "Source", "impact": "Impact on gold",
           1: "Positive 🟢", -1: "Negative 🔴", 0: "Neutral ⚪", "none": "No news right now",
           "noai": "⚠️ AI unavailable: raw headlines, rough ratings", "foot": "⚠️ Automated analysis — not financial advice"},
}

def build_news_message(lang="ar"):
    L = TEXT.get(lang, TEXT["ar"])
    digest = get_news_summary().get("digest", [])
    lines = [L["head"], "━━━━━━━━━━━━━━━━"]
    if not digest:
        lines.append(L["none"])
    elif lang == "ar" and not digest[0]["ar"]:
        lines.append(L["noai"])
    for n in digest:
        sign = 1 if n["score"] > 0.1 else -1 if n["score"] < -0.1 else 0
        lines += ["", f"📊 {n.get(lang) or n['en']}", f"⬤ {L['source']}: {n['source']}",
                  f"🔎 {L['impact']}: {L[sign]}"]
    lines += ["━━━━━━━━━━━━━━━━", L["foot"]]
    return "\n".join(lines)
