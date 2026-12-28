# notifier.py
import json
import os
import requests
from datetime import datetime, timedelta
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ALERT_COOLDOWN_HOURS

STATE_FILE = "state.json"

def _load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def _save_state(state):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(state, f)
    except Exception:
        pass

def can_send_signal(direction):
    state = _load_state()
    last = state.get(f"last_{direction}")
    if not last:
        return True
    last_time = datetime.fromisoformat(last)
    return datetime.now() - last_time > timedelta(hours=ALERT_COOLDOWN_HOURS)

def mark_sent(direction):
    state = _load_state()
    state[f"last_{direction}"] = datetime.now().isoformat()
    _save_state(state)

def send_telegram_message(text):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False, "لم يتم ضبط إعدادات البوت"
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(
            url,
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "Markdown"},
            timeout=10,
        )
        if r.status_code == 200:
            return True, "تم الإرسال"
        return False, f"فشل: {r.status_code}"
    except Exception as e:
        return False, f"خطأ: {e}"

def build_signal_message(direction, entry, stop_loss, tp1, tp2, confidence, leverage, final_score, reasons):
    emoji = "🟢" if direction == "buy" else "🔴"
    action = "شراء" if direction == "buy" else "بيع"
    reasons_text = "\n".join(f"• {r}" for r in reasons[:5]) if reasons else "—"
    return f"""
{emoji} *TD-K إشارة {action}*
━━━━━━━━━━━━━━━━
💵 *الدخول:* `{entry:.2f}`
🛑 *وقف الخسارة:* `{stop_loss:.2f}`
🎯 *الهدف 1:* `{tp1:.2f}`
🎯 *الهدف 2:* `{tp2:.2f}`
⚡ *الرافعة:* {leverage}
📊 *الثقة:* {confidence:.0f}%
📈 *النتيجة:* {final_score:+.0f}/100

*الأسباب:*
{reasons_text}
━━━━━━━━━━━━━━━━
⚠️ أداة آلية — ليست نصيحة مالية
🕐 {datetime.now().strftime('%Y-%m-%d %H:%M')}
"""
def send_news_summary():
    """يرسل ملخص الأخبار إلى Telegram."""
    from news_engine import build_news_message
    msg = build_news_message()
    return send_telegram_message(msg)
