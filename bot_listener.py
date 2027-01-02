# bot_listener.py — أوامر البوت والدفع ولوحة الإدارة
import json
import threading
import time
import requests
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import admin_panel
import roles
from config import TELEGRAM_BOT_TOKEN, USDT_TRC20, BTC_ADDRESS, OWNER_PIN

try:
    from config import SYMBOLS
except ImportError:
    SYMBOLS = {"XAUUSD": {"yf": "GC=F", "kind": "gold", "decimals": 2}}

TZ_ALG = timezone(timedelta(hours=1))
MAX_RUN_SECONDS = 5 * 3600 + 1500
PENDING_TTL_MIN = 30
# متاحة للمالك والمشرفين
STAFF_COMMANDS = ("subscribers", "stats", "signals", "users", "pending", "approve", "reject")
# للمالك وحده
OWNER_COMMANDS = ("broadcast", "grant", "revoke", "addadmin", "removeadmin", "admins", "setowner", "setbackup")

PAYMENT_METHODS = {
    "trc20": {"label": "USDT (TRC20)", "emoji": "💵", "address": lambda: USDT_TRC20},
    "btc":   {"label": "Bitcoin (BTC)", "emoji": "₿",  "address": lambda: BTC_ADDRESS},
}

_local = threading.local()
# خيط واحد للأوامر البطيئة حتى لا توقف استقبال الأزرار
_slow_pool = ThreadPoolExecutor(max_workers=1)

def now_alg():
    return datetime.now(TZ_ALG)

def _http():
    """جلسة لكل خيط لإعادة استخدام الاتصال بتيليغرام."""
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
    return _local.session

def _run_slow(chat_id, func, *args):
    def job():
        try:
            func(*args)
        except Exception as e:
            print("slow command error:", e)
            send(chat_id, "❌ تعذر تنفيذ الأمر، حاول بعد قليل.", md=False)
    _slow_pool.submit(job)

def _api(method, payload):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    try:
        r = _http().post(url, json=payload, timeout=20)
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
    _api("setChatMenuButton", {"menu_button": {"type": "commands"}})
    setup_staff_menus()

def setup_staff_menus():
    """أوامر تيليجرام الخاصة بالإدارة، بأوصاف عربية."""
    base = [
        ("start", "🏠 البداية"),
        ("subscribe", "👥 المشتركون والمدة المتبقية"), ("pending", "⏳ دفعات معلقة"),
        ("users", "🧾 المستخدمون"), ("scan", "🔍 تحليل السوق"), ("markets", "📊 حالة الرموز"),
        ("signals", "🎯 الإشارات"), ("stats", "📊 الإحصائيات"), ("news", "📰 الأخبار"),
        ("price", "💵 السعر الحالي"), ("status", "⚙️ حالة الحساب"), ("help", "❓ المساعدة"),
    ]
    extra = [
        ("login", "🔓 فتح لوحة الإدارة"), ("logout", "🔒 قفل اللوحة"), ("grant", "🎁 منح أيام"),
        ("revoke", "⛔ سحب اشتراك"), ("admins", "🛡 المشرفون"),
        ("addadmin", "➕ تعيين مشرف"), ("removeadmin", "➖ إزالة مشرف"),
        ("setbackup", "🛟 تعيين مالك احتياطي"), ("setowner", "👑 نقل الملكية"),
        ("broadcast", "📢 إذاعة"),
    ]
    menus = [(uid, base) for uid in roles.staff()]
    try:
        menus.append((roles.owner_id(), base + extra))
    except Exception as e:
        print("owner menu:", e)
    for uid, items in menus:
        if str(uid).isdigit():
            _api("setMyCommands", {
                "commands": [{"command": c, "description": d} for c, d in items],
                "scope": {"type": "chat", "chat_id": int(uid)}})

def reset_menu(uid):
    if str(uid).isdigit():
        _api("deleteMyCommands", {"scope": {"type": "chat", "chat_id": int(uid)}})

