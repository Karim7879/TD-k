# bot_listener.py — النسخة النهائية الكاملة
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
        res = requests.post(url, json=payload, timeout=20).json()
        if not res.get("ok"):
            print(f"Telegram API warning ({method}): {res}")
        return res
    except Exception as e:
        print(f"API Error ({method}): {e}")
        return {}

def delete_webhook():
    # حذف أي Webhook نشط لضمان عمل getUpdates
    res = _api("deleteWebhook", {"drop_pending_updates": False})
    if res.get("ok"):
        print("✅ Webhook cleared (if any)")
    else:
        print(f"⚠️ Webhook clear result: {res}")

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

def _get_last_update():
    if os.path.exists(LAST_UPDATE_FILE):
        try:
            return json.load(open(LAST_UPDATE_FILE)).get("last_update_id", 0)
        except Exception:
            return 0
    return 0

def _save_last_update(uid):
    try:
        json.dump({"last_update_id": uid}, open(LAST_UPDATE_FILE, "w"))
    except Exception:
        pass

def _load_users():
    if os.path.exists(USERS_FILE):
        try:
            return json.load(open(USERS_FILE))
        except Exception:
            return {}
    return {}

def _save_users(u):
    try:
        json.dump(u, open(USERS_FILE, "w"), ensure_ascii=False)
    except Exception:
        pass

def _is_admin(chat_id):
    return str(chat_id) == str(ADMIN_ID)

def _is_banned(chat_id):
    return _load_users().get(str(chat_id), {}).get("banned", False)

def _register_user(chat_id, username=""):
    users = _load_users()
    uid = str(chat_id)
    if uid not in users:
        users[uid] = {"username": username, "banned": False, "joined": now_alg().isoformat()}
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

def run_market_scan(chat_id):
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
            send(chat_id, "❌ بيانات غير كافية حالياً")
            return

        weights = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}
        mtf = max(-100, min(100, sum(tf_results[tf]["score"] * w for tf, w in weights.items() if tf in tf_results)))
        sent = get_sentiment()
        combined = 0.6 * (sent["score"] * 100) + 0.4 * ((fear_greed - 50) * 2)

        ml_score = 0
        if "1d" in data and not data["1d"].empty:
            ml = train_and_predict(data["1d"])
            if ml:
                ml_score = (ml["prob_up"] - 0.5) * 200

        final = 0.4 * mtf + 0.3 * combined + 0.3 * ml_score

        if final >= 25:
            direction, confidence, header = "buy", min(100, 50 + final * 0.5), "🟢 *إشارة شراء*"
        elif final <= -25:
            direction, confidence, header = "sell", min(100, 50 + abs(final) * 0.5), "🔴 *إشارة بيع*"
        else:
            direction, confidence, header = None, 0, "⚪ *لا توجد إشارة واضحة*"

        tf_summary = ""
        for tf, w in weights.items():
            if tf in tf_results:
                r = tf_results[tf]["regime"]
                tf_summary += f"• {tf}: {tf_results[tf]['score']:+.0f} | {r['trend']} | ADX {r['adx']:.1f}\n"

        msg = (
            f"{header}\n━━━━━━━━━━━━━━━━\n"
            f"📊 *النتيجة المركبة:* {final:+.0f}/100\n"
            f"💭 *المشاعر:* أخبار {sent['score']*100:+.0f} | خوف/طمع {fear_greed} | مركب {combined:+.0f}\n"
            f"🤖 *ML:* احتمالية الصعود {(ml_score/2+50):.1f}%\n\n"
            f"📈 *الأطر:*\n{tf_summary}"
        )

        if direction:
            latest = tf_results.get("1h", tf_results.get("1d"))["latest"]
            plan = build_trade_plan(float(latest["Close"]), float(latest["ATR"]), direction, confidence)
            msg += (
                f"━━━━━━━━━━━━━━━━\n"
                f"💵 الدخول: `{plan['entry']:.2f}`\n"
                f"🛑 وقف الخسارة: `{plan['stop_loss']:.2f}`\n"
                f"🎯 الهدف 1: `{plan['take_profit_1']:.2f}`\n"
                f"🎯 الهدف 2: `{plan['take_profit_2']:.2f}`\n"
                f"⚡ الرافعة: {plan['leverage']}\n"
                f"📊 الثقة: {confidence:.0f}%\n"
            )
        msg += f"\n⚠️ تحليل آلي — ليست نصيحة مالية\n🕐 {now_alg().strftime('%Y-%m-%d %H:%M')}"
        send(chat_id, msg)
    except Exception as e:
        send(chat_id, f"❌ خطأ أثناء التحليل: `{e}`")

