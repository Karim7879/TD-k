# bot_listener.py
import json
import os
import requests
import time
from datetime import datetime
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

STATE_FILE = "bot_state.json"
LAST_UPDATE_FILE = "bot_last_update.json"

def load_last_update():
    if os.path.exists(LAST_UPDATE_FILE):
        try:
            with open(LAST_UPDATE_FILE) as f:
                return json.load(f).get("last_update_id", 0)
        except Exception:
            return 0
    return 0

def save_last_update(update_id):
    with open(LAST_UPDATE_FILE, "w") as f:
        json.dump({"last_update_id": update_id}, f)

def get_updates(offset=None):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    params = {"timeout": 10}
    if offset:
        params["offset"] = offset
    try:
        r = requests.get(url, params=params, timeout=15)
        return r.json().get("result", [])
    except Exception:
        return []

def send_message(chat_id, text):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}, timeout=10)
    except Exception:
        pass

def handle_command(text, chat_id):
    from data_engine import get_all_timeframes
    from technical_engine import analyze_timeframe
    from sentiment_engine import get_sentiment
    from ml_engine import train_and_predict
    from risk_engine import build_trade_plan
    from news_engine import build_news_message

    cmd = text.strip().lower()

    if cmd.startswith("/help") or cmd.startswith("/start"):
        send_message(chat_id, """🥇 *TD-K أوامر البوت المتاحة:*

/scan — تحليل السوق الكامل الآن
/news — ملخص أخبار الفوركس والذهب
/price — السعر الحالي للذهب
/signal — حالة الإشارة الحالية
/status — حالة المنظومة
/help — قائمة الأوامر

⚠️ تحليل آلي، ليست نصيحة مالية""")
        return

    if cmd.startswith("/status"):
        send_message(chat_id, f"✅ *TD-K تعمل*\n🕐 {datetime.now().strftime('%Y-%m-%d %H:%M')}\n📊 المراقبة: كل 15 دقيقة\n🔄 آخر تحديث للبوت: الآن")
        return

    if cmd.startswith("/news"):
        send_message(chat_id, "⏳ جلب الأخبار...")
        msg = build_news_message()
        send_message(chat_id, msg)
        return

    if cmd.startswith("/price"):
        try:
            data, _ = get_all_timeframes()
            if "1h" in data and not data["1h"].empty:
                price = float(data["1h"]["Close"].iloc[-1])
                send_message(chat_id, f"💵 *سعر الذهب الحالي*\n`{price:.2f}` USD/oz\n🕐 {datetime.now().strftime('%H:%M:%S')}")
            else:
                send_message(chat_id, "⚠️ لم يتم جلب السعر")
        except Exception as e:
            send_message(chat_id, f"❌ خطأ: {e}")
        return

    if cmd.startswith("/signal") or cmd.startswith("/scan"):
        send_message(chat_id, "⏳ جاري تحليل السوق... يرجى الانتظار 20–60 ثانية")

        try:
            data, fear_greed = get_all_timeframes()
            tf_results = {tf: analyze_timeframe(df) for tf, df in data.items() if not df.empty and len(df) >= 50}
            if not tf_results:
                send_message(chat_id, "❌ بيانات غير كافية")
                return

            weights = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}
            mtf = max(-100, min(100, sum(tf_results[tf]["score"] * w for tf, w in weights.items() if tf in tf_results)))
            sent = get_sentiment()
            sent_score = sent["score"] * 100
            fg = (fear_greed - 50) * 2
            combined = 0.6 * sent_score + 0.4 * fg

            ml_score = 0
            if "1d" in data and not data["1d"].empty:
                ml = train_and_predict(data["1d"])
                if ml:
                    ml_score = (ml["prob_up"] - 0.5) * 200

            final = 0.4 * mtf + 0.3 * combined + 0.3 * ml_score

            # بناء الرسالة
            tf_summary = ""
            for tf, w in weights.items():
                if tf in tf_results:
                    r = tf_results[tf]["regime"]
                    tf_summary += f"• {tf}: {tf_results[tf]['score']:+.0f} ({r['trend']}) | ADX {r['adx']:.1f}\n"

            if final >= 25:
                direction, confidence = "buy", min(100, 50 + final * 0.5)
                header = "🟢 *إشارة شراء*"
            elif final <= -25:
                direction, confidence = "sell", min(100, 50 + abs(final) * 0.5)
                header = "🔴 *إشارة بيع*"
            else:
                direction, confidence = None, 0
                header = "⚪ *لا توجد إشارة واضحة*"

            msg = f"""{header}
━━━━━━━━━━━━━━━━
📊 *النتيجة المركبة:* {final:+.0f}/100
📈 *الاتجاه متعدد الأطر:*
{tf_summary}
💭 *المشاعر:* أخبار {sent_score:+.0f} | خوف/طمع {fear_greed} | مركب {combined:+.0f}
🤖 *ML:* احتمالية الصعود {(ml_score/2+50):.1f}%
"""

            if direction:
                latest = tf_results.get("1h", tf_results.get("1d"))["latest"]
                plan = build_trade_plan(float(latest["Close"]), float(latest["ATR"]), direction, confidence)
                msg += f"""
━━━━━━━━━━━━━━━━
💵 الدخول: `{plan['entry']:.2f}`
🛑 وقف الخسارة: `{plan['stop_loss']:.2f}`
🎯 الهدف 1: `{plan['take_profit_1']:.2f}`
🎯 الهدف 2: `{plan['take_profit_2']:.2f}`
⚡ الرافعة: {plan['leverage']}
📊 الثقة: {confidence:.0f}%
"""
            msg += "\n⚠️ تحليل آلي — ليست نصيحة مالية"
            send_message(chat_id, msg)

        except Exception as e:
            send_message(chat_id, f"❌ خطأ في التحليل: {e}")
        return

    send_message(chat_id, "❓ أمر غير معروف. اكتب /help لعرض الأوامر.")

def listen():
    """يستمع للأوامر الجديدة فقط."""
    last_id = load_last_update()
    updates = get_updates(offset=last_id + 1)
    for upd in updates:
        update_id = upd.get("update_id", 0)
        message = upd.get("message", {})
        text = message.get("text", "")
        chat_id = message.get("chat", {}).get("id")
        if text and chat_id:
            handle_command(text, chat_id)
        save_last_update(update_id)
    if not updates:
        print(f"[{datetime.now()}] لا توجد أوامر جديدة")

if __name__ == "__main__":
    listen()
