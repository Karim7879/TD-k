
# sentiment_engine.py
import feedparser
import requests
import numpy as np
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

# ضع مفتاح Groq المجاني هنا (من console.groq.com)
GROQ_API_KEY = "YOUR_GROQ_API_KEY"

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
                if title:
                    headlines.append(title)
        except Exception:
            continue
    return headlines

def analyze_with_groq(headlines):
    """تحليل المشاعر باستخدام LLM عبر Groq."""
    if not GROQ_API_KEY or GROQ_API_KEY == "YOUR_GROQ_API_KEY":
        return None
    prompt = (
        "أنت محلل مالي متخصص في الذهب. قيّم تأثير هذه العناوين على سعر الذهب "
        "على مقياس من -1 (سلبي جدًا) إلى +1 (إيجابي جدًا). "
        "أعد النتيجة بصيغة JSON: {\"score\": رقم, \"reason\": \"سبب مختصر\"}.\n\n"
        + "\n".join(f"- {h}" for h in headlines)
    )
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
            },
            timeout=30,
        )
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        # استخراج JSON من الرد
        import re, json
        m = re.search(r"\{.*\}", content, re.DOTALL)
        if m:
            return json.loads(m.group())
    except Exception as e:
        print(f"Groq error: {e}")
    return None

def analyze_with_vader(headlines):
    """تحليل بسيط باستخدام VADER (بديل خفيف)."""
    analyzer = SentimentIntensityAnalyzer()
    scores = [analyzer.polarity_scores(h)["compound"] for h in headlines]
    avg = float(np.mean(scores)) if scores else 0.0
    return {"score": avg, "reason": f"متوسط VADER لعشرات العناوين: {avg:.2f}"}

def get_sentiment():
    headlines = fetch_headlines()
    if not headlines:
        return {"score": 0.0, "reason": "لا توجد عناوين متاحة", "headlines": []}
    
    result = analyze_with_groq(headlines)
    if result is None:
        result = analyze_with_vader(headlines)
    
    return {
        "score": float(result.get("score", 0.0)),
        "reason": result.get("reason", ""),
        "headlines": headlines,
    }