def handle_command(text, chat_id, username=""):
    _register_user(chat_id, username)
    if _is_banned(chat_id):
        send(chat_id, "🚫 *أنت محظور من استخدام هذا البوت.*")
        return

    raw = text.strip()
    norm = raw.lower().lstrip("/")
    admin = _is_admin(chat_id)
    kb = _admin_keyboard() if admin else _main_keyboard()

    if norm in ["start", "help", "❓ مساعدة", "مساعدة"]:
        welcome = (
            "🥇 *مرحبًا بك في TD-K*\n"
            "منظومة تحليل الذهب والفوركس المتكاملة\n\n"
            "استخدم الأزرار بالأسفل أو الأوامر:\n"
            "/scan /news /price /signal /status /support"
        )
        if admin:
            welcome += "\n\n👑 *أنت الأدمن:* لديك أزرار إدارة المستخدمين والحظر."
        send(chat_id, welcome, kb)
        send(chat_id, "⚡ *اختر إجراءً سريعاً:*", _inline_menu())
        return

    if norm in ["status", "⚙️ حالة المنظومة", "حالة المنظومة"]:
        send(chat_id, f"✅ *TD-K تعمل*\n🕐 {now_alg().strftime('%Y-%m-%d %H:%M')}\n📡 المراقبة التلقائية مفعلة", kb)
        return

    if norm in ["news", "📰 أخبار الفوركس", "أخبار الفوركس"]:
        send(chat_id, "⏳ جاري جلب أخبار الفوركس والذهب...")
        from news_engine import build_news_message
        send(chat_id, build_news_message(), kb)
        return

    if norm in ["price", "💵 السعر الحالي", "السعر الحالي"]:
        from data_engine import get_all_timeframes
        data, _ = get_all_timeframes()
        if "1h" in data and not data["1h"].empty:
            price = float(data["1h"]["Close"].iloc[-1])
            send(chat_id, f"💵 *سعر الذهب الحالي:*\n`{price:.2f}` USD/oz\n🕐 {now_alg().strftime('%H:%M:%S')}", kb)
        else:
            send(chat_id, "⚠️ لم يتم جلب السعر حالياً", kb)
        return

    if norm in ["scan", "🔍 تحليل السوق", "تحليل السوق", "signal", "🎯 آخر إشارة", "آخر إشارة"]:
        run_market_scan(chat_id)
        return

    if norm in ["support", "📞 اتصل بالدعم", "اتصل بالدعم"]:
        users = _load_users()
        users[f"awaiting_support_{chat_id}"] = True
        _save_users(users)
        send(chat_id, "📞 *الدعم الفني*\n\nاكتب رسالتك الآن وسيتم تحويلها فوراً إلى الإدارة.", kb)
        return

    if admin:
        if norm in ["users", "👥 المستخدمون", "المستخدمون"]:
            users = _load_users()
            lines = ["👥 *المستخدمون:*"]
            count = 0
            for uid, info in users.items():
                if uid.startswith("awaiting_support"):
                    continue
                count += 1
                st = "🚫 محظور" if info.get("banned") else "✅ نشط"
                lines.append(f"• `{uid}` | @{info.get('username','-')} | {st}")
            if count == 0:
                lines.append("لا يوجد مستخدمون بعد.")
            send(chat_id, "\n".join(lines), kb)
            return

        if norm in ["🚫 حظر مستخدم", "حظر مستخدم"] or norm.startswith("ban "):
            if norm.startswith("ban "):
                target = raw.split(" ", 1)[1].strip().lstrip("@")
                users = _load_users()
                found = None
                for uid, info in users.items():
                    if uid == target or info.get("username") == target:
                        found = uid
                        break
                if found:
                    users[found]["banned"] = True
                    _save_users(users)
                    send(chat_id, f"✅ تم حظر `{found}`", kb)
                else:
                    send(chat_id, f"⚠️ لم يتم العثور على `{target}`", kb)
            else:
                send(chat_id, "أرسل الأمر:\n`/ban USER_ID_OR_USERNAME`", kb)
            return

        if norm in ["✅ فك حظر", "فك حظر"] or norm.startswith("unban "):
            if norm.startswith("unban "):
                target = raw.split(" ", 1)[1].strip().lstrip("@")
                users = _load_users()
                found = None
                for uid, info in users.items():
                    if uid == target or info.get("username") == target:
                        found = uid
                        break
                if found:
                    users[found]["banned"] = False
                    _save_users(users)
                    send(chat_id, f"✅ تم فك الحظر عن `{found}`", kb)
                else:
                    send(chat_id, f"⚠️ لم يتم العثور على `{target}`", kb)
            else:
                send(chat_id, "أرسل الأمر:\n`/unban USER_ID_OR_USERNAME`", kb)
            return

    users = _load_users()
    if users.get(f"awaiting_support_{chat_id}"):
        users.pop(f"awaiting_support_{chat_id}", None)
        _save_users(users)
        send(chat_id, "✅ تم إرسال رسالتك إلى الإدارة. شكراً لتواصلك.", kb)
        send(ADMIN_ID, f"📞 *رسالة دعم جديدة*\nمن: `{chat_id}` (@{username})\n\n{raw}")
        return

    send(chat_id, "❓ أمر غير معروف. استخدم الأزرار أو أرسل /help", kb)

def listen():
    delete_webhook()
    setup_commands()
    last_id = _get_last_update()
    start_time = time.time()
    print(f"[{now_alg()}] Bot listener started. Last update: {last_id}")

    while time.time() - start_time < MAX_RUN_SECONDS:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
        try:
            r = requests.get(
                url,
                params={"offset": last_id + 1, "timeout": 10, "allowed_updates": ["message", "callback_query"]},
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

    print(f"[{now_alg()}] Bot listener finished (5h25m limit).")

if __name__ == "__main__":
    listen()
