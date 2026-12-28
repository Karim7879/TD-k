# bot_listener.py — النسخة الاحترافية الكاملة مع لوحة الأدمن
import json
import os
import time
import requests
from datetime import datetime, timedelta, timezone
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ADMIN_ID

TZ_ALG = timezone(timedelta(hours=1))
USERS_FILE = "bot_users.json"
SUPPORT_FILE = "bot_support.json"
MAX_RUN_SECONDS = 5 * 3600 + 1500

def now_alg():
    return datetime.now(TZ_ALG)

def _api(method, payload):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    try:
        r = requests.post(url, json=payload, timeout=20)
        res = r.json()
        if not res.get("ok"):
            print(f"API warning ({method}): {res}")
        return res
    except Exception as e:
        print(f"API error ({method}): {e}")
        return {}

def delete_webhook():
    res = _api("deleteWebhook", {"drop_pending_updates": False})
    print("deleteWebhook:", res)

def setup_commands():
    commands = [
        {"command": "start",    "description": "🚀 بدء وتثبيت الأزرار"},
        {"command": "scan",     "description": "🔍 تحليل السوق الكامل"},
        {"command": "news",     "description": "📰 أخبار الفوركس والذهب"},
        {"command": "price",    "description": "💵 سعر الذهب الحالي"},
        {"command": "signal",   "description": "🎯 آخر إشارة"},
        {"command": "status",   "description": "⚙️ حالة المنظومة"},
        {"command": "users",    "description": "👥 إدارة المستخدمين (أدمن)"},
        {"command": "ban",      "description": "🚫 حظر مستخدم (أدمن)"},
        {"command": "unban",    "description": "✅ فك حظر مستخدم (أدمن)"},
        {"command": "restrict", "description": "⏳ تقييد مستخدم (أدمن)"},
        {"command": "broadcast","description": "📢 إذاعة رسالة (أدمن)"},
        {"command": "support",  "description": "📞 اتصل بالدعم"},
        {"command": "help",     "description": "❓ المساعدة"},
    ]
    _api("setMyCommands", {"commands": commands})
    _api("setChatMenuButton", {"menu_button": {"type": "commands"}})

def _load_json(path):
    if os.path.exists(path):
        try:
            return json.load(open(path))
        except Exception:
            return {}
    return {}

def _save_json(path, data):
    try:
        json.dump(data, open(path, "w"), ensure_ascii=False)
    except Exception:
        pass

def _load_users():
    return _load_json(USERS_FILE)

def _save_users(u):
    _save_json(USERS_FILE, u)

def _load_support():
    return _load_json(SUPPORT_FILE)

def _save_support(s):
    _save_json(SUPPORT_FILE, s)

def _is_admin(chat_id):
    return str(chat_id) in [str(ADMIN_ID), str(TELEGRAM_CHAT_ID)]

def _register_user(chat_id, username=""):
    users = _load_users()
    uid = str(chat_id)
    if uid not in users:
        users[uid] = {"username": username, "banned": False, "restricted_until": 0, "joined": now_alg().isoformat()}
    else:
        if username:
            users[uid]["username"] = username
    _save_users(users)

def _is_banned(chat_id):
    return _load_users().get(str(chat_id), {}).get("banned", False)

def _is_restricted(chat_id):
    info = _load_users().get(str(chat_id), {})
    until = info.get("restricted_until", 0)
    return until and time.time() < until

def _find_user(target, users):
    t = str(target).strip().lstrip("@")
    for uid, info in users.items():
        if uid == t or str(info.get("username", "")).lower() == t.lower():
            return uid
    return None

