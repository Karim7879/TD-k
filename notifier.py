# notifier.py
import json
import os
import requests
from datetime import datetime, timedelta
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ALERT_COOLDOWN_HOURS, GIST_ID, GITHUB_TOKEN

STATE_FILE = "state.json"

def _gist_url():
    return f"https://api.github.com/gists/{GIST_ID}"

def _load_state():
    if GIST_ID and GITHUB_TOKEN:
        try:
            r = requests.get(_gist_url(), timeout=10)
            if r.status_code == 200:
                content = r.json()["files"]["tdk_state.json"]["content"]
                return json.loads(content)
        except Exception:
            pass
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def _save_state(state):
    if GIST_ID and GITHUB_TOKEN:
        try:
            requests.patch(
                _gist_url(),
                headers={"Authorization": f"token {GITHUB_TOKEN}"},
                json={"files": {"tdk_state.json": {"content": json.dumps(state)}}},
                timeout=10,
            )
            return
        except Exception:
            pass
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
    try:
        last_time = datetime.fromisoformat(last)
        return datetime.now() - last_time > timedelta(hours=ALERT_COOLDOWN_HOURS)
    except Exception:
        return True

def mark_sent(direction):
    state = _load_state()
    state[f"last_{direction}"] = datetime.now().isoformat()
    _save_state(state)

def send_telegram_message(text, chat_id=None):
    if not TELEGRAM_BOT_TOKEN:
        return False, "لا يوجد توكن"
    target = chat_id or TELEGRAM_CHAT_ID
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(url, json={"chat_id": target, "text": text, "parse_mode": "Markdown"}, timeout=10)
        return (r.status_code == 200, "تم" if r.status_code == 200 else f"فشل: {r.status_code}")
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
