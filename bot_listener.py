
# bot_listener.py
import json
import os
import time
import requests
from datetime import datetime, timedelta, timezone
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ADMIN_ID

TZ_ALG = timezone(timedelta(hours=1))
LAST_UPDATE_FILE = "bot_last_update.json"
USERS_FILE = "bot_users.json"
MAX_RUN_SECONDS = 5 * 3600 + 1500  # 5 ساعات و25 دقيقة

def now_alg():
    return datetime.now(TZ_ALG)

def _api(method, payload):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    try:
        return requests.post(url, json=payload, timeout=20).json()
    except Exception as e:
        print(f"API Error ({method}): {e}")
        return {}

def delete_webhook():
    """حذف أي Webhook نشط لضمان عمل getUpdates"""
    res = _api("deleteWebhook", {"drop_pending_updates": True})
    if res.get("ok"):
        print("✅ تم حذف الـ Webhook (إن وجد) بنجاح")
    else:
        print(f"⚠️ تعذر حذف الـ Webhook: {res}")

def setup_commands():
    commands = [
        {"command": "scan",    "description": "🔍 تحليل السوق الكامل"},
        {"command": "news",    "description": "📰 أخبار الفوركس والذهب"},
        {"command": "price",   "description": "💵 سعر الذهب الحالي"},
        {"command": "signal",  "description": "🎯 حالة الإشارة"},
        {"command": "status",  "description": "⚙️ حالة المنظومة"},
        {"command": "support", "description": "📞 اتصل بالدعم"},
        {"command": "help",    "description": "❓ المساعدة"},
    ]
    _api("setMyCommands", {"commands": commands})
    _api("setChatMenuButton", {"menu_button": {"type": "commands"}})

# ... (باقي الدوال المساعدة مثل _load_users و _send_keyboard تبقى كما هي) ...

def run_market_scan(chat_id):
    # ... (نفس منطق التحليل السابق) ...
    pass

def handle_command(text, chat_id, username=""):
    # ... (نفس منطق معالجة الأوامر السابق) ...
    pass

def listen():
    # 1. إعدادات أساسية
    delete_webhook()          # إزالة أي تعارض
    setup_commands()          # تثبيت القائمة والأزرار
    
    last_id = _get_last_update()
    start_time = time.time()
    print(f"[{now_alg()}] Bot listener started. Last update: {last_id}")

    while time.time() - start_time < MAX_RUN_SECONDS:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
        try:
            # 2. مهلة قصيرة (10 ثوانٍ) لتجنب التعليق
            r = requests.get(
                url,
                params={
                    "offset": last_id + 1,
                    "timeout": 10,  # تم تقليلها من 30 إلى 10
                    "allowed_updates": ["message", "callback_query"],
                },
                timeout=15,
            )
            updates = r.json().get("result", [])
        except Exception as e:
            print(f"Poll error: {e}")
            time.sleep(3)
            continue

        for upd in updates:
            uid = upd.get("update_id", 0)
            last_id = max(last_id, uid)

            msg = upd.get("message", {})
            text = msg.get("text", "")
            chat_id = msg.get("chat", {}).get("id")
            username = msg.get("from", {}).get("username", "")
            if text and chat_id:
                handle_command(text, chat_id, username)

            cb = upd.get("callback_query", {})
            if cb:
                _api("answerCallbackQuery", {"callback_query_id": cb.get("id")})
                data_cb = cb.get("data", "")
                cb_chat = cb.get("message", {}).get("chat", {}).get("id")
                if data_cb and cb_chat:
                    if data_cb == "support":
                        handle_command("📞 اتصل بالدعم", cb_chat)
                    else:
                        handle_command("/" + data_cb, cb_chat)

            _save_last_update(last_id)

    print(f"[{now_alg()}] Bot listener finished.")

if __name__ == "__main__":
    listen()
