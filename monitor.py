# monitor.py — المراقبة التلقائية 24/7
from datetime import datetime, timedelta
import json
import os

from data_engine import get_all_timeframes
from technical_engine import analyze_timeframe
from sentiment_engine import get_sentiment
from ml_engine import train_and_predict
from risk_engine import build_trade_plan
from notifier import send_telegram_message, build_signal_message, can_send_signal, mark_sent

SIGNAL_THRESHOLD = 25
NEWS_STATE = "news_state.json"

def should_send_news():
    if os.path.exists(NEWS_STATE):
        try:
            with open(NEWS_STATE) as f:
                last = json.load(f).get("last_news")
            if last and datetime.now() - datetime.fromisoformat(last) < timedelta(hours=3):
                return False
        except Exception:
            pass
    return True

def mark_news_sent():
    with open(NEWS_STATE, "w") as f:
        json.dump({"last_news": datetime.now().isoformat()}, f)

def run_once():
    data, fear_greed = get_all_timeframes()
    tf_results = {tf: analyze_timeframe(df) for tf, df in data.items() if not df.empty and len(df) >= 50}
    if not tf_results:
        print("لا توجد بيانات كافية")
        return

    weights = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}
    mtf_score = max(-100, min(100, sum(tf_results[tf]["score"] * w for tf, w in weights.items() if tf in tf_results)))

    sent = get_sentiment()
    combined_sentiment = 0.6 * (sent["score"] * 100) + 0.4 * ((fear_greed - 50) * 2)

    ml_score = 0
    if "1d" in data and not data["1d"].empty:
        ml = train_and_predict(data["1d"])
        if ml:
            ml_score = (ml["prob_up"] - 0.5) * 200

    final_score = 0.4 * mtf_score + 0.3 * combined_sentiment + 0.3 * ml_score
    print(f"[{datetime.now()}] Final score: {final_score:+.1f}")

    direction = None
    confidence = 0
    if final_score >= SIGNAL_THRESHOLD:
        direction, confidence = "buy", min(100, 50 + final_score * 0.5)
    elif final_score <= -SIGNAL_THRESHOLD:
        direction, confidence = "sell", min(100, 50 + abs(final_score) * 0.5)

    if direction and can_send_signal(direction):
        latest = tf_results.get("1h", tf_results.get("1d"))["latest"]
        plan = build_trade_plan(float(latest["Close"]), float(latest["ATR"]), direction, confidence)
        reasons = tf_results.get("1h", tf_results.get("1d"))["reasons"]
        msg = build_signal_message(
            direction, plan["entry"], plan["stop_loss"],
            plan["take_profit_1"], plan["take_profit_2"],
            confidence, plan["leverage"], final_score, reasons
        )
        ok, status = send_telegram_message(msg)
        if ok:
            mark_sent(direction)
            print(f"✅ تم إرسال إشارة {direction}")
        else:
            print(f"❌ فشل: {status}")
    else:
        print("لا توجد إشارة جديدة")

    # ============ إرسال ملخص الأخبار كل 3 ساعات ============
    if should_send_news():
        from news_engine import build_news_message
        msg = build_news_message()
        ok, status = send_telegram_message(msg)
        if ok:
            mark_news_sent()
            print("✅ تم إرسال ملخص الأخبار")
        else:
            print(f"❌ فشل إرسال الأخبار: {status}")

if __name__ == "__main__":
    run_once()
