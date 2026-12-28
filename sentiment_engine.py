
import feedparser
import requests
import numpy as np
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

FEEDS = [
    "https://www.kitco.com/rss/gold.xml",
    "https://www.mining.com/feed/",
    "https://feeds.reuters.com/reuters/businessNews",
]

def fetch_headlines(limit_per_feed=6):
    headlines = []
    for url in FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:limit_per_feed]:
                title = entry.get("title", "").strip()
                if title: headlines.append(title)
        except: continue
    return headlines

def analyze_with_vader(headlines):
    analyzer = SentimentIntensityAnalyzer()
    scores = [analyzer.polarity_scores(h)["compound"] for h in headlines]
    avg = float(np.mean(scores)) if scores else 0.0
    return {"score": avg, "reason": f"متوسط VADER لعشرات العناوين: {avg:.2f}"}

def get_sentiment():
    headlines = fetch_headlines()
    if not headlines: return {"score": 0.0, "reason": "لا توجد عناوين متاحة", "headlines": []}
    result = analyze_with_vader(headlines)
    return {"score": float(result.get("score", 0.0)), "reason": result.get("reason", ""), "headlines": headlines}
