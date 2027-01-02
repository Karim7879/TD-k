# pair_news.py — تحليل الأخبار لكل زوج حسب عملتيه
import time
from ai import http as requests
import news_engine as ne
from config import OPENROUTER_API_KEY, OPENROUTER_MODEL
from db import load_json, save_json

ne.FEEDS += [("BoE", "https://www.bankofengland.co.uk/rss/news"),
             ("BoJ", "https://www.boj.or.jp/en/rss/whatsnew.xml")]
ne.OFFICIAL = ("Federal Reserve", "ECB", "BoE", "BoJ")

PAIRS = {"EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD"), "USDJPY": ("USD", "JPY")}
CACHE_SECONDS = 3600  # ساعة واحدة

def pair_score(items, symbol):
    """قوة العملة الأولى ناقص قوة الثانية، بين -1 و 1."""
    base, quote = PAIRS[symbol]
    scored = []
    for n in items:
        imp = n["impacts"]
        if imp.get(base) or imp.get(quote):
            s = (imp.get(base, 0) - imp.get(quote, 0)) / 2
            scored.append({**n, "score": max(-1.0, min(1.0, s))})
    avg = sum(n["score"] for n in scored) / len(scored) if scored else 0.0
    return avg, scored

def _rate(news):
    if not OPENROUTER_API_KEY or not news:
        return None
    titles = "\n".join(f"{i}. {n['title']}" for i, n in enumerate(news))
    prompt = ("Rate how each market headline affects the currencies USD, EUR, GBP, JPY: "
              "1 strengthens, -1 weakens, 0 none. Skip irrelevant and duplicate headlines. "
              'Return JSON only: {"items":[{"n":0,"ar":"Arabic summary","en":"English summary",'
              '"impacts":{"USD":0,"EUR":0,"GBP":0,"JPY":0}}]}\n\n' + titles)
    for model in dict.fromkeys([OPENROUTER_MODEL, "openrouter/free"]):
        try:
            r = requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=60,
                              headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"},
                              json={"model": model, "temperature": 0.1,
                                    "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            data = ne._extract_json(r.json()["choices"][0]["message"]["content"])
            out = []
            for x in data["items"]:
                n = news[int(x["n"])]
                out.append({
                    "title": n["title"], "ar": ne._clean(x.get("ar")), "en": ne._clean(x.get("en") or n["title"]),
                    "source": ne._linked(n["source"], n.get("link", "")),
                    "importance": ne._importance(n["title"], n["age_h"], n["source"]),
                    "impacts": {k: max(-1, min(1, float(v))) for k, v in x["impacts"].items()},
                })
            return out
        except Exception as e:
            print(f"AI pairs [{model}]:", type(e).__name__)
    return None

def _fresh(items):
    now = time.time()
    return [n for n in (items or [])
            if n.get("age_h", 0) <= ne.MAX_AGE_H
            and (n.get("ts") is None or n["ts"] <= now + ne.FUTURE_SKEW_S)]

def _rated_news():
    now = time.time()
    saved = load_json("pair_news_cache")
    # النجاح والفشل يبقيان المدة نفسها: المحاولات الفاشلة تُحسب من الحصة أيضاً
    if saved and now - saved["t"] < CACHE_SECONDS:
        items = saved["items"]
        return None if items is None else _fresh(items)
    rated = _rate(ne.fetch_all_news()[:40])
    if rated is None:
        try:
            save_json("pair_news_cache", {"t": now, "items": None})
        except Exception as e:
            print("pair news cache:", type(e).__name__)
        return None
    items = _fresh(rated)
    try:
        save_json("pair_news_cache", {"t": now, "items": items})
    except Exception as e:
        print("pair news cache:", type(e).__name__)
    return items

def get_pair_news(symbol):
    if symbol not in PAIRS:
        return ne.get_news_summary()  # الذهب: التحليل الأصلي
    items = _rated_news()
    avg, digest = pair_score(items or [], symbol)
    available = items is not None
    return {
        "avg": avg, "count": len(digest), "digest": digest[:6],
        "reason": f"أخبار {symbol}" if available else "الذكاء الاصطناعي غير متاح: محايد",
        "mode": "ai" if available else "fallback",
        "fallback_reason": None if available else "AI غير متاح: محايد للزوج",
        "bullish": [n for n in digest if n["score"] > 0.1][:6],
        "bearish": [n for n in digest if n["score"] < -0.1][:6],
    }