def _admin_keyboard():
    return {
        "keyboard": [
            [{"text": "🔍 تحليل السوق"}, {"text": "📰 أخبار الفوركس"}],
            [{"text": "💵 السعر الحالي"}, {"text": "🎯 آخر إشارة"}],
            [{"text": "👥 إدارة المستخدمين"}, {"text": "📞 رسائل الدعم"}],
            [{"text": "🚫 حظر مستخدم"}, {"text": "✅ فك حظر"}],
            [{"text": "⏳ تقييد مستخدم"}, {"text": "📢 إذاعة رسالة"}],
            [{"text": "⚙️ حالة المنظومة"}, {"text": "❓ مساعدة"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }

def _user_keyboard():
    return {
        "keyboard": [
            [{"text": "🔍 تحليل السوق"}, {"text": "📰 أخبار الفوركس"}],
            [{"text": "💵 السعر الحالي"}, {"text": "🎯 آخر إشارة"}],
            [{"text": "⚙️ حالة المنظومة"}, {"text": "📞 اتصل بالدعم"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }

def send(chat_id, text, keyboard=None, inline=None):
    payload = {"chat_id": chat_id, "text": text}
    if keyboard:
        payload["reply_markup"] = keyboard
    if inline:
        payload["reply_markup"] = {"inline_keyboard": inline}
    # أولاً مع Markdown، وإذا فشل نرسل بدون Markdown
    payload["parse_mode"] = "Markdown"
    r = _api("sendMessage", payload)
    if not r.get("ok"):
        payload.pop("parse_mode", None)
        _api("sendMessage", payload)

def answer_callback(cb_id):
    _api("answerCallbackQuery", {"callback_query_id": cb_id})

def run_market_scan(chat_id, kb):
    send(chat_id, "⏳ جاري تحليل السوق الكامل... (قد يستغرق 30–60 ثانية)", kb)
    from data_engine import get_all_timeframes
    from technical_engine import analyze_timeframe
    from sentiment_engine import get_sentiment
    from ml_engine import train_and_predict
    from risk_engine import build_trade_plan
    try:
        data, fear_greed = get_all_timeframes()
        tf_results = {tf: analyze_timeframe(df) for tf, df in data.items() if not df.empty and len(df) >= 50}
        if not tf_results:
            send(chat_id, "❌ بيانات غير كافية حالياً", kb)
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
            direction, confidence, header = "buy", min(100, 50 + final * 0.5), "🟢 إشارة شراء"
        elif final <= -25:
            direction, confidence, header = "sell", min(100, 50 + abs(final) * 0.5), "🔴 إشارة بيع"
        else:
            direction, confidence, header = None, 0, "⚪ لا توجد إشارة واضحة"
        tf_summary = ""
        for tf, w in weights.items():
            if tf in tf_results:
                r = tf_results[tf]["regime"]
                tf_summary += f"• {tf}: {tf_results[tf]['score']:+.0f} | {r['trend']} | ADX {r['adx']:.1f}\n"
        msg = f"{header}\n━━━━━━━━━━━━━━━━\n📊 النتيجة المركبة: {final:+.0f}/100\n💭 المشاعر: أخبار {sent['score']*100:+.0f} | خوف/طمع {fear_greed} | مركب {combined:+.0f}\n🤖 ML: احتمالية الصعود {(ml_score/2+50):.1f}%\n\n📈 الأطر:\n{tf_summary}"
        if direction:
            latest = tf_results.get("1h", tf_results.get("1d"))["latest"]
            plan = build_trade_plan(float(latest["Close"]), float(latest["ATR"]), direction, confidence)
            msg += f"━━━━━━━━━━━━━━━━\n💵 الدخول: {plan['entry']:.2f}\n🛑 وقف الخسارة: {plan['stop_loss']:.2f}\n🎯 الهدف 1: {plan['take_profit_1']:.2f}\n🎯 الهدف 2: {plan['take_profit_2']:.2f}\n⚡ الرافعة: {plan['leverage']}\n📊 الثقة: {confidence:.0f}%\n"
        msg += f"\n⚠️ تحليل آلي — ليست نصيحة مالية\n🕐 {now_alg().strftime('%Y-%m-%d %H:%M')}"
        send(chat_id, msg, kb)
    except Exception as e:
        send(chat_id, f"❌ خطأ أثناء التحليل: {e}", kb)

def show_users(chat_id, kb):
    users = _load_users()
    if not users:
        send(chat_id, "👥 لا يوجد مستخدمون مسجلون بعد.", kb)
        return
    lines = ["👥 *قائمة المستخدمين ولوحة التحكم:*\nاضغط على الأزرار تحت كل مستخدم:"]
    inline = []
    for uid, info in users.items():
        if not isinstance(info, dict):
            continue
        st = "🚫 محظور" if info.get("banned") else ("⏳ مقيد" if _is_restricted(uid) else "✅ نشط")
        uname = info.get("username", "-")
        lines.append(f"• `{uid}` | @{uname} | {st}")
        inline.append([
            {"text": f"🚫 حظر {uname or uid}", "callback_data": f"ban_{uid}"},
            {"text": "⏳ تقييد 1س", "callback_data": f"res60_{uid}"},
            {"text": "✅ فك", "callback_data": f"unban_{uid}"},
        ])
    send(chat_id, "\n".join(lines), kb, inline=inline[:20])

def handle_callback(cb):
    answer_callback(cb.get("id"))
    data = cb.get("data", "")
    chat_id = cb.get("message", {}).get("chat", {}).get("id")
    if not chat_id or not _is_admin(chat_id):
        return
    users = _load_users()
    if data.startswith("ban_"):
        uid = data.replace("ban_", "")
        if uid in users:
            users[uid]["banned"] = True
            _save_users(users)
            send(chat_id, f"✅ تم حظر المستخدم `{uid}`", _admin_keyboard())
    elif data.startswith("unban_"):
        uid = data.replace("unban_", "")
        if uid in users:
            users[uid]["banned"] = False
            users[uid]["restricted_until"] = 0
            _save_users(users)
            send(chat_id, f"✅ تم فك الحظر/التقييد عن `{uid}`", _admin_keyboard())
    elif data.startswith("res60_"):
        uid = data.replace("res60_", "")
        if uid in users:
            users[uid]["restricted_until"] = time.time() + 3600
            _save_users(users)
            send(chat_id, f"⏳ تم تقييد `{uid}` لمدة ساعة (يستطيع القراءة فقط).", _admin_keyboard())

def handle_command(text, chat_id, username=""):
    _register_user(chat_id, username)
    if _is_banned(chat_id):
        send(chat_id, "🚫 أنت محظور من استخدام هذا البوت.")
        return
    raw = text.strip()
    norm = raw.lower().lstrip("/")
    admin = _is_admin(chat_id)
    kb = _admin_keyboard() if admin else _user_keyboard()

    if norm in ["start", "help", "❓ مساعدة", "مساعدة"]:
        if admin:
            welcome = "👑 *أهلاً بك يا أدمن TD-K*\nالأزرار الثابتة بالأسفل جاهزة للتحكم الكامل:\n/users لعرض المستخدمين مع أزرار الحظر والتقييد."
        else:
            welcome = "🥇 *مرحباً بك في TD-K*\nاختر من الأزرار بالأسفل."
        send(chat_id, welcome, kb)
        return

    if norm in ["status", "⚙️ حالة المنظومة"]:
        send(chat_id, f"✅ *TD-K تعمل*\n🕐 {now_alg().strftime('%Y-%m-%d %H:%M')}\n👑 الأدمن: `{ADMIN_ID}`", kb)
        return

    if norm in ["price", "💵 السعر الحالي"]:
        from data_engine import get_all_timeframes
        data, _ = get_all_timeframes()
        if "1h" in data and not data["1h"].empty:
            price = float(data["1h"]["Close"].iloc[-1])
            send(chat_id, f"💵 سعر الذهب الحالي: {price:.2f} USD/oz\n🕐 {now_alg().strftime('%H:%M:%S')}", kb)
        else:
            send(chat_id, "⚠️ لم يتم جلب السعر حالياً", kb)
        return

    if norm in ["news", "📰 أخبار الفوركس"]:
        send(chat_id, "⏳ جاري جلب أخبار الفوركس والذهب...", kb)
        from news_engine import build_news_message
        send(chat_id, build_news_message(), kb)
        return

    if norm in ["scan", "🔍 تحليل السوق", "signal", "🎯 آخر إشارة"]:
        if not admin and _is_restricted(chat_id):
            send(chat_id, "⏳ حسابك مقيد مؤقتاً: يمكنك استخدام /price و /status فقط.", kb)
            return
        run_market_scan(chat_id, kb)
        return

    if norm in ["support", "📞 اتصل بالدعم"]:
        if not admin and _is_restricted(chat_id):
            send(chat_id, "⏳ حسابك مقيد مؤقتاً.", kb)
            return
        sup = _load_support()
        sup[str(chat_id)] = {"awaiting": True, "username": username}
        _save_support(sup)
        send(chat_id, "📞 *الدعم الفني*\nاكتب رسالتك الآن وسيتم إرسالها إلى الأدمن فوراً.", kb)
        return

    if admin:
        if norm in ["users", "👥 إدارة المستخدمين"]:
            show_users(chat_id, kb)
            return
        if norm in ["📞 رسائل الدعم"]:
            sup = _load_support()
            lines = ["📞 *رسائل الدعم:*"]
            cnt = 0
            for uid, info in sup.items():
                if info.get("msg"):
                    cnt += 1
                    lines.append(f"• `{uid}` (@{info.get('username','-')}): {info['msg']}")
            send(chat_id, "\n".join(lines) if cnt else "لا توجد رسائل دعم.", kb)
            return
        if norm in ["🚫 حظر مستخدم"]:
            send(chat_id, "أرسل: `/ban ID` أو `@username`\nأو استخدم /users للأزرار السريعة.", kb)
            return
        if norm.startswith("ban "):
            target = raw.split(" ", 1)[1]
            users = _load_users()
            uid = _find_user(target, users)
            if uid:
                users[uid]["banned"] = True
                _save_users(users)
                send(chat_id, f"✅ تم حظر `{uid}`", kb)
            else:
                send(chat_id, f"⚠️ لم أجد `{target}`", kb)
            return
        if norm in ["✅ فك حظر"]:
            send(chat_id, "أرسل: `/unban ID` أو `@username`", kb)
            return
        if norm.startswith("unban "):
            target = raw.split(" ", 1)[1]
            users = _load_users()
            uid = _find_user(target, users)
            if uid:
                users[uid]["banned"] = False
                users[uid]["restricted_until"] = 0
                _save_users(users)
                send(chat_id, f"✅ تم فك الحظر عن `{uid}`", kb)
            else:
                send(chat_id, f"⚠️ لم أجد `{target}`", kb)
            return
        if norm in ["⏳ تقييد مستخدم"]:
            send(chat_id, "أرسل: `/restrict ID 60` (60 دقيقة)", kb)
            return
        if norm.startswith("restrict "):
            parts = raw.split()
            if len(parts) >= 2:
                target = parts[1]
                mins = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 60
                users = _load_users()
                uid = _find_user(target, users)
                if uid:
                    users[uid]["restricted_until"] = time.time() + mins * 60
                    _save_users(users)
                    send(chat_id, f"⏳ تم تقييد `{uid}` لمدة {mins} دقيقة.", kb)
                else:
                    send(chat_id, f"⚠️ لم أجد `{target}`", kb)
            return
        if norm in ["📢 إذاعة رسالة"]:
            send(chat_id, "أرسل: `/broadcast نص الرسالة`", kb)
            return
        if norm.startswith("broadcast "):
            msg_text = raw.split(" ", 1)[1]
            users = _load_users()
            sent = 0
            for uid, info in users.items():
                if isinstance(info, dict) and not info.get("banned"):
                    send(uid, f"📢 *رسالة من الإدارة:*\n{msg_text}")
                    sent += 1
            send(chat_id, f"✅ تم الإرسال إلى {sent} مستخدم.", kb)
            return

    # استقبال رسالة دعم
    sup = _load_support()
    if sup.get(str(chat_id), {}).get("awaiting"):
        sup[str(chat_id)] = {"awaiting": False, "username": username, "msg": raw, "time": now_alg().isoformat()}
        _save_support(sup)
        send(chat_id, "✅ تم إرسال رسالتك للإدارة.", kb)
        inline = [[{"text": "💬 رد على المستخدم", "callback_data": f"reply_{chat_id}"}]]
        send(ADMIN_ID, f"📞 *رسالة دعم*\nمن: `{chat_id}` (@{username})\n\n{raw}", _admin_keyboard(), inline=inline)
        return

    send(chat_id, "❓ اختر من الأزرار الثابتة بالأسفل.", kb)

def listen():
    print("BOT START | TOKEN:", TELEGRAM_BOT_TOKEN[:15], "| ADMIN:", ADMIN_ID)
    delete_webhook()
    setup_commands()
    last_id = 0  # نبدأ من الصفر لاستقبال أي أوامر معلقة فوراً
    start_time = time.time()
    print(f"[{now_alg()}] Polling started...")

    while time.time() - start_time < MAX_RUN_SECONDS:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
        try:
            params = {"timeout": 10}
            if last_id > 0:
                params["offset"] = last_id + 1
            r = requests.get(url, params=params, timeout=15)
            data = r.json()
            if not data.get("ok"):
                print("getUpdates error:", data)
                time.sleep(3)
                continue
            updates = data.get("result", [])
        except Exception as e:
            print("Poll error:", e)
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
                handle_callback(cb)
        time.sleep(0.5)

    print(f"[{now_alg()}] Polling ended (timeout).")

if __name__ == "__main__":
    listen()
