# news_engine.py — أخبار من مصادر رسمية + AI + تقويم اقتصادي
import json
import os
import re
import time
import requests
import feedparser
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from config import AI_PROVIDER, OPENROUTER_API_KEY, OPENROUTER_MODEL, GROQ_API_KEY

FEEDS = [
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("ECB", "https://www.ecb.europa.eu/rss/press.html"),
    ("Reuters", "https://feeds.reuters.com/reuters/businessNews"),
    ("Kitco Gold", "https://www.kitco.com/rss/gold.xml"),
    ("World Gold Council", "https://www.gold.org/rss/news"),
    ("ForexLive", "https://www.forexlive.com/feed/news"),
    ("FXStreet", "https://www.fxstreet.com/rss/news"),
    ("Investing Forex", "https://www.investing.com/rss/news_1.rss"),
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
CRITICAL_KW = ["fomc", "rate decision", "federal reserve", "ecb decision", "emergency", "crisis", "war"]
HIGH_KW = ["cpi", "inflation data", "nfp", "non-farm", "gdp", "unemployment", "powell", "lagarde"]

_NEWS_CACHE = {"t": 0, "res": None}

def _importance(title):
    t = title.lower()
    if any(k in t for k in CRITICAL_KW):
        return "🔥 حرج"
    if any(k in t for k in HIGH_KW):
        return "⚠️ مهم"
    return ""

def fetch_all_news(limit_per_feed=6):
    all_news = []
    seen = set()
    for source, url in FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:limit_per_feed]:
                title = entry.get("title", "").strip()
                if title and title not in seen:
                    seen.add(title)
                    all_news.append({"source": source, "title": title})
        except Exception:
            continue
    return all_news

def _fallback_vader(news_list):
    analyzer = SentimentIntensityAnalyzer()
    results = []
    total = 0.0
    for item in news_list:
        t = item["title"].lower()
        v = analyzer.polarity_scores(item["title"])["compound"]
        boost = sum(0.25 for kw in BULLISH_KW if kw in t) - sum(0.25 for kw in BEARISH_KW if kw in t)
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

def _ai_analyze(news_list):
    if not OPENROUTER_API_KEY:
        return None
    titles = "\n".join(f"- {n['title']}" for n in news_list[:15])
    prompt = (
        "أنت محلل ذهب وفوركس. حلل هذه العناوين وقيّم تأثيرها على XAUUSD "
        "من -1 (سلبي جداً) إلى +1 (إيجابي جداً). أعد JSON فقط:\n"
        '{"score": 0.0, "summary_ar": "ملخص عربي سطرين", "drivers": ["عامل1","عامل2"]}\n\n'
        f"العناوين:\n{titles}"
    )
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://tdk-gold.streamlit.app",
        "X-Title": "TD-K Gold",
    }
    models = [OPENROUTER_MODEL, "meta-llama/llama-3.3-70b-instruct:free"]
    seen = []
    for m in models:
        if m and m not in seen:
            seen.append(m)
    for model in seen:
        try:
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
            }
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers, json=payload, timeout=30,
            )
            if r.status_code != 200:
                continue
            content = r.json()["choices"][0]["message"]["content"]
            data = _extract_json(content)
            if not data:
                continue
            score = max(-1.0, min(1.0, float(data.get("score", 0))))
            summary = data.get("summary_ar", "تحليل AI")
            drivers = data.get("drivers", [])
            analyzed = [{**n, "score": score} for n in news_list]
            return analyzed, score, f"{summary} | {', '.join(drivers[:3])}"
        except Exception as e:
            print(f"AI error [{model}]:", e)
            continue
    return None

def get_news_summary():
    now = time.time()
    if _NEWS_CACHE["res"] and now - _NEWS_CACHE["t"] < 600:
        return _NEWS_CACHE["res"]
    news = fetch_all_news()
    if not news:
        res = {"avg": 0.0, "bullish": [], "bearish": [], "count": 0, "reason": "لا توجد أخبار"}
    else:
        ai = _ai_analyze(news)
        if ai:
            scored, avg, reason = ai
        else:
            scored, avg, reason = _fallback_vader(news)
        for n in scored:
            n["importance"] = _importance(n["title"])
        res = {
            "avg": avg,
            "bullish": sorted([n for n in scored if n["score"] > 0.1], key=lambda x: -x["score"])[:5],
            "bearish": sorted([n for n in scored if n["score"] < -0.1], key=lambda x: x["score"])[:5],
            "count": len(scored),
            "reason": reason,
        }
    _NEWS_CACHE["t"] = now
    _NEWS_CACHE["res"] = res
    return res

def build_news_message():
    s = get_news_summary()
    avg = s["avg"]
    emoji = "🟢" if avg > 0.1 else "🔴" if avg < -0.1 else "⚪"
    mood = "إيجابية للذهب" if avg > 0.1 else "سلبية للذهب" if avg < -0.1 else "محايدة"
    lines = [
        f"{emoji} *أخبار الفوركس والذهب — TD-K*",
        "━━━━━━━━━━━━━━━━",
        f"📊 المشاعر: {mood} ({avg:+.2f})",
        f"🧠 AI: {s.get('reason', '-')}",
        f"📰 عدد الأخبار: {s['count']}", "",
    ]
    if s["bullish"]:
        lines.append("*🟢 إيجابية للذهب:*")
        for n in s["bullish"]:
            imp = f" {n.get('importance', '')}" if n.get('importance') else ""
            lines.append(f"• [{n['source']}]{imp} {n['title']}")
        lines.append("")
    if s["bearish"]:
        lines.append("*🔴 سلبية للذهب:*")
        for n in s["bearish"]:
            imp = f" {n.get('importance', '')}" if n.get('importance') else ""
            lines.append(f"• [{n['source']}]{imp} {n['title']}")
        lines.append("")
    lines.append("━━━━━━━━━━━━━━━━\n⚠️ تحليل آلي — ليست نصيحة مالية")
    return "\n".join(lines)
