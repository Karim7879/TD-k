
# bot_listener.py
import json
import os
import requests
from datetime import datetime
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ADMIN_ID, GIST_ID, GITHUB_TOKEN

LAST_UPDATE_FILE = "bot_last_update.json"
USERS_FILE = "bot_users.json"

def _api(method, payload):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    try:
        return requests.post(url, json=payload, timeout=15).json()
    except Exception:
        return {}

def _get_last_update():
    if os.path.exists(LAST_UPDATE_FILE):
        try:
            return json.load(open(LAST_UPDATE_FILE)).get("last_update_id", 0)
        except Exception:
            return 0
    return 0

def _save_last_update(uid):
    json.dump({"last_update_id": uid}, open(LAST_UPDATE_FILE, "w"))

def _load_users():
    if os.path.exists(USERS_FILE):
        try:
            return json.load(open(USERS_FILE))
        except Exception:
            return {}
    return {}

def _save_users(u):
    json.dump(u, open(USERS_FILE, "w"))

def _is_admin(chat_id):
    return str(chat_id) == str(ADMIN_ID)

def _is_banned(chat_id):
    users = _load_users()
    return users.get(str(chat_id), {}).get("banned", False)

def _register_user(chat_id, username=""):
    users = _load_users()
    uid = str(chat_id)
    if uid not in users:
        users[uid] = {"username": username, "banned": False, "joined": datetime.now().isoformat()}
        _save_users(users)

