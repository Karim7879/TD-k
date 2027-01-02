# notifier.py — إشعارات مع التفصيل الكامل (100 نقطة)
import requests
import json
from datetime import datetime, timezone, timedelta
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

try:
    from config import SYMBOLS
except ImportError:
    SYMBOLS = {}

try:
    from config import SIGNAL_EXPIRY_HOURS
except ImportError:
    SIGNAL_EXPIRY_HOURS = 48

TZ = timezone(timedelta(hours=1))
USER_COMMANDS = [
    {"command": "start", "description": "🚀 بدء"},
    {"command": "scan", "description": "🔍 تحليل السوق"},
    {"command": "markets", "description": "📊 حالة الرموز"},
    {"command": "news", "description": "📰 أخبار الفوركس"},
    {"command": "price", "description": "💵 السعر الحالي"},
    {"command": "status", "description": "⚙️ حالة الحساب"},
    {"command": "subscribe", "description": "💎 الاشتراك والدفع"},
    {"command": "support", "description": "📞 الدعم الفني"},
    {"command": "help", "description": "❓ المساعدة"},
]
EXPIRED_COMMANDS = [
    {"command": "subscribe", "description": "💎 تجديد الاشتراك والدفع"},
]

def _now():
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M")

def _fmt(symbol, value, decimals=None):
    if decimals is None:
        decimals = int(SYMBOLS.get(symbol, {}).get("decimals", 2))
    return f"{value:.{decimals}f}"

def send(text, chat_id=None):
    if not TELEGRAM_BOT_TOKEN:
        return False, "no token"
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    if chat_id is not None:
        targets = [str(chat_id)]
    else:
        targets = {str(TELEGRAM_CHAT_ID)} if TELEGRAM_CHAT_ID else set()
        try:
            import db
            from roles import owner_id, staff

            for user in db.list_users_with_access(limit=1000):
                if user["access_type"] in ("paid", "trial"):
                    targets.add(str(user["telegram_id"]))
            owner = owner_id()
            if owner:
                targets.add(str(owner))
            targets.update(str(uid) for uid in staff())
        except Exception as e:
            print("notification recipients lookup failed:", e)
        targets = sorted(targets)
    if not targets:
        return False, "no recipients"

    delivered = 0
    failures = []
    for target in targets:
        try:
            payload = {"chat_id": target, "text": text, "parse_mode": "Markdown"}
            response = requests.post(url, json=payload, timeout=15)
            if response.status_code != 200:
                payload.pop("parse_mode")
                response = requests.post(url, json=payload, timeout=15)
            if response.status_code == 200:
                delivered += 1
            else:
                failures.append(f"{target}: HTTP {response.status_code}")
        except Exception as e:
            failures.append(f"{target}: {e}")
    if failures:
        print("Telegram notification delivery failures:", "; ".join(failures))
    if delivered:
        return True, f"delivered {delivered}/{len(targets)}"
    return False, "; ".join(failures) or "delivery failed"


def check_telegram():
    """فحص صحة البوت (getMe) بدون إرسال أي رسالة."""
    if not TELEGRAM_BOT_TOKEN:
        return False, "no token"
    try:
        response = requests.get(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getMe", timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get("ok"):
                return True, data.get("result", {}).get("username", "bot")
            return False, str(data.get("description", "api error"))[:200]
        return False, f"HTTP {response.status_code}"
    except Exception as e:
        return False, type(e).__name__


def _set_chat_commands(chat_id, commands):
    if not TELEGRAM_BOT_TOKEN:
        return False
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/setMyCommands",
            json={
                "commands": commands,
                "scope": {"type": "chat", "chat_id": int(chat_id)},
            },
            timeout=15,
        )
        result = response.json()
        if response.status_code != 200 or not result.get("ok"):
            print(f"Telegram setMyCommands failed for {chat_id}: {result}")
            return False
        return True
    except Exception as e:
        print(f"Telegram setMyCommands error for {chat_id}: {e}")
        return False


def sync_chat_commands(chat_id, access_type):
    """Set per-chat commands for regular users; staff menus are managed by bot_listener."""
    if access_type not in ("paid", "trial", "expired"):
        return False
    commands = EXPIRED_COMMANDS if access_type == "expired" else USER_COMMANDS
    return _set_chat_commands(chat_id, commands)


def sync_user_command_menus():
    """Refresh command menus when users enter or leave their trial/paid access."""
    import db
    from roles import backup_owner_id, owner_id, staff

    users = db.list_users_with_access(limit=1000)
    states = {}
    ordinary = {}
    owner = owner_id()
    backup = backup_owner_id()
    staff_ids = set(staff())
    for user in users:
        uid = str(user["telegram_id"])
        if uid in (owner, backup) or uid in staff_ids:
            continue
        state = user["access_type"]
        if state in ("paid", "trial", "expired"):
            ordinary[uid] = state
            states[uid] = state

    previous_raw = db.get_meta("user_command_states")
    try:
        previous = json.loads(previous_raw) if previous_raw else {}
    except (TypeError, ValueError):
        previous = {}
    changed = False
    for uid, state in ordinary.items():
        if previous.get(uid) != state and sync_chat_commands(uid, state):
            previous[uid] = state
            changed = True
    if changed:
        db.set_meta("user_command_states", json.dumps(previous, sort_keys=True))
    return changed