def delete_message(chat_id, message_id):
    """حذف الرسالة التي تحتوي كلمة سر من المحادثة."""
    if message_id:
        _api("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

def notify_staff(text, inline=None):
    targets = set(roles.staff())
    try:
        targets.add(roles.owner_id())
    except Exception as e:
        print("notify_staff:", e)
    for uid in targets:
        if uid:
            send(uid, text, inline=inline)

def send(chat_id, text, remove_keyboard=False, inline=None, md=True):
    payload = {"chat_id": chat_id, "text": text}
    if md:
        payload["parse_mode"] = "Markdown"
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
        notify_staff(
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
        notify_staff(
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

def _approve(chat_id, req_id):
    from db import approve_payment, client
    if not approve_payment(req_id, chat_id):
        send(chat_id, f"⚠️ فشل اعتماد #{req_id} (غير موجود أو عولج سابقاً).")
        return
    send(chat_id, f"✅ تم اعتماد الدفعة #{req_id}.")
    try:
        c = client()
        res = c.table("payment_requests").select("user_id").eq("id", req_id).execute()
        if res.data:
            uid = res.data[0]["user_id"]
            u = c.table("users").select("telegram_id").eq("id", uid).execute()
            if u.data:
                send(u.data[0]["telegram_id"], "🎉 *تم تفعيل اشتراكك في TD-K Premium!*\n/scan للبدء.")
    except Exception:
        pass

def _reject(chat_id, req_id):
    from db import client
    c = client()
    if not c:
        send(chat_id, "❌ قاعدة البيانات غير متصلة.")
        return
    try:
        # يرفض الدفعات المعلقة فقط
        res = (c.table("payment_requests").update({"status": "rejected"})
               .eq("id", req_id).eq("status", "pending").execute())
        if res.data:
            send(chat_id, f"✅ تم رفض الطلب #{req_id}.")
        else:
            send(chat_id, f"⚠️ الطلب #{req_id} غير موجود أو عولج سابقاً.")
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")

def cmd_approve(chat_id, raw):
    parts = raw.split()
    if len(parts) < 2 or not parts[1].isdigit():
        send(chat_id, "📝 الصيغة: `/approve رقم_الطلب`")
        return
    _approve(chat_id, int(parts[1]))

def cmd_reject(chat_id, raw):
    parts = raw.split()
    if len(parts) < 2 or not parts[1].isdigit():
        send(chat_id, "📝 الصيغة: `/reject رقم_الطلب`")
        return
    _reject(chat_id, int(parts[1]))

def _get_data(symbol):
    from data_engine import get_all_timeframes
    try:
        return get_all_timeframes(symbol)
    except TypeError:
        return get_all_timeframes()

def cmd_price(chat_id, symbol="XAUUSD"):
    if symbol not in SYMBOLS:
        send(chat_id, f"⚠️ الرمز غير مدعوم. المتاح: {', '.join(SYMBOLS.keys())}")
        return
    try:
        data, meta = _get_data(symbol)
        lp = meta.get("live_price")
        if not lp:
            send(chat_id, "⚠️ تعذر جلب السعر")
            return
        dec = int(SYMBOLS[symbol].get("decimals", 2))
        send(chat_id,
             f"💵 *{symbol}:* `{lp:.{dec}f}`\n"
             f"🕐 {meta.get('live_time', '-')}\n"
             f"🌐 {meta.get('session', '-')}")
    except Exception as e:
        send(chat_id, f"❌ خطأ: {e}")

def run_scan(chat_id, symbol="XAUUSD"):
    dec = SYMBOLS.get(symbol, {"decimals": 2})["decimals"]
    send(chat_id, f"⏳ تحليل حي لـ {symbol}... (20–60 ثانية)")
    from gate import evaluate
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
    from gate import evaluate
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
        except Exception as e:
            print("markets error:", sym, e)
            lines.append(f"• *{sym}*: ❌ خطأ")
    lines += ["━━━━━━━━━━━━━━━━", "ℹ️ لا إشارة إلا عند تقييم ≥ 70/100"]
    send(chat_id, "\n".join(lines))

def cmd_news(chat_id):
    send(chat_id, "⏳ جاري جلب الأخبار...")
    from news_engine import build_news_message
    send(chat_id, build_news_message())

# ================== المعالج الرئيسي ==================
def handle_security(cmd, words, raw, chat_id, message_id):
    """أوامر القفل والاسترجاع. تعيد True إذا عالجت الأمر."""
    if cmd not in ("login", "logout", "recover"):
        return False
    secret = raw.split(maxsplit=1)[1].strip() if len(words) > 1 else ""
    if secret:
        delete_message(chat_id, message_id)
    if cmd == "recover":
        state, old_id = roles.recover(chat_id, secret)
        if state == "ok":
            reset_menu(old_id)
            setup_staff_menus()
            if old_id and old_id != str(chat_id):
                send(old_id, "⚠️ تم نقل ملكية البوت من هذا الحساب.", md=False)
            send(chat_id, "👑 أنت الآن مالك المنظومة.\nغيّر RECOVERY_CODE و OWNER_PIN و ADMIN_ID في GitHub.", md=False)
        else:
            send(chat_id, "❌ تعذر التنفيذ." if state == "wrong" else "⛔ محاولات كثيرة، عد بعد ساعة.")
        return True
    if not roles.is_owner(chat_id):
        send(chat_id, "❌ هذا الأمر متاح للمالك فقط.")
    elif cmd == "logout":
        roles.logout(chat_id)
        send(chat_id, "🔒 تم قفل لوحة الإدارة.")
    elif not OWNER_PIN:
        send(chat_id, "⚠️ أضف OWNER_PIN في GitHub Secrets لتفعيل القفل.", md=False)
    else:
        state = roles.login(chat_id, secret)
        send(chat_id, {"ok": f"🔓 تم فتح اللوحة لمدة {roles.SESSION_HOURS} ساعة.",
                       "wrong": "❌ كلمة السر خاطئة.\nالصيغة: /login كلمة_السر",
                       "blocked": "⛔ محاولات كثيرة، عد بعد ساعة."}[state], md=False)
    return True

def staff_gate(chat_id, owner_only=False):
    """يتحقق من الصلاحية والقفل، ويرسل سبب الرفض."""
    owner = roles.is_owner(chat_id)
    if not owner and (owner_only or not roles.is_staff(chat_id)):
        send(chat_id, "❌ هذا الأمر متاح للإدارة فقط.")
        return False
    if owner and not OWNER_PIN:
        send(chat_id, "🔒 لوحة المالك معطلة حتى تعيين OWNER_PIN في إعدادات الأسرار.", md=False)
        return False
    if owner and not roles.is_unlocked(chat_id):
        send(chat_id, "🔒 اللوحة مقفلة. أرسل: /login كلمة_السر", md=False)
        return False
    return True

def handle_command(text, chat_id, username="", message_id=None, chat_type="private"):
    from db import (get_or_create_user, has_active_access,
                    subscription_status, get_open_signals, get_stats)
    get_or_create_user(chat_id, username)
    raw = text.strip()
    norm = raw.lower().lstrip("/")
    words = norm.split()
    cmd = words[0].split("@")[0] if words else ""  # الأمر دون ما بعده
    private = chat_type == "private"
    if private and handle_security(cmd, words, raw, chat_id, message_id):
        return
    admin = private and (roles.is_owner(chat_id) or roles.is_staff(chat_id))

    # ==== رسائل غير أوامر (TX أو دعم) ====
    if not raw.startswith("/"):
        pending = _get_pending(chat_id)
        if pending:
            _process_tx(chat_id, username, raw, pending)
            return
        if _is_awaiting_support(chat_id):
            _clear_awaiting_support(chat_id)
            send(chat_id, "✅ *شكراً لك*\nتم إرسال رسالتك للإدارة وسيتم الرد عليك قريباً.")
            notify_staff(f"📞 *رسالة دعم جديدة*\n━━━━━━━━━━━━━━━━\n👤 من: `{chat_id}` (@{username or '-'})\n\n{raw}")
            return
        send(chat_id, "❓ أمر غير معروف. اضغط *القائمة*.")
        return

    # ==== إذا أرسل أمراً، ألغِ حالة الدعم المنتظرة ====
    if _is_awaiting_support(chat_id) and cmd not in ("support", "cancel"):
        _clear_awaiting_support(chat_id)

    if cmd in ("start", "help", "مساعدة"):
        st = subscription_status(chat_id)
        t = st.get("type")
        if not admin and t in ("paid", "trial", "expired"):
            from notifier import sync_chat_commands
            sync_chat_commands(chat_id, t)
        if t == "owner":
            status = "👑 *مالك المنظومة*"
        elif t == "backup":
            status = "🛟 *مالك احتياطي* — صلاحية الاسترداد فقط"
        elif t == "staff":
            status = "🛡 *مشرف*"
        elif t == "trial":
            status = f"🎁 تجربة مجانية — متبقٍ {st.get('days_left', 0)} يوم"
        elif t == "paid":
            status = f"💎 اشتراك نشط — متبقٍ {st.get('days_left', 0)} يوم"
        elif t == "expired":
            status = "⏳ انتهى اشتراكك — /subscribe"
        else:
            status = "🆕 جديد"
        if t == "expired" and not admin:
            welcome = (
                f"🥇 *TD-K Premium*\n"
                f"━━━━━━━━━━━━━━━━\n"
                f"📊 {status}\n"
                f"━━━━━━━━━━━━━━━━\n"
                "💎 لتجديد الوصول وإتمام الدفع، اضغط الأمر أدناه:\n"
                "/subscribe"
            )
            send(chat_id, welcome, remove_keyboard=True)
            return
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
            f"/price eurusd — سعر رمز محدد\n"
            f"/subscribe — {'المشتركون' if admin else 'الاشتراك'}\n"
            f"/support — الدعم\n"
            f"/status — حالة الحساب"
        )
        send(chat_id, welcome, remove_keyboard=True)
        return

    if cmd == "cancel":
        _clear_pending(chat_id)
        _clear_awaiting_support(chat_id)
        send(chat_id, "✅ تم إلغاء العملية.")
        return

    if cmd == "status":
        st = subscription_status(chat_id)
        t = st.get("type", "unknown")
        until = f"\nينتهي: {st['ends_at'].astimezone(TZ_ALG):%Y-%m-%d}" if st.get("ends_at") else ""
        if t == "owner":
            send(chat_id, "✅ *حسابك:* مالك المنظومة — صلاحيات كاملة دائمة")
        elif t == "backup":
            send(chat_id, "🛟 *حسابك:* مالك احتياطي — استخدم /recover مع رمز الاسترداد فقط عند فقدان وصول المالك الرئيسي.")
        elif t == "staff":
            send(chat_id, "🛡 *حسابك:* مشرف")
        elif t == "trial":
            send(chat_id, f"🎁 *تجربة مجانية*\nمتبقٍ *{st['days_left']}* يوم{until}\n/subscribe للاشتراك")
        elif t == "paid":
            send(chat_id, f"💎 *اشتراك نشط*\nمتبقٍ *{st['days_left']}* يوم{until}")
        elif t == "expired":
            send(chat_id, "⏳ *انتهت صلاحية حسابك*\n/subscribe للتجديد")
        elif t == "new":
            send(chat_id, "🆕 أرسل /start للتسجيل")
        else:
            send(chat_id, "⚠️ تعذر قراءة حالة الحساب، حاول بعد قليل.")
        return

    # المالك والمشرف: زر الاشتراك يعرض المشتركين بدل الباقات
    if cmd == "subscribe" and admin:
        cmd = "subscribers"

    if cmd == "subscribe":
        cmd_subscribe(chat_id)
        return

    if cmd == "paid":
        cmd_paid_direct(chat_id, raw, username)
        return

    # ==== Support (متاح حتى بعد انتهاء الصلاحية) ====
    if cmd == "support":
        parts = raw.split(maxsplit=1)
        if len(parts) >= 2 and parts[1].strip():
            message = parts[1].strip()
            send(chat_id, "✅ *شكراً لك*\nتم إرسال رسالتك للإدارة وسيتم الرد عليك قريباً.")
            notify_staff(f"📞 *رسالة دعم جديدة*\n━━━━━━━━━━━━━━━━\n👤 من: `{chat_id}` (@{username or '-'})\n\n{message}")
        else:
            _set_awaiting_support(chat_id)
            send(chat_id,
                 "📞 *الدعم الفني*\n"
                 "━━━━━━━━━━━━━━━━\n"
                 "اكتب رسالتك الآن (بدون /) وسيتم إرسالها للإدارة تلقائياً.\n\n"
                 "❌ للإلغاء: /cancel")
        return

    # ==== أوامر الإدارة ====
    if cmd in STAFF_COMMANDS or cmd in OWNER_COMMANDS:
        if not private:
            send(chat_id, "❌ أوامر الإدارة تعمل في المحادثة الخاصة فقط.")
            return
        if not staff_gate(chat_id, owner_only=cmd in OWNER_COMMANDS):
            return
        args = raw.split()  # تحفظ حالة أحرف @username
        if admin_panel.handle(cmd, args, chat_id, send):
            if cmd in ("addadmin", "removeadmin", "setowner", "setbackup"):
                for uid in args[1:2]:
                    if not roles.is_staff(uid) and not roles.is_owner(uid):
                        reset_menu(uid)
                if cmd == "setowner" and not roles.is_owner(chat_id):
                    reset_menu(chat_id)
                setup_staff_menus()
            return

    # ==== إلغاء إشارة من المالك/المشرف ====
    if cmd == "cancel_signal":
        if not admin:
            send(chat_id, "⛔ هذا الأمر متاح للمالك أو المشرف فقط.")
            return
        parts = raw.split()
        if len(parts) >= 2 and parts[1].isdigit():
            from tracker import cancel_signal
            ok = cancel_signal(parts[1], "operator cancelled from bot")
            send(chat_id, "✅ تم إلغاء الإشارة وإشعار المتابع." if ok
                 else "⚠️ لم أجد إشارة مفتوحة بهذا المعرف.")
        else:
            send(chat_id, "📝 الصيغة: /cancel_signal <معرف_الإشارة>", md=False)
        return

    # ==== فحص الصلاحية للأوامر التحليلية ====
    if not admin and not has_active_access(chat_id):
        send(chat_id, "⏳ *انتهت صلاحية حسابك*\n/subscribe للتجديد")
        return

    if cmd == "price":
        _run_slow(chat_id, cmd_price, chat_id, words[1].upper() if len(words) >= 2 else "XAUUSD")
        return

    if cmd == "news":
        _run_slow(chat_id, cmd_news, chat_id)
        return

    if cmd == "scan":
        if len(words) >= 2:
            sym = words[1].upper()
            if sym in SYMBOLS:
                _run_slow(chat_id, run_scan, chat_id, sym)
            else:
                send(chat_id, f"⚠️ الرمز غير مدعوم. المتاح: {', '.join(SYMBOLS.keys())}")
        else:
            _run_slow(chat_id, cmd_scan_all, chat_id)
        return

    if cmd == "markets":
        _run_slow(chat_id, cmd_markets, chat_id)
        return

    if cmd == "signals":
        open_sigs = get_open_signals()
        if not open_sigs:
            send(chat_id, "⚪ لا توجد إشارات نشطة حالياً")
            return
        lines = ["🎯 *الإشارات النشطة:*", "━━━━━━━━━━━━━━━━"]
        for s in open_sigs:
            d = s["direction"]
            sym = s.get("symbol", "XAUUSD")
            dec = int(SYMBOLS.get(sym, {}).get("decimals", 2))
            lines.append(f"#{s['id']} | {sym} | {'🟢' if d == 'buy' else '🔴'} {d.upper()} | تقييم {float(s.get('confidence') or 0):.0f}")
            lines.append(f"  💵 {float(s['entry']):.{dec}f} | 🛑 {float(s['stop_loss']):.{dec}f}")
            lines.append(f"  🎯 {float(s['take_profit_1']):.{dec}f} / {float(s['take_profit_2']):.{dec}f}")
            lines.append(f"  الحالة: `{s['state']}`")
        send(chat_id, "\n".join(lines))
        return

    if cmd == "stats":
        st = get_stats()
        send(chat_id,
             f"📊 *إحصائيات المنظومة:*\n"
             f"━━━━━━━━━━━━━━━━\n"
             f"📈 إجمالي الإشارات المغلقة: {st['total']}\n"
             f"🏆 رابحة: {st['wins']} | 🛑 خاسرة: {st['losses']} | ⏳ منتهية: {st['expired']}\n"
             f"📈 نسبة النجاح: *{st['win_rate']}%*\n"
             f"💰 متوسط الحركة: {st['avg_pnl']:+.2f}%")
        return

    if cmd == "pending":
        cmd_pending(chat_id)
        return

    if cmd == "approve":
        cmd_approve(chat_id, raw)
        return

    if cmd == "reject":
        cmd_reject(chat_id, raw)
        return

    if cmd == "broadcast":
        parts = raw.split(maxsplit=1)
        if len(parts) < 2:
            send(chat_id, "📝 الصيغة: `/broadcast الرسالة`")
            return
        try:
            from db import client
            c = client()
            res = c.table("users").select("telegram_id").execute()
            sent = 0
            for u in (res.data or []):
                send(u["telegram_id"], f"📢 *رسالة من الإدارة:*\n{parts[1]}")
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

    if data.startswith(("u_", "up_", "ua_", "uaconfirm_")):
        if cb.get("from", {}).get("id") != chat_id or not staff_gate(chat_id):
            return
        if data.startswith("up_"):
            try:
                admin_panel.user_list(chat_id, send, page=int(data[3:]))
            except ValueError:
                send(chat_id, "⚠️ تعذر فتح صفحة المستخدمين.", md=False)
            return
        if data.startswith("u_"):
            admin_panel.user_details(chat_id, data[2:], send)
            return

        parts = data.split("_")
        if data.startswith("uaconfirm_"):
            target = parts[-1]
            action = "ownertransfer"
        else:
            action, target = parts[1], parts[-1]
        if not target.isdigit():
            send(chat_id, "⚠️ رقم المستخدم غير صالح.", md=False)
            return
        if not staff_gate(chat_id, owner_only=True):
            return
        user = admin_panel.db.find_user(target)
        if not user:
            send(chat_id, "⚠️ المستخدم غير موجود.", md=False)
            return
        target = str(user["telegram_id"])
        if roles.is_owner(target):
            send(chat_id, "⚠️ هذا المستخدم هو المالك الحالي.", md=False)
            return
        if action in ("g30", "g90"):
            days = int(action[1:])
            ends = admin_panel.db.add_subscription(user["id"], days)
            send(chat_id, f"✅ مُنح المستخدم {days} يومًا حتى {admin_panel._date(ends)}.", md=False)
            send(target, f"🎁 مُنح حسابك اشتراكًا لمدة {days} يومًا، حتى {admin_panel._date(ends)}.", md=False)
        elif action == "revoke":
            admin_panel.db.revoke_access(user["id"])
            send(chat_id, "⛔ سُحب الاشتراك.", md=False)
            send(target, "⛔ انتهى اشتراكك بعد سحبه من الإدارة.", md=False)
        elif action == "staffon":
            roles.set_staff(target, True)
            setup_staff_menus()
            send(chat_id, "✅ تم تعيين المستخدم مشرفًا. أرسل له /start لتحديث قائمة أوامره.", md=False)
            send(target, "🛡 عُيّنت مشرفًا. أرسل /start لعرض أوامر الإدارة المتاحة لك.", md=False)
        elif action == "staffoff":
            roles.set_staff(target, False)
            reset_menu(target)
            send(chat_id, "✅ أزيلت صلاحية الإشراف.", md=False)
            send(target, "ℹ️ أُزيلت صلاحية الإشراف عن حسابك.", md=False)
        elif action == "backup":
            roles.set_backup_owner(target)
            send(chat_id, "✅ تم تعيينه مالكًا احتياطيًا.", md=False)
            send(target, "🛟 عُيّنت مالكًا احتياطيًا. استخدم /recover فقط مع رمز الاسترداد عند فقدان وصول المالك.", md=False)
        elif action == "ownerconfirm":
            confirm = [[{"text": "✅ تأكيد نقل الملكية", "callback_data": f"uaconfirm_{target}"}],
                       [{"text": "❌ إلغاء", "callback_data": f"u_{target}"}]]
            send(chat_id, f"⚠️ نقل الملكية إلى {target} سيلغي صلاحية المالك الحالي. هل تؤكد؟",
                 inline=confirm, md=False)
        elif action == "ownertransfer":
            old_owner = roles.transfer(target)
            setup_staff_menus()
            reset_menu(old_owner)
            send(chat_id, f"✅ نُقلت الملكية إلى {target}. أرسل للحساب الجديد /login ثم PIN.", md=False)
            send(target, "👑 أصبحت المالك الرئيسي. أرسل /start ثم /login مع PIN المالك.", md=False)
        else:
            send(chat_id, "⚠️ الإجراء غير معروف.", md=False)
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
            show_address(chat_id, int(parts[0]), parts[1])
        except Exception:
            pass
        return
    if data.startswith("sc_"):
        try:
            parts = data.replace("sc_", "").split("_")
            prompt_tx(chat_id, int(parts[0]), parts[1])
        except Exception:
            pass
        return

    # === أوامر الأدمن (approve/reject) ===
    if not data.startswith(("approve_", "reject_")):
        return
    # المرسل الحقيقي للضغطة يجب أن يكون صاحب المحادثة نفسها
    if cb.get("from", {}).get("id") != chat_id or not staff_gate(chat_id):
        return
    if data.startswith("approve_"):
        _approve(chat_id, int(data.replace("approve_", "")))
    elif data.startswith("reject_"):
        _reject(chat_id, int(data.replace("reject_", "")))

def listen():
    print("BOT START | PIN:", "on" if OWNER_PIN else "off")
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
            r = _http().get(url, params=params, timeout=15)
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
                    handle_command(text, chat_id, username, msg.get("message_id"),
                                   msg.get("chat", {}).get("type", "private"))
                except Exception as e:
                    print("command error:", e)
            cb = upd.get("callback_query", {})
            if cb:
                try:
                    handle_callback(cb)
                except Exception as e:
                    print("callback error:", e)
    # تأكيد آخر التحديثات حتى لا تُنفذ مرتين بعد إعادة التشغيل
    if last_id:
        _api("getUpdates", {"offset": last_id + 1, "timeout": 0})

if __name__ == "__main__":
    listen()
