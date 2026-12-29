# bot_listener.py — النسخة النهائية الكاملة
import json
import time
import requests
from datetime import datetime, timedelta, timezone
from config import (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ADMIN_ID,
                    USDT_TRC20, BTC_ADDRESS)

try:
    from config import SYMBOLS
except ImportError:
    SYMBOLS = {"XAUUSD": {"yf": "GC=F", "kind": "gold", "decimals": 2}}

TZ_ALG = timezone(timedelta(hours=1))
MAX_RUN_SECONDS = 5 * 3600 + 1500
PENDING_TTL_MIN = 30

PAYMENT_METHODS = {
    "trc20": {"label": "USDT (TRC20)", "emoji": "💵", "address": lambda: USDT_TRC20},
    "btc":   {"label": "Bitcoin (BTC)", "emoji": "₿",  "address": lambda: BTC_ADDRESS},
}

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
    _api("deleteWebhook", {"drop_pending_updates": False})

def setup_commands():
    user_commands = [
        {"command": "start",     "description": "🚀 بدء"},
        {"command": "scan",      "description": "🔍 تحليل السوق"},
        {"command": "markets",   "description": "📊 حالة الرموز"},
        {"command": "news",      "description": "📰 أخبار الفوركس"},
        {"command": "price",     "description": "💵 السعر الحالي"},
        {"command": "status",    "description": "⚙️ حالة الحساب"},
        {"command": "subscribe", "description": "💎 الاشتراك والدفع"},
        {"command": "support",   "description": "📞 الدعم الفني"},
        {"command": "help",      "description": "❓ المساعدة"},
    ]
    _api("setMyCommands", {"commands": user_commands})
    admin_commands = user_commands + [
        {"command": "signals",   "description": "🎯 الإشارات (أدمن)"},
        {"command": "stats",     "description": "📊 الإحصائيات (أدمن)"},
        {"command": "users",     "description": "👥 المستخدمون (أدمن)"},
        {"command": "pending",   "description": "⏳ دفعات معلقة (أدمن)"},
        {"command": "approve",   "description": "✅ اعتماد دفعة (أدمن)"},
        {"command": "reject",    "description": "❌ رفض دفعة (أدمن)"},
        {"command": "broadcast", "description": "📢 إذاعة (أدمن)"},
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

def _active_methods():
    active = []
    for key, meta in PAYMENT_METHODS.items():
        if meta["address"]():
            active.append(key)
    return active

# ================== State: Support ==================
def _set_awaiting_support(chat_id):
    try:
        from db import set_meta
        set_meta(f"support_pending_{chat_id}", "1")
    except Exception as e:
        print("set_awaiting_support:", e)

def _is_awaiting_support(chat_id):
    try:
        from db import get_meta
        v = get_meta(f"support_pending_{chat_id}")
        return bool(v and v.strip() == "1")
    except Exception:
        return False

def _clear_awaiting_support(chat_id):
    try:
        from db import set_meta
        set_meta(f"support_pending_{chat_id}", "")
    except Exception:
        pass

# ================== State: Payment TX ==================
def _set_pending(chat_id, plan_id, method):
    try:
        from db import set_meta
        set_meta(f"pending_tx_{chat_id}", json.dumps({
            "plan_id": plan_id,
            "method": method,
            "started": datetime.now(timezone.utc).isoformat()
        }))
    except Exception as e:
        print("set_pending:", e)

def _get_pending(chat_id):
    try:
        from db import get_meta
        v = get_meta(f"pending_tx_{chat_id}")
        if not v:
            return None
        data = json.loads(v)
        started = data.get("started")
        if started:
            st = datetime.fromisoformat(started.replace("Z", "+00:00"))
            if datetime.now(timezone.utc) - st > timedelta(minutes=PENDING_TTL_MIN):
                _clear_pending(chat_id)
                return None
        return data
    except Exception:
        return None

def _clear_pending(chat_id):
    try:
        from db import set_meta
        set_meta(f"pending_tx_{chat_id}", "")
    except Exception:
        pass

# ================== دفع تفاعلي ==================
def cmd_subscribe(chat_id):
    from db import client
    c = client()
    if not c:
        send(chat_id, "❌ قاعدة البيانات غير متصلة.")
        return
    try:
        res = c.table("plans").select("*").eq("active", True).order("id").execute()
        plans = res.data or []
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")
        return
    if not plans:
        send(chat_id, "⚠️ لا توجد باقات متاحة حالياً.")
        return
    active = _active_methods()
    if not active:
        send(chat_id, "⚠️ الدفع غير مفعل حالياً.")
        return
    lines = ["💎 *اختر الباقة:*", "━━━━━━━━━━━━━━━━"]
    for p in plans:
        lines.append(f"*#{p['id']} — {p['name']}*")
        lines.append(f"   💰 {p['price_usdt']} USDT / {p['duration_days']} يوم")
    inline = []
    for p in plans:
        inline.append([{
            "text": f"💎 {p['name']} — {p['price_usdt']} USDT",
            "callback_data": f"sp_{p['id']}"
        }])
    send(chat_id, "\n".join(lines), inline=inline)

def show_methods(chat_id, plan_id):
    from db import client
    c = client()
    if not c:
        return
    try:
        res = c.table("plans").select("*").eq("id", plan_id).execute()
        if not res.data:
            send(chat_id, "⚠️ الباقة غير موجودة")
            return
        plan = res.data[0]
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")
        return
    active = _active_methods()
    inline = []
    for key in active:
        meta = PAYMENT_METHODS[key]
        inline.append([{
            "text": f"{meta['emoji']} {meta['label']}",
            "callback_data": f"sm_{plan_id}_{key}"
        }])
    inline.append([{"text": "🔙 رجوع للباقات", "callback_data": "sub_back"}])
    send(chat_id,
         f"💎 *الباقة:* {plan['name']} ({plan['price_usdt']} USDT)\n\n"
         f"📤 *اختر طريقة الدفع:*",
         inline=inline)

def show_address(chat_id, plan_id, method):
    from db import client
    c = client()
    if not c:
        return
    try:
        res = c.table("plans").select("*").eq("id", plan_id).execute()
        if not res.data:
            send(chat_id, "⚠️ الباقة غير موجودة")
            return
        plan = res.data[0]
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")
        return
    meta = PAYMENT_METHODS.get(method)
    if not meta:
        send(chat_id, "⚠️ طريقة غير مدعومة")
        return
    addr = meta["address"]()
    if not addr:
        send(chat_id, "⚠️ الطريقة غير مفعلة")
        return
    inline = [[
        {"text": "✅ تأكيد الدفع", "callback_data": f"sc_{plan_id}_{method}"},
        {"text": "🔙 رجوع", "callback_data": f"sp_{plan_id}"},
    ]]
    send(chat_id,
         f"💎 *الباقة:* {plan['name']}\n"
         f"💰 *المبلغ:* {plan['price_usdt']} USDT\n"
         f"📤 *الطريقة:* {meta['label']}\n"
         f"━━━━━━━━━━━━━━━━\n"
         f"📬 *أرسل المبلغ إلى:*\n"
         f"`{addr}`\n\n"
         f"⚠️ *مهم:*\n"
         f"• استخدم الشبكة الصحيحة ({meta['label']})\n"
         f"• احفظ رقم العملية (TX Hash)\n"
         f"• بعد الدفع اضغط *تأكيد الدفع*",
         inline=inline)

def prompt_tx(chat_id, plan_id, method):
    meta = PAYMENT_METHODS.get(method)
    if not meta:
        return
    _clear_awaiting_support(chat_id)
    _set_pending(chat_id, plan_id, method)
    send(chat_id,
         f"📝 *الخطوة الأخيرة*\n"
         f"━━━━━━━━━━━━━━━━\n"
         f"أرسل الآن *رقم العملية (TX Hash)* كرسالة نصية\n\n"
         f"*مثال:*\n"
         f"`abc123def456...`\n\n"
         f"⚠️ تأكد من نسخه كاملاً\n"
         f"🕐 لديك {PENDING_TTL_MIN} دقيقة لإكمال العملية\n"
         f"❌ للإلغاء: /cancel")

def _process_tx(chat_id, username, tx_hash, pending):
    from db import client, create_payment_request, get_or_create_user
    _clear_pending(chat_id)
    tx_hash = tx_hash.strip()
    if len(tx_hash) < 6 or len(tx_hash) > 200:
        send(chat_id, "⚠️ الرقم المرجعي غير صالح.\nأعد المحاولة عبر /subscribe")
        return
    plan_id = pending["plan_id"]
    method = pending["method"]
    c = client()
    if not c:
        send(chat_id, "❌ قاعدة البيانات غير متصلة.")
        return
    try:
        user = get_or_create_user(chat_id, username)
        if not user:
            send(chat_id, "❌ فشل تسجيل المستخدم.")
            return
        plan = c.table("plans").select("*").eq("id", plan_id).execute()
        if not plan.data:
            send(chat_id, "⚠️ الباقة غير موجودة.")
            return
        plan_data = plan.data[0]
        existing = c.table("payment_requests").select("*").eq("tx_hash", tx_hash).execute()
        if existing.data:
            send(chat_id, "⚠️ هذا المرجع مستخدم من قبل.")
            return
        req_id = create_payment_request(
            user_id=user["id"], plan_id=plan_id,
            amount=plan_data["price_usdt"], tx_hash=tx_hash,
            method=method,
        )
        if not req_id:
            send(chat_id, "❌ فشل حفظ الطلب.")
            return
        method_label = PAYMENT_METHODS[method]["label"]
        send(chat_id,
             f"✅ *شكراً لك!*\n"
             f"━━━━━━━━━━━━━━━━\n"
             f"📋 *رقم الطلب:* #{req_id}\n"
             f"💎 *الباقة:* {plan_data['name']}\n"
             f"💰 *المبلغ:* {plan_data['price_usdt']} USDT\n"
             f"📤 *الطريقة:* {method_label}\n"
             f"🔗 *المرجع:* `{tx_hash[:30]}...`\n\n"
             f"⏳ *يرجى الانتظار حتى نتأكد من الدفع*\n"
             f"عادة خلال دقائق إلى ساعة\n"
             f"📞 للاستفسار: /support")
        inline = [[
            {"text": "✅ موافقة", "callback_data": f"approve_{req_id}"},
            {"text": "❌ رفض", "callback_data": f"reject_{req_id}"},
        ]]
        if method == "trc20":
            verify_hint = f"🔍 تحقق: https://tronscan.org/#/transaction/{tx_hash}"
        else:
            verify_hint = f"🔍 تحقق: https://mempool.space/tx/{tx_hash}"
        send(ADMIN_ID,
             f"🔔 *طلب دفع جديد* #{req_id}\n"
             f"━━━━━━━━━━━━━━━━\n"
             f"👤 *المستخدم:* `{chat_id}` (@{username or '-'})\n"
             f"💎 *الباقة:* {plan_data['name']} ({plan_data['price_usdt']} USDT)\n"
             f"📤 *الطريقة:* {method_label}\n"
             f"🔗 *المرجع:* `{tx_hash}`\n\n"
             f"{verify_hint}",
             inline=inline)
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")

def cmd_paid_direct(chat_id, raw, username=""):
    from db import client, create_payment_request, get_or_create_user
    parts = raw.strip().split(maxsplit=3)
    if len(parts) < 4:
        send(chat_id,
             "📝 *الصيغة:* `/paid رقم_الباقة الطريقة الرقم_المرجعي`\n"
             "أو استخدم /subscribe للأزرار التفاعلية.")
        return
    try:
        plan_id = int(parts[1])
    except Exception:
        send(chat_id, "⚠️ رقم الباقة غير صحيح.")
        return
    method = parts[2].lower().strip()
    if method not in PAYMENT_METHODS:
        send(chat_id, f"⚠️ الطريقة يجب أن تكون: {', '.join(_active_methods())}")
        return
    if not PAYMENT_METHODS[method]["address"]():
        send(chat_id, f"⚠️ الطريقة {method} غير مفعلة.")
        return
    tx_ref = parts[3].strip()
    if len(tx_ref) < 6:
        send(chat_id, "⚠️ الرقم المرجعي قصير جداً.")
        return
    c = client()
    if not c:
        send(chat_id, "❌ قاعدة البيانات غير متصلة.")
        return
    try:
        user = get_or_create_user(chat_id, username)
        if not user:
            send(chat_id, "❌ فشل تسجيل المستخدم.")
            return
        plan = c.table("plans").select("*").eq("id", plan_id).execute()
        if not plan.data:
            send(chat_id, f"⚠️ الباقة #{plan_id} غير موجودة.")
            return
        plan_data = plan.data[0]
        existing = c.table("payment_requests").select("*").eq("tx_hash", tx_ref).execute()
        if existing.data:
            send(chat_id, "⚠️ هذا المرجع مستخدم من قبل.")
            return
        req_id = create_payment_request(
            user_id=user["id"], plan_id=plan_id,
            amount=plan_data["price_usdt"], tx_hash=tx_ref,
            method=method,
        )
        if not req_id:
            send(chat_id, "❌ فشل حفظ الطلب.")
            return
        method_label = PAYMENT_METHODS[method]["label"]
        send(chat_id,
             f"✅ *تم استلام طلبك* (#{req_id})\n"
             f"━━━━━━━━━━━━━━━━\n"
             f"💎 الباقة: {plan_data['name']}\n"
             f"💰 المبلغ: {plan_data['price_usdt']} USDT\n"
             f"📤 الطريقة: {method_label}\n"
             f"🔗 المرجع: `{tx_ref[:30]}...`\n\n"
             f"⏳ *في انتظار موافقة الأدمن*.\n"
             f"📞 للاستفسار: /support")
        inline = [[
            {"text": "✅ موافقة", "callback_data": f"approve_{req_id}"},
            {"text": "❌ رفض", "callback_data": f"reject_{req_id}"},
        ]]
        if method == "trc20":
            verify_hint = f"🔍 تحقق: https://tronscan.org/#/transaction/{tx_ref}"
        else:
            verify_hint = f"🔍 تحقق: https://mempool.space/tx/{tx_ref}"
        send(ADMIN_ID,
             f"🔔 *طلب دفع جديد* #{req_id}\n"
             f"━━━━━━━━━━━━━━━━\n"
             f"👤 المستخدم: `{chat_id}` (@{username or '-'})\n"
             f"💎 الباقة: {plan_data['name']} ({plan_data['price_usdt']} USDT)\n"
             f"📤 الطريقة: {method_label}\n"
             f"🔗 المرجع: `{tx_ref}`\n\n"
             f"{verify_hint}",
             inline=inline)
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")

# ================== الأوامر الأخرى ==================
def cmd_pending(chat_id):
    from db import client
    c = client()
    if not c:
        send(chat_id, "❌ قاعدة البيانات غير متصلة.")
        return
    try:
        res = c.table("payment_requests").select("*").eq("status", "pending").order("created_at", desc=False).limit(20).execute()
        rows = res.data or []
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")
        return
    if not rows:
        send(chat_id, "✅ لا توجد دفعات معلقة.")
        return
    inline = []
    lines = ["⏳ *الدفعات المعلقة:*", "━━━━━━━━━━━━━━━━"]
    for r in rows:
        method = r.get("method", "usdt_trc20")
        method_label = PAYMENT_METHODS.get(method, {}).get("label", method)
        lines.append(f"#{r['id']} | 👤 `{r['user_id']}` | 💰 {r['amount_usdt']} USDT | 📤 {method_label}")
        lines.append(f"  🔗 `{r['tx_hash'][:30]}...`")
        inline.append([
            {"text": f"✅ #{r['id']}", "callback_data": f"approve_{r['id']}"},
            {"text": f"❌ #{r['id']}", "callback_data": f"reject_{r['id']}"},
        ])
    send(chat_id, "\n".join(lines), inline=inline)

def cmd_approve(chat_id, raw):
    from db import approve_payment, client
    parts = raw.split()
    if len(parts) < 2 or not parts[1].isdigit():
        send(chat_id, "📝 الصيغة: `/approve رقم_الطلب`")
        return
    req_id = int(parts[1])
    ok = approve_payment(req_id, chat_id)
    if not ok:
        send(chat_id, f"⚠️ لم يتم العثور على الطلب #{req_id}.")
        return
    send(chat_id, f"✅ تم اعتماد الدفعة #{req_id}.")
    try:
        c = client()
        res = c.table("payment_requests").select("user_id").eq("id", req_id).execute()
        if res.data:
            uid = res.data[0]["user_id"]
            u = c.table("users").select("telegram_id").eq("id", uid).execute()
            if u.data:
                tg = u.data[0]["telegram_id"]
                send(tg, "🎉 *تم تفعيل اشتراكك في TD-K Premium!*\n/scan للبدء.")
    except Exception:
        pass

def cmd_reject(chat_id, raw):
    from db import client
    parts = raw.split()
    if len(parts) < 2 or not parts[1].isdigit():
        send(chat_id, "📝 الصيغة: `/reject رقم_الطلب`")
        return
    req_id = int(parts[1])
    c = client()
    if not c:
        return
    try:
        c.table("payment_requests").update({"status": "rejected", "reviewed_by": chat_id}).eq("id", req_id).execute()
        send(chat_id, f"✅ تم رفض الطلب #{req_id}.")
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")

def _get_data(symbol):
    from data_engine import get_all_timeframes
    try:
        return get_all_timeframes(symbol)
    except TypeError:
        return get_all_timeframes()

def run_scan(chat_id, symbol="XAUUSD"):
    dec = SYMBOLS.get(symbol, {"decimals": 2})["decimals"]
    send(chat_id, f"⏳ تحليل حي لـ {symbol}... (20–60 ثانية)")
    from consensus_engine import evaluate
    try:
        data, meta = _get_data(symbol)
        res = evaluate(data, meta, symbol=symbol)
        if not res.get("ok"):
            send(chat_id, f"❌ {res.get('error', 'بيانات غير كافية')}")
            return
        d = res["decision"]
        vs = res.get("validation_score", 0)
        vlabel = res.get("validation_label", "")
        title = {"buy": "🟢 إشارة شراء", "sell": "🔴 إشارة بيع", "wait": "⚪ انتظار"}[d]
        lp = res.get("live_price")
        lp_str = f"{lp:.{dec}f}" if lp else "غير متوفر"
        lines = [
            title, "━━━━━━━━━━━━━━━━",
            f"📊 الأصل: {symbol}",
            f"💵 السعر اللحظي: `{lp_str}`",
            f"🕐 {meta.get('live_time', '-')} ({meta.get('source', '-')})",
            f"📊 *التقييم الصارم: {vs:.0f}/100* — {vlabel}",
            f"🤝 الاتفاق: شراء {res['bull_weight']*100:.0f}% | بيع {res['bear_weight']*100:.0f}%",
            f"🕐 الجلسة: {meta.get('session', '-')}",
            "",
        ]
        if res.get("validation_breakdown"):
            lines.append("*تفصيل التقييم (100 نقطة):*")
            for c in res["validation_breakdown"]:
                lines.append(f"• {c['component']}: {c['score']:.1f}/{c['max']}")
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
                f"💵 الدخول: `{p['entry']:.{dec}f}`",
                f"🛑 الوقف: `{p['stop_loss']:.{dec}f}`",
                f"🎯 هدف 1: `{p['take_profit_1']:.{dec}f}`",
                f"🎯 هدف 2: `{p['take_profit_2']:.{dec}f}`",
                f"⚡ الرافعة: {p['leverage']}",
                f"📏 ATR: {p['atr']:.{dec}f}",
            ]
        else:
            reason = res.get("validation_reject") or res.get("reject", "انتظار")
            lines.append("")
            lines.append(f"⏳ السبب: {reason}")
        lines += ["━━━━━━━━━━━━━━━━",
                  "ℹ️ *هذا تقييم جودة تحليل — ليس احتمال ربح*",
                  "⚠️ تحليل آلي — ليست نصيحة مالية"]
        send(chat_id, "\n".join(lines))
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")