def _main_keyboard():
    return {
        "keyboard": [
            [{"text": "🔍 تحليل السوق"}, {"text": "📰 أخبار الفوركس"}],
            [{"text": "💵 السعر الحالي"}, {"text": "🎯 آخر إشارة"}],
            [{"text": "⚙️ حالة المنظومة"}, {"text": "📞 اتصل بالدعم"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }

def _admin_keyboard():
    return {
        "keyboard": [
            [{"text": "🔍 تحليل السوق"}, {"text": "📰 أخبار الفوركس"}],
            [{"text": "💵 السعر الحالي"}, {"text": "🎯 آخر إشارة"}],
            [{"text": "⚙️ حالة المنظومة"}, {"text": "📞 اتصل بالدعم"}],
            [{"text": "👥 المستخدمون"}, {"text": "🚫 حظر مستخدم"}],
            [{"text": "✅ فك حظر"}, {"text": "❓ مساعدة"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }

def _inline_menu():
    return {"inline_keyboard": [
        [{"text": "🔍 تحليل السوق", "callback_data": "scan"}],
        [{"text": "📰 أخبار الفوركس", "callback_data": "news"}],
        [{"text": "💵 السعر الحالي", "callback_data": "price"}],
        [{"text": "⚙️ حالة المنظومة", "callback_data": "status"}],
        [{"text": "📞 اتصل بالدعم", "callback_data": "support"}],
    ]}

def send(chat_id, text, keyboard=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}
    if keyboard:
        payload["reply_markup"] = keyboard
    _api("sendMessage", payload)

def handle_command(text, chat_id, username=""):
    _register_user(chat_id, username)
    if _is_banned(chat_id):
        send(chat_id, "🚫 *أنت محظور من استخدام هذا البوت.*")
        return

    cmd = text.strip().lower()
    admin = _is_admin(chat_id)
    kb = _admin_keyboard() if admin else _main_keyboard()

    if cmd in ["/start", "/help", "❓ مساعدة"]:
        welcome = (
            "🥇 *مرحبًا بك في TD-K*\n"
            "منظومة تحليل الذهب المتكاملة\n\n"
            "اختر من الأزرار أدناه، أو استخدم الأوامر:\n"
            "/scan /news /price /status"
        )
        if admin:
            welcome += "\n\n👑 *أنت الأدمن* — لديك صلاحيات إضافية."
        send(chat_id, welcome, kb)
        return

    if cmd in ["/status", "⚙️ حالة المنظومة"]:
        send(chat_id, f"✅ *TD-K تعمل*\n🕐 {datetime.now().strftime('%Y-%m-%d %H:%M')}\n📊 المراقبة: تلقائية كل 15 دقيقة")
        return

    if cmd in ["/news", "📰 أخبار الفوركس"]:
        send(chat_id, "⏳ جلب الأخبار...")
        from news_engine import build_news_message
        send(chat_id, build_news_message(), kb)
        return

    if cmd in ["/price", "💵 السعر الحالي"]:
        from data_engine import get_all_timeframes
        data, _ = get_all_timeframes()
        if "1h" in data and not data["1h"].empty:
            price = float(data["1h"]["Close"].iloc[-1])
            send(chat_id, f"💵 *سعر الذهب الحالي*\n`{price:.2f}` USD/oz\n🕐 {datetime.now().strftime('%H:%M:%S')}")
        else:
            send(chat_id, "⚠️ لم يتم جلب السعر")
        return

    if cmd in ["/scan", "🔍 تحليل السوق", "/signal", "🎯 آخر إشارة"]:
        send(chat_id, "⏳ جاري تحليل السوق... (20–60 ثانية)")
        from data_engine import get_all_timeframes
        from technical_engine import analyze_timeframe
        from sentiment_engine import get_sentiment
        from ml_engine import train_and_predict
        from risk_engine import build_trade_plan
        try:
            data, fear_greed = get_all_timeframes()
            tf_results = {tf: analyze_timeframe(df) for tf, df in data.items() if not df.empty and len(df) >= 50}
            if not tf_results:
                send(chat_id, "❌ بيانات غير كافية"); return
            weights = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}
            mtf = max(-100, min(100, sum(tf_results[tf]["score"] * w for tf, w in weights.items() if tf in tf_results)))
            sent = get_sentiment()
            combined = 0.6 * (sent["score"] * 100) + 0.4 * ((fear_greed - 50) * 2)
            ml_score = 0
            if "1d" in data and not data["1d"].empty:
                ml = train_and_predict(data["1d"])
                if ml: ml_score = (ml["prob_up"] - 0.5) * 200
            final = 0.4 * mtf + 0.3 * combined + 0.3 * ml_score
            if final >= 25:
                direction, confidence, header = "buy", min(100, 50 + final * 0.5), "🟢 *إشارة شراء*"
            elif final <= -25:
                direction, confidence, header = "sell", min(100, 50 + abs(final) * 0.5), "🔴 *إشارة بيع*"
            else:
                direction, confidence, header = None, 0, "⚪ *لا توجد إشارة واضحة*"
            msg = f"{header}\n━━━━━━━━━━━━━━━━\n📊 *النتيجة:* {final:+.0f}/100\n💭 مشاعر مركبة: {combined:+.0f}\n🤖 ML: {(ml_score/2+50):.1f}%"
            if direction:
                latest = tf_results.get("1h", tf_results.get("1d"))["latest"]
                plan = build_trade_plan(float(latest["Close"]), float(latest["ATR"]), direction, confidence)
                msg += f"\n━━━━━━━━━━━━━━━━\n💵 الدخول: `{plan['entry']:.2f}`\n🛑 وقف: `{plan['stop_loss']:.2f}`\n🎯 هدف1: `{plan['take_profit_1']:.2f}`\n🎯 هدف2: `{plan['take_profit_2']:.2f}`\n⚡ رافعة: {plan['leverage']}\n📊 ثقة: {confidence:.0f}%"
            msg += "\n\n⚠️ تحليل آلي — ليست نصيحة مالية"
            send(chat_id, msg, kb)
        except Exception as e:
            send(chat_id, f"❌ خطأ: {e}")
        return

    if cmd in ["📞 اتصل بالدعم", "/support"]:
        send(chat_id, "📞 *الدعم الفني*\n\nاكتب رسالتك الآن وسيتم إرسالها إلى فريق الدعم مباشرة.")
        _save_users({**_load_users(), "awaiting_support_" + str(chat_id): True})
        return

    if admin:
        if cmd in ["👥 المستخدمون", "/users"]:
            users = _load_users()
            lines = ["👥 *المستخدمون المسجلون:*"]
            for uid, info in users.items():
                if uid.startswith("awaiting"): continue
                status = "🚫 محظور" if info.get("banned") else "✅ نشط"
                lines.append(f"• `{uid}` | {info.get('username','-')} | {status}")
            if len(lines) == 1: lines.append("لا يوجد مستخدمون بعد.")
            send(chat_id, "\n".join(lines))
            return

        if cmd in ["🚫 حظر مستخدم", "/ban"]:
            send(chat_id, "أرسل الأمر بالصيغة:\n`/ban USER_ID`")
            return

        if cmd.startswith("/ban "):
            target = cmd.split(" ", 1)[1].strip()
            users = _load_users()
            if target in users:
                users[target]["banned"] = True
                _save_users(users)
                send(chat_id, f"✅ تم حظر المستخدم `{target}`")
            else:
                send(chat_id, f"⚠️ المستخدم `{target}` غير موجود.")
            return

        if cmd in ["✅ فك حظر", "/unban"]:
            send(chat_id, "أرسل الأمر بالصيغة:\n`/unban USER_ID`")
            return

        if cmd.startswith("/unban "):
            target = cmd.split(" ", 1)[1].strip()
            users = _load_users()
            if target in users:
                users[target]["banned"] = False
                _save_users(users)
                send(chat_id, f"✅ تم فك الحظر عن `{target}`")
            else:
                send(chat_id, f"⚠️ المستخدم `{target}` غير موجود.")
            return

    # رسالة دعم
    if _load_users().get("awaiting_support_" + str(chat_id)):
        send(chat_id, "✅ تم إرسال رسالتك إلى الدعم. سيتواصلون معك قريبًا.", kb)
        send(ADMIN_ID, f"📞 *رسالة دعم جديدة*\nمن: `{chat_id}` ({username})\n\n{text}")
        users = _load_users()
        users.pop("awaiting_support_" + str(chat_id), None)
        _save_users(users)
        return

    send(chat_id, "❓ أمر غير معروف. استخدم الأزرار أو /help", kb)

def listen():
    last_id = _get_last_update()
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    try:
        r = requests.get(url, params={"offset": last_id + 1, "timeout": 5, "allowed_updates": ["message", "callback_query"]}, timeout=15)
        updates = r.json().get("result", [])
    except Exception:
        updates = []
    for upd in updates:
        uid = upd.get("update_id", 0)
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
        _save_last_update(uid)
    if not updates:
        print(f"[{datetime.now()}] لا أوامر جديدة")

if __name__ == "__main__":
    listen()
