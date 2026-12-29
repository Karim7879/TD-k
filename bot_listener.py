# bot_listener.py — بوت تيليغرام كامل (أوامر + صلاحيات + إحصائيات)
import json
import os
import time
import requests
from datetime import datetime, timedelta, timezone
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ADMIN_ID

TZ_ALG = timezone(timedelta(hours=1))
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
    user_commands = [
        {"command": "start",   "description": "🚀 بدء"},
        {"command": "scan",    "description": "🔍 تحليل السوق"},
        {"command": "news",    "description": "📰 أخبار الفوركس"},
        {"command": "price",   "description": "💵 السعر الحالي"},
        {"command": "signals", "description": "🎯 الإشارات النشطة"},
        {"command": "stats",   "description": "📊 الإحصائيات"},
        {"command": "status",  "description": "⚙️ حالة الحساب"},
        {"command": "support", "description": "📞 اتصل بالدعم"},
        {"command": "help",    "description": "❓ المساعدة"},
    ]
    _api("setMyCommands", {"commands": user_commands})
    admin_commands = user_commands + [
        {"command": "users",     "description": "👥 إدارة المستخدمين (أدمن)"},
        {"command": "ban",       "description": "🚫 حظر (أدمن)"},
        {"command": "unban",     "description": "✅ فك حظر (أدمن)"},
        {"command": "broadcast", "description": "📢 إذاعة (أدمن)"},
        {"command": "approve",   "description": "✅ اعتماد دفعة (أدمن)"},
    ]
    if str(ADMIN_ID).lstrip("-").isdigit():
        _api("setMyCommands", {"commands": admin_commands,
                               "scope": {"type": "chat", "chat_id": int(ADMIN_ID)}})
    _api("setChatMenuButton", {"menu_button": {"type": "commands"}})

def send(chat_id, text, remove_keyboard=False, inline=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}
    if remove_keyboard:
        payload["reply_markup"] = {"remove_keyboard": True}
    elif inline:
        payload["reply_markup"] = {"inline_keyboard": inline}
    r = _api("sendMessage", payload)
    if not r.get("ok"):
        payload.pop("parse_mode", None)
        _api("sendMessage", payload)

def answer_callback(cb_id):
    _api("answerCallbackQuery", {"callback_query_id": cb_id})

def run_market_scan(chat_id):
    send(chat_id, "⏳ تحليل حي للسوق... (20–60 ثانية)")
    from data_engine import get_all_timeframes
    from consensus_engine import evaluate
    try:
        data, meta = get_all_timeframes()
        res = evaluate(data, meta)
        if not res.get("ok"):
            send(chat_id, f"❌ {res.get('error', 'بيانات غير كافية')}")
            return
        d = res["decision"]
        title = {"buy": "🟢 إشارة شراء", "sell": "🔴 إشارة بيع", "wait": "⚪ انتظار"}[d]
        lines = [
            title, "━━━━━━━━━━━━━━━━",
            f"💵 السعر اللحظي: {res['live_price']:.2f}" if res.get("live_price") else "💵 السعر: غير متوفر",
            f"🕐 {meta.get('live_time', '-')} ({meta.get('source', '-')})",
            f"📊 النتيجة: {res['total']:+.0f}/100",
            f"🤝 الاتفاق: شراء {res['bull_weight']*100:.0f}% | بيع {res['bear_weight']*100:.0f}%",
            f"🕐 الجلسة: {meta.get('session', '-')}",
        ]
        if d != "wait":
            lines.append(f"📈 الثقة: {res['confidence']:.0f}%")
        lines.append("")
        lines.append("*المحركات:*")
        for e in res["engines"]:
            s_txt = {"buy": "شراء", "sell": "بيع", "wait": "انتظار"}[e["stance"]]
            lines.append(f"• {e['name']}: {e['score']:+.0f} ({s_txt})")
        if res.get("smc") and res["smc"].get("reasons"):
            lines.append("")
            lines.append("*Smart Money:*")
            for r in res["smc"]["reasons"][:4]:
                lines.append(f"• {r}")
        if res.get("plan"):
            p = res["plan"]
            lines += [
                "━━━━━━━━━━━━━━━━",
                f"💵 الدخول: {p['entry']:.2f}",
                f"🛑 وقف الخسارة: {p['stop_loss']:.2f}",
                f"🎯 الهدف 1: {p['take_profit_1']:.2f}",
                f"🎯 الهدف 2: {p['take_profit_2']:.2f}",
                f"⚡ الرافعة: {p['leverage']}",
                f"📏 ATR: {p['atr']:.2f}",
            ]
        else:
            lines.append("")
            lines.append(f"⏳ السبب: {res.get('reject', 'انتظار')}")
        lines += ["━━━━━━━━━━━━━━━━", "⚠️ تحليل آلي — ليست نصيحة مالية"]
        send(chat_id, "\n".join(lines))
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")

