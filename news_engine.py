# news_engine.py — أخبار + AI (Groq) + VADER
import json
import os
import time
import requests
import feedparser
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

FEEDS = [
    ("Kitco Gold", "https://www.kitco.com/rss/gold.xml"),
    ("Mining.com", "https://www.mining.com/feed/"),
    ("Reuters", "https://feeds.reuters.com/reuters/businessNews"),
    ("ForexLive", "https://www.forexlive.com/feed/news"),
    ("FXStreet", "https://www.fxstreet.com/rss/news"),
    ("Investing Forex", "https://www.investing.com/rss/news_1.rss"),
]

BULLISH_KW = [
    "gold rally", "gold rises", "safe haven", "inflation", "dollar weakens",
    "fed cuts", "rate cut", "geopolitical", "war", "crisis", "recession",
    "yields fall", "dxy drops", "bullion", "record high"
]
BEARISH_KW = [
    "gold falls", "gold drops", "dollar strengthens", "fed hikes", "rate hike",
    "yields rise", "risk on", "strong dollar", "dxy rises", "gold selloff",
    "profit taking", "hawkish"
]

_NEWS_CACHE = {"t": 0, "res": None}

def _groq_key():
    try:
        import streamlit as st
        if hasattr(st, "secrets") and "GROQ_API_KEY" in st.secrets:
            return str(st.secrets["GROQ_API_KEY"]).strip()
    except Exception:
        pass
    return os.getenv("GROQ_API_KEY", "").strip()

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

def _ai_analyze(news_list):
    key = _groq_key()
    if not key:
        return None
    titles = "\n".join(f"- {n['title']}" for n in news_list[:15])
    prompt = (
        "أنت كبير محللي الذهب والفوركس. حلل هذه العناوين وقيّم تأثيرها على الذهب XAUUSD "
        "من -1 (سلبي جداً) إلى +1 (إيجابي جداً). أعد JSON فقط:\n"
        '{"score": 0.0, "summary_ar": "ملخص عربي سطرين", "drivers": ["عامل1","عامل2"]}\n\n'
        f"العناوين:\n{titles}"
    )
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
            },
            timeout=25,
        )
        r.raise_for_status()
        data = json.loads(r.json()["choices"][0]["message"]["content"])
        score = max(-1.0, min(1.0, float(data.get("score", 0))))
        summary = data.get("summary_ar", "تحليل AI")
        drivers = data.get("drivers", [])
        analyzed = [{**n, "score": score} for n in news_list]
        return analyzed, score, f"{summary} | {', '.join(drivers[:3])}"
    except Exception as e:
        print("Groq error:", e)
        return None

def get_news_summary():
    now = time.time()
    if _NEWS_CACHE["res"] and now - _NEWS_CACHE["t"] < 600:
        return _NEWS_CACHE["res"]
    news = fetch_all_news()
    if not news:
        res = {"avg": 0.0, "bullish": [], "bearish": [], "neutral": [], "count": 0, "reason": "لا توجد أخبار"}
    else:
        ai = _ai_analyze(news)
        if ai:
            scored, avg, reason = ai
        else:
            scored, avg, reason = _fallback_vader(news)
        res = {
            "avg": avg,
            "bullish": sorted([n for n in scored if n["score"] > 0.1], key=lambda x: -x["score"])[:5],
            "bearish": sorted([n for n in scored if n["score"] < -0.1], key=lambda x: x["score"])[:5],
            "neutral": [n for n in scored if -0.1 <= n["score"] <= 0.1][:5],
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
        f"{emoji} *أخبار الفوركس والذهب (TD-K AI)*",
        "━━━━━━━━━━━━━━━━",
        f"📊 المشاعر: {mood} ({avg:+.2f})",
        f"🧠 AI: {s.get('reason', '-')}",
        f"📰 عدد الأخبار: {s['count']}",
        "",
    ]
    if s["bullish"]:
        lines.append("*🟢 إيجابية:*")
        for n in s["bullish"]:
            lines.append(f"• {n['title']} [{n['source']}]")
        lines.append("")
    if s["bearish"]:
        lines.append("*🔴 سلبية:*")
        for n in s["bearish"]:
            lines.append(f"• {n['title']} [{n['source']}]")
        lines.append("")
    lines.append("━━━━━━━━━━━━━━━━\n⚠️ تحليل آلي — ليست نصيحة مالية")
    return "\n".join(lines)