def cmd_scan_all(chat_id):
    send(chat_id, "⏳ جاري تحليل جميع الرموز...")
    for sym in list(SYMBOLS.keys()):
        run_scan(chat_id, sym)

def cmd_markets(chat_id):
    send(chat_id, "⏳ جلب حالة كل الرموز...")
    from consensus_engine import evaluate
    lines = ["📊 *حالة الرموز*", "━━━━━━━━━━━━━━━━"]
    for sym in list(SYMBOLS.keys()):
        try:
            data, meta = _get_data(sym)
            res = evaluate(data, meta, symbol=sym)
            if not res.get("ok"):
                lines.append(f"• *{sym}*: ❌ بيانات غير كافية")
                continue
            dec = int(res.get("decimals", 2))
            lp = res.get("live_price")
            lp_str = f"`{lp:.{dec}f}`" if lp else "غير متوفر"
            d = res["decision"]
            emoji = {"buy": "🟢", "sell": "🔴", "wait": "⚪"}[d]
            vs = res.get("validation_score", 0)
            txt = {"buy": "شراء", "sell": "بيع", "wait": "انتظار"}[d]
            lines.append(f"{emoji} *{sym}* {lp_str} — تقييم {vs:.0f}/100 ({txt})")
        except Exception:
            lines.append(f"• *{sym}*: ❌ خطأ")
    lines += ["━━━━━━━━━━━━━━━━", "ℹ️ لا إشارة إلا عند تقييم ≥ 70/100"]
    send(chat_id, "\n".join(lines))

