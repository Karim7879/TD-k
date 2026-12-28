# news_engine.py
import feedparser
import numpy as np
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

FEEDS = [
    ("Kitco Gold", "https://www.kitco.com/rss/gold.xml"),
    ("Mining.com", "https://www.mining.com/feed/"),
    ("Reuters Business", "https://feeds.reuters.com/reuters/businessNews"),
    ("ForexLive", "https://www.forexlive.com/feed/news"),
    ("FXStreet", "https://www.fxstreet.com/rss/news"),
    ("Investing.com Forex", "https://www.investing.com/rss/news_1.rss"),
]

BULLISH_KEYWORDS = [
    "gold rally", "gold rises", "safe haven", "inflation", "dollar weakens",
    "fed cuts", "rate cut", "geopolitical", "war", "crisis", "recession",
    "yields fall", "dxy drops", "bullion"
]
BEARISH_KEYWORDS = [
    "gold falls", "gold drops", "dollar strengthens", "fed hikes", "rate hike",
    "yields rise", "risk on", "strong dollar", "dxy rises", "gold selloff"
]

def fetch_all_news(limit_per_feed=6):
    all_news = []
    for source, url in FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:limit_per_feed]:
                title = entry.get("title", "").strip()
                if title:
                    all_news.append({"source": source, "title": title})
        except Exception:
            continue
    return all_news

def score_news(news_list):
    analyzer = SentimentIntensityAnalyzer()
    results = []
    total = 0
    for item in news_list:
        t = item["title"].lower()
        v = analyzer.polarity_scores(item["title"])["compound"]
        boost = 0
        for kw in BULLISH_KEYWORDS:
            if kw in t: boost += 0.3
        for kw in BEARISH_KEYWORDS:
            if kw in t: boost -= 0.3
        final = max(-1.0, min(1.0, v + boost))
        results.append({**item, "score": final})
        total += final
    avg = total / len(results) if results else 0.0
    return results, avg

def get_news_summary():
    news = fetch_all_news()
    if not news:
        return {"avg": 0.0, "bullish": [], "bearish": [], "neutral": [], "count": 0}
    scored, avg = score_news(news)
    return {
        "avg": avg,
        "bullish": sorted([n for n in scored if n["score"] > 0.15], key=lambda x: -x["score"])[:5],
        "bearish": sorted([n for n in scored if n["score"] < -0.15], key=lambda x: x["score"])[:5],
        "neutral": [n for n in scored if -0.15 <= n["score"] <= 0.15][:5],
        "count": len(scored),
    }

def build_news_message():
    s = get_news_summary()
    avg = s["avg"]
    emoji = "🟢" if avg > 0.1 else "🔴" if avg < -0.1 else "⚪"
    mood = "إيجابية للذهب" if avg > 0.1 else "سلبية للذهب" if avg < -0.1 else "محايدة"
    lines = [f"{emoji} *ملخص أخبار الفوركس والذهب*", "━━━━━━━━━━━━━━━━",
             f"📊 المشاعر: {mood} ({avg:+.2f})", f"📰 عدد الأخبار: {s['count']}", ""]
    if s["bullish"]:
        lines.append("*🟢 إيجابية:*")
        for n in s["bullish"]: lines.append(f"• {n['title']} [{n['source']}]")
        lines.append("")
    if s["bearish"]:
        lines.append("*🔴 سلبية:*")
        for n in s["bearish"]: lines.append(f"• {n['title']} [{n['source']}]")
        lines.append("")
    lines.append("━━━━━━━━━━━━━━━━\n⚠️ تحليل آلي — ليست نصيحة مالية")
    return "\n".join(lines)