def handle_command(text, chat_id, username=""):
    from db import (get_or_create_user, has_active_access, is_owner,
                    subscription_status, get_open_signals, get_stats)
    get_or_create_user(chat_id, username)
    raw = text.strip()
    norm = raw.lower().lstrip("/")
    admin = is_owner(chat_id) or str(chat_id) == str(ADMIN_ID)

    if norm in ["start", "help", "❓ مساعدة", "مساعدة"]:
        if admin:
            welcome = ("👑 *أهلاً أدمن TD-K*\n"
                       "اضغط *القائمة* للوصول لكل الأوامر:\n"
                       "/scan /news /price /signals /stats /status /users /broadcast")
        else:
            welcome = ("🥇 *أهلاً بك في TD-K Premium*\n"
                       "اضغط *القائمة* للاختيار من الأوامر:\n"
                       "/scan /news /price /signals /stats /status")
        send(chat_id, welcome, remove_keyboard=True)
        return

    if norm == "status":
        st = subscription_status(chat_id)
        t = st.get("type", "unknown")
        if t == "owner":
            send(chat_id, "✅ *حسابك:* مالك المنظومة — صلاحيات كاملة")
        elif t == "trial":
            send(chat_id, f"🎁 *تجربة مجانية* — متبقٍ {st.get('days_left', 0)} يوم")
        elif t == "paid":
            send(chat_id, f"💎 *اشتراك نشط* — متبقٍ {st.get('days_left', 0)} يوم")
        elif t == "expired":
            send(chat_id, "⏳ *انتهت صلاحية اشتراكك*\nللتفعيل: /subscribe")
        else:
            send(chat_id, "🆕 أرسل /start للتسجيل")
        return

    # التحقق من الصلاحية لباقي الأوامر
    if not admin and not has_active_access(chat_id):
        st = subscription_status(chat_id)
        if st.get("type") == "trial":
            send(chat_id, f"🎁 تجربتك متبقٍ {st.get('days_left', 0)} يوم")
            return
        send(chat_id, "⏳ *انتهت صلاحية حسابك*\n\nاختر باقة:\n/subscribe")
        return

    if norm == "price":
        from data_engine import get_all_timeframes
        data, meta = get_all_timeframes()
        lp = meta.get("live_price")
        if lp:
            send(chat_id, f"💵 *XAU/USD:* `{lp:.2f}`\n🕐 {meta.get('live_time', '-')}\n📡 {meta.get('source', '-')}\n🌐 جلسة: {meta.get('session', '-')}")
        else:
            send(chat_id, "⚠️ تعذر جلب السعر")
        return

    if norm == "news":
        send(chat_id, "⏳ جاري جلب الأخبار...")
        from news_engine import build_news_message
        send(chat_id, build_news_message())
        return

    if norm in ["scan", "signal"]:
        run_market_scan(chat_id)
        return

    if norm == "signals":
        open_sigs = get_open_signals()
        if not open_sigs:
            send(chat_id, "⚪ لا توجد إشارات نشطة حالياً")
            return
        lines = ["🎯 *الإشارات النشطة:*", "━━━━━━━━━━━━━━━━"]
        for s in open_sigs:
            d = s["direction"]
            lines.append(f"#{s['id']} | {'🟢' if d == 'buy' else '🔴'} {d.upper()} | ثقة {float(s.get('confidence') or 0):.0f}%")
            lines.append(f"  💵 {float(s['entry']):.2f} | 🛑 {float(s['stop_loss']):.2f}")
            lines.append(f"  🎯 {float(s['take_profit_1']):.2f} / {float(s['take_profit_2']):.2f}")
            lines.append(f"  الحالة: {s['state']}")
        send(chat_id, "\n".join(lines))
        return

    if norm == "stats":
        st = get_stats()
        send(chat_id,
             f"📊 *إحصائيات المنظومة:*\n"
             f"━━━━━━━━━━━━━━━━\n"
             f"📈 إجمالي الإشارات المغلقة: {st['total']}\n"
             f"🏆 رابحة: {st['wins']} | 🛑 خاسرة: {st['losses']} | ⏳ منتهية: {st['expired']}\n"
             f"📈 نسبة النجاح: *{st['win_rate']}%*\n"
             f"💰 متوسط الحركة: {st['avg_pnl']:+.2f}%")
        return

    if norm == "support":
        send(chat_id, "📞 للتواصل مع الإدارة أرسل رسالتك مباشرة.")
        return

    if admin:
        if norm == "users":
            send(chat_id, "👥 استخدم `/users` بعد تفعيل جدول المستخدمين")
            return
        if norm.startswith("broadcast "):
            msg_text = raw.split(" ", 1)[1]
            send(chat_id, f"📢 سيتم إرسال الرسالة إلى جميع المستخدمين (يدعم SQL مستقبلاً)")
            return

    send(chat_id, "❓ أمر غير معروف. اضغط *القائمة*.")

def listen():
    print("BOT START | ADMIN:", ADMIN_ID)
    delete_webhook()
    setup_commands()
    last_id = 0
    start_time = time.time()
    while time.time() - start_time < MAX_RUN_SECONDS:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
        try:
            params = {"timeout": 10}
            if last_id > 0:
                params["offset"] = last_id + 1
            r = requests.get(url, params=params, timeout=15)
            data = r.json()
            if not data.get("ok"):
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
                try:
                    handle_command(text, chat_id, username)
                except Exception as e:
                    print("command error:", e)
            cb = upd.get("callback_query", {})
            if cb:
                answer_callback(cb.get("id"))
        time.sleep(0.5)
    print(f"[{now_alg()}] bot done")

if __name__ == "__main__":
    listen()