# ================== المعالج الرئيسي ==================
def handle_command(text, chat_id, username=""):
    from db import (get_or_create_user, has_active_access, is_owner,
                    subscription_status, get_open_signals, get_stats)
    get_or_create_user(chat_id, username)
    raw = text.strip()
    norm = raw.lower().lstrip("/")
    admin = is_owner(chat_id) or str(chat_id) == str(ADMIN_ID)

    # ==== رسائل غير أوامر (TX أو دعم) ====
    if not raw.startswith("/"):
        pending = _get_pending(chat_id)
        if pending:
            _process_tx(chat_id, username, raw, pending)
            return
        if _is_awaiting_support(chat_id):
            _clear_awaiting_support(chat_id)
            send(chat_id, "✅ *شكراً لك*\nتم إرسال رسالتك للإدارة وسيتم الرد عليك قريباً.")
            send(ADMIN_ID, f"📞 *رسالة دعم جديدة*\n━━━━━━━━━━━━━━━━\n👤 من: `{chat_id}` (@{username or '-'})\n\n{raw}")
            return
        send(chat_id, "❓ أمر غير معروف. اضغط *القائمة*.")
        return

    # ==== إذا أرسل أمراً، ألغِ حالة الدعم المنتظرة ====
    if _is_awaiting_support(chat_id) and norm not in ("support", "cancel"):
        _clear_awaiting_support(chat_id)

    if norm in ["start", "help", "❓ مساعدة", "مساعدة"]:
        st = subscription_status(chat_id)
        t = st.get("type")
        if t == "owner":
            status = "👑 *مالك المنظومة*"
        elif t == "trial":
            status = f"🎁 تجربة مجانية — متبقٍ {st.get('days_left', 0)} يوم"
        elif t == "paid":
            status = f"💎 اشتراك نشط — متبقٍ {st.get('days_left', 0)} يوم"
        elif t == "expired":
            status = "⏳ انتهى اشتراكك — /subscribe"
        else:
            status = "🆕 جديد"
        welcome = (
            f"🥇 *TD-K Premium*\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"📊 {status}\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"*الأوامر:*\n"
            f"/scan — تحليل كل الرموز\n"
            f"/scan eurusd — تحليل رمز محدد\n"
            f"/markets — حالة كل الرموز\n"
            f"/news — الأخبار\n"
            f"/price — السعر\n"
            f"/subscribe — الاشتراك\n"
            f"/support — الدعم\n"
            f"/status — حالة الحساب"
        )
        send(chat_id, welcome, remove_keyboard=True)
        return

    if norm == "cancel":
        _clear_pending(chat_id)
        _clear_awaiting_support(chat_id)
        send(chat_id, "✅ تم إلغاء العملية.")
        return

    if norm == "status":
        st = subscription_status(chat_id)
        t = st.get("type", "unknown")
        if t == "owner":
            send(chat_id, "✅ *حسابك:* مالك المنظومة — صلاحيات كاملة دائمة")
        elif t == "trial":
            send(chat_id, f"🎁 *تجربة مجانية*\nمتبقٍ *{st.get('days_left', 0)}* يوم\n/Subscribe للاشتراك")
        elif t == "paid":
            send(chat_id, f"💎 *اشتراك نشط*\nمتبقٍ *{st.get('days_left', 0)}* يوم")
        elif t == "expired":
            send(chat_id, "⏳ *انتهت صلاحية حسابك*\n/Subscribe للتجديد")
        else:
            send(chat_id, "🆕 أرسل /start للتسجيل")
        return

    if norm == "subscribe":
        cmd_subscribe(chat_id)
        return

    if norm.startswith("paid"):
        cmd_paid_direct(chat_id, raw, username)
        return

    # ==== Support (متاح حتى بعد انتهاء الصلاحية) ====
    if norm == "support" or norm.startswith("support "):
        parts = raw.split(maxsplit=1)
        if len(parts) >= 2 and parts[1].strip():
            message = parts[1].strip()
            send(chat_id, "✅ *شكراً لك*\nتم إرسال رسالتك للإدارة وسيتم الرد عليك قريباً.")
            send(ADMIN_ID, f"📞 *رسالة دعم جديدة*\n━━━━━━━━━━━━━━━━\n👤 من: `{chat_id}` (@{username or '-'})\n\n{message}")
        else:
            _set_awaiting_support(chat_id)
            send(chat_id,
                 "📞 *الدعم الفني*\n"
                 "━━━━━━━━━━━━━━━━\n"
                 "اكتب رسالتك الآن (بدون /) وسيتم إرسالها للإدارة تلقائياً.\n\n"
                 "❌ للإلغاء: /cancel")
        return

    # ==== فحص الصلاحية للأوامر التحليلية ====
    if not admin and not has_active_access(chat_id):
        st = subscription_status(chat_id)
        if st.get("type") == "trial":
            send(chat_id, f"🎁 تجربتك متبقٍ {st.get('days_left', 0)} يوم")
            return
        send(chat_id, "⏳ *انتهت صلاحية حسابك*\n/Subscribe للتجديد")
        return

    if norm == "price":
        try:
            data, meta = _get_data("XAUUSD")
            lp = meta.get("live_price")
            if lp:
                send(chat_id, f"💵 *XAU/USD:* `{lp:.2f}`\n🕐 {meta.get('live_time', '-')}\n🌐 {meta.get('session', '-')}")
            else:
                send(chat_id, "⚠️ تعذر جلب السعر")
        except Exception as e:
            send(chat_id, f"❌ خطأ: {e}")
        return

    if norm == "news":
        send(chat_id, "⏳ جاري جلب الأخبار...")
        from news_engine import build_news_message
        send(chat_id, build_news_message())
        return

    if norm == "scan":
        parts = raw.split()
        if len(parts) >= 2:
            sym = parts[1].upper()
            if sym in SYMBOLS:
                run_scan(chat_id, sym)
            else:
                send(chat_id, f"⚠️ الرمز غير مدعوم. المتاح: {', '.join(SYMBOLS.keys())}")
        else:
            cmd_scan_all(chat_id)
        return

    if norm == "markets":
        cmd_markets(chat_id)
        return

    if norm in ("stats", "signals", "users", "pending", "approve", "reject", "broadcast"):
        if not admin:
            send(chat_id, "❌ هذا الأمر متاح للإدارة فقط.")
            return

    if norm == "signals":
        open_sigs = get_open_signals()
        if not open_sigs:
            send(chat_id, "⚪ لا توجد إشارات نشطة حالياً")
            return
        lines = ["🎯 *الإشارات النشطة:*", "━━━━━━━━━━━━━━━━"]
        for s in open_sigs:
            d = s["direction"]
            sym = s.get("symbol", "XAUUSD")
            lines.append(f"#{s['id']} | {sym} | {'🟢' if d == 'buy' else '🔴'} {d.upper()} | تقييم {float(s.get('confidence') or 0):.0f}")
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

    if norm == "users":
        try:
            from db import client
            c = client()
            res = c.table("users").select("*").order("created_at", desc=True).limit(50).execute()
            rows = res.data or []
            if not rows:
                send(chat_id, "👥 لا يوجد مستخدمون.")
                return
            lines = ["👥 *المستخدمون:*", "━━━━━━━━━━━━━━━━"]
            for u in rows:
                role = "👑" if u.get("is_owner") else "👤"
                lines.append(f"{role} `{u['telegram_id']}` | @{u.get('username') or '-'}")
            send(chat_id, "\n".join(lines))
        except Exception as e:
            send(chat_id, f"❌ {e}")
        return

    if norm == "pending":
        cmd_pending(chat_id)
        return

    if norm.startswith("approve"):
        cmd_approve(chat_id, raw)
        return

    if norm.startswith("reject"):
        cmd_reject(chat_id, raw)
        return

    if norm.startswith("broadcast "):
        msg_text = raw.split(" ", 1)[1]
        try:
            from db import client
            c = client()
            res = c.table("users").select("telegram_id").execute()
            sent = 0
            for u in (res.data or []):
                send(u["telegram_id"], f"📢 *رسالة من الإدارة:*\n{msg_text}")
                sent += 1
            send(chat_id, f"✅ أُرسلت إلى {sent} مستخدم.")
        except Exception as e:
            send(chat_id, f"❌ {e}")
        return

    send(chat_id, "❓ أمر غير معروف. اضغط *القائمة*.")

