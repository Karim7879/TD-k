
# news_engine.py
import feedparser
import requests
import numpy as np
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

FEEDS = [
    # أخبار الذهب
    ("Kitco Gold", "https://www.kitco.com/rss/gold.xml"),
    ("Mining.com", "https://www.mining.com/feed/"),
    # أخبار الفوركس والاقتصاد
    ("Reuters Business", "https://feeds.reuters.com/reuters/businessNews"),
    ("ForexLive", "https://www.forexlive.com/feed/news"),
    ("FXStreet", "https://www.fxstreet.com/rss/news"),
    ("Investing.com Forex", "https://www.investing.com/rss/news_1.rss"),
]

# كلمات مفتاحية تؤثر على الذهب والدولار
BULLISH_GOLD_KEYWORDS = [
    "gold rally", "gold rises", "safe haven", "inflation", "dollar weakens",
    "fed cuts", "rate cut", "geopolitical", "war", "crisis", "recession",
    "yields fall", "dxy drops", "bullion"
]
BEARISH_GOLD_KEYWORDS = [
    "gold falls", "gold drops", "dollar strengthens", "fed hikes", "rate hike",
    "yields rise", "risk on", "strong dollar", "dxy rises", "gold selloff"
]

def fetch_all_news(limit_per_feed=6):
    """جلب الأخبار من كل المصادر."""
    all_news = []
    for source, url in FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:limit_per_feed]:
                title = entry.get("title", "").strip()
                link = entry.get("link", "")
                published = entry.get("published", "")
                if title:
                    all_news.append({
                        "source": source,
                        "title": title,
                        "link": link,
                        "published": published,
                    })
        except Exception:
            continue
    return all_news

def score_news(news_list):
    """تحليل المشاعر + الكلمات المفتاحية."""
    analyzer = SentimentIntensityAnalyzer()
    results = []
    total_score = 0
    for item in news_list:
        title_lower = item["title"].lower()
        vader_score = analyzer.polarity_scores(item["title"])["compound"]

        # تعديل حسب الكلمات المفتاحية
        keyword_boost = 0
        for kw in BULLISH_GOLD_KEYWORDS:
            if kw in title_lower:
                keyword_boost += 0.3
        for kw in BEARISH_GOLD_KEYWORDS:
            if kw in title_lower:
                keyword_boost -= 0.3

        final = max(-1.0, min(1.0, vader_score + keyword_boost))
        results.append({**item, "score": final})
        total_score += final

    avg = total_score / len(results) if results else 0.0
    return results, avg

def get_news_summary():
    """ملخص شامل لأخبار الفوركس والذهب."""
    news = fetch_all_news()
    if not news:
        return {"score": 0.0, "avg": 0.0, "bullish": [], "bearish": [], "neutral": [], "count": 0}

    scored, avg = score_news(news)

    bullish = [n for n in scored if n["score"] > 0.15]
    bearish = [n for n in scored if n["score"] < -0.15]
    neutral = [n for n in scored if -0.15 <= n["score"] <= 0.15]

    return {
        "score": avg,
        "avg": avg,
        "bullish": sorted(bullish, key=lambda x: -x["score"])[:5],
        "bearish": sorted(bearish, key=lambda x: x["score"])[:5],
        "neutral": neutral[:5],
        "count": len(scored),
    }

def build_news_message():
    """بناء رسالة Telegram لملخص الأخبار."""
    summary = get_news_summary()
    avg = summary["avg"]
    emoji = "🟢" if avg > 0.1 else "🔴" if avg < -0.1 else "⚪"
    mood = "إيجابية للذهب" if avg > 0.1 else "سلبية للذهب" if avg < -0.1 else "محايدة"

    lines = [f"{emoji} *ملخص أخبار الفوركس والذهب*",
             f"━━━━━━━━━━━━━━━━",
             f"📊 *المشاعر العامة:* {mood} ({avg:+.2f})",
             f"📰 *عدد الأخبار المحللة:* {summary['count']}", ""]

    if summary["bullish"]:
        lines.append("*🟢 أخبار إيجابية (تدعم الذهب):*")
        for n in summary["bullish"]:
            lines.append(f"• {n['title']} [{n['source']}]")
        lines.append("")

    if summary["bearish"]:
        lines.append("*🔴 أخبار سلبية (تضغط على الذهب):*")
        for n in summary["bearish"]:
            lines.append(f"• {n['title']} [{n['source']}]")
        lines.append("")

    lines.append("━━━━━━━━━━━━━━━━")
    lines.append("⚠️ تحليل آلي — ليست نصيحة مالية")
    return "\n".join(lines)