def _engines_brief(engines, direction):
    if not engines:
        return "إجماع محركات"
    names = {"trend": "الاتجاه", "momentum": "الزخم", "smc": "SMC",
             "ml": "ML", "news": "الأخبار", "macro": "الماكرو"}
    agreed = [names.get(e["key"], e["key"]) for e in engines if e.get("stance") == direction]
    if not agreed:
        return f"لا اتفاق كافٍ من {len(engines)} محركات"
    return f"يؤيد الإشارة {len(agreed)}/{len(engines)}: {' + '.join(agreed[:4])}"

def format_signal_open(direction, symbol, entry, sl, tp1, tp2, engines, confidence,
                       session=None, regime=None, decimals=None, breakdown=None, label=None):
    if direction not in ("buy", "sell"):
        return None
    header = "🟢 TD-K —" if direction == "buy" else "🔴 TD-K —"
    label_txt = "BUY" if direction == "buy" else "SELL"
    extra = ""
    if session:
        extra = f"\n🕐 الجلسة: {session}"
    if regime:
        extra += f" | {regime}"
    base = f"""{header}

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label_txt}
💵 سعر الدخول: {_fmt(symbol, entry, decimals)}
🛑 وقف الخسارة: {_fmt(symbol, sl, decimals)}
🎯 الهدف الأول: {_fmt(symbol, tp1, decimals)}
🎯 الهدف الثاني: {_fmt(symbol, tp2, decimals)}

🤖 {_engines_brief(engines, direction)}
📊 تقييم الجودة: {confidence:.0f}/100 {label or ''}{extra}
"""
    if breakdown:
        base += "\n━━━━━━━━━━━━━━━━\n*تفصيل التقييم:*\n"
        for c in breakdown:
            base += f"• {c['component']}: {c['score']:.1f}/{c['max']}\n"
        base += "\nℹ️ *هذا تقييم جودة تحليل — ليس احتمال ربح*\n"
    base += f"\n━━━━━━━━━━━━━━━━\n🕐 {_now()}"
    return base

def _event(title, symbol, direction, signal_id, lines):
    side = "BUY" if direction == "buy" else "SELL"
    return "\n".join([title, "", "━━━━━━━━━━━━━━━━", f"📊 الأصل: {symbol}",
                      f"📈 الاتجاه: {side}", f"🆔 الإشارة: #{signal_id}", *lines,
                      "", "━━━━━━━━━━━━━━━━", f"🕐 {_now()}"])

def format_tp1_hit(symbol, direction, price, pnl_pct, signal_id, decimals=None):
    return _event("🎯 *TD-K — تحقق الهدف الأول*", symbol, direction, signal_id,
                  [f"💵 السعر: {_fmt(symbol, price, decimals)}", f"📈 الحركة: {pnl_pct:+.2f}%",
                   "⏳ جاري تتبع الهدف الثاني..."])

def format_tp2_hit(symbol, direction, price, pnl_pct, signal_id, decimals=None):
    return _event("🏆 *TD-K — تحقق الهدف الثاني — إغلاق*", symbol, direction, signal_id,
                  [f"💵 سعر الإغلاق: {_fmt(symbol, price, decimals)}", f"💰 النتيجة: {pnl_pct:+.2f}%"])

def format_sl_hit(symbol, direction, price, pnl_pct, signal_id, decimals=None):
    return _event("🛑 *TD-K — ضرب وقف الخسارة*", symbol, direction, signal_id,
                  [f"💵 سعر الوقف: {_fmt(symbol, price, decimals)}", f"📉 النتيجة: {pnl_pct:+.2f}%"])

def format_expired(symbol, direction, signal_id):
    return _event("⏳ *TD-K — انتهت صلاحية إشارة*", symbol, direction, signal_id,
                  [f"📋 السبب: مرور {SIGNAL_EXPIRY_HOURS} ساعة دون تحقيق الهدف"])

def format_cancelled(symbol, direction, signal_id, reason="operator cancelled"):
    return _event("⚖️ *TD-K — إلغاء إشارة*", symbol, direction, signal_id,
                  [f"📋 السبب: {reason}"])

def format_rejection(symbol, validation_score, label, breakdown, reject_reason):
    """إشعار داخلي (للأدمن) عند رفض إشارة"""
    lines = [f"⚪ *إشارة مرفوضة — {symbol}*", "━━━━━━━━━━━━━━━━",
             f"📊 التقييم: {validation_score:.0f}/100 — {label}", f"📋 السبب: {reject_reason}"]
    for c in breakdown or []:
        lines.append(f"• {c['component']}: {c['score']:.1f}/{c['max']}")
    return "\n".join(lines)

def format_system_error(where, error_name):
    return f"🚨 *TD-K — خطأ في النظام*\n📍 {where}\n⚠️ {error_name}\n🕐 {_now()}"