def handle_callback(cb):
    answer_callback(cb.get("id"))
    data = cb.get("data", "")
    chat_id = cb.get("message", {}).get("chat", {}).get("id")
    if not chat_id:
        return

    # === تدفق الدفع التفاعلي (متاح للجميع) ===
    if data == "sub_back":
        cmd_subscribe(chat_id)
        return
    if data.startswith("sp_"):
        try:
            plan_id = int(data.replace("sp_", ""))
            show_methods(chat_id, plan_id)
        except Exception:
            pass
        return
    if data.startswith("sm_"):
        try:
            parts = data.replace("sm_", "").split("_")
            plan_id = int(parts[0])
            method = parts[1]
            show_address(chat_id, plan_id, method)
        except Exception:
            pass
        return
    if data.startswith("sc_"):
        try:
            parts = data.replace("sc_", "").split("_")
            plan_id = int(parts[0])
            method = parts[1]
            prompt_tx(chat_id, plan_id, method)
        except Exception:
            pass
        return

    # === أوامر الأدمن (approve/reject) ===
    from db import is_owner, approve_payment, client
    admin = is_owner(chat_id) or str(chat_id) == str(ADMIN_ID)
    if not admin:
        return
    if data.startswith("approve_"):
        req_id = int(data.replace("approve_", ""))
        ok = approve_payment(req_id, chat_id)
        if ok:
            send(chat_id, f"✅ تم اعتماد الدفعة #{req_id}.")
            try:
                c = client()
                res = c.table("payment_requests").select("user_id").eq("id", req_id).execute()
                if res.data:
                    uid = res.data[0]["user_id"]
                    u = c.table("users").select("telegram_id").eq("id", uid).execute()
                    if u.data:
                        send(u.data[0]["telegram_id"], "🎉 *تم تفعيل اشتراكك!*\n/scan للبدء.")
            except Exception:
                pass
        else:
            send(chat_id, f"⚠️ فشل #{req_id}")
    elif data.startswith("reject_"):
        req_id = int(data.replace("reject_", ""))
        try:
            c = client()
            c.table("payment_requests").update({"status": "rejected", "reviewed_by": chat_id}).eq("id", req_id).execute()
            send(chat_id, f"✅ تم رفض الطلب #{req_id}.")
        except Exception as e:
            send(chat_id, f"❌ {e}")

def listen():
    print("BOT START | ADMIN:", ADMIN_ID)
    print("Active methods:", _active_methods())
    print("Symbols:", list(SYMBOLS.keys()))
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
        except Exception:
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
                handle_callback(cb)
        time.sleep(0.5)

if __name__ == "__main__":
    listen()
