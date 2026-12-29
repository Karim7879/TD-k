# notifier.py — إشعارات تيليغرام (النموذج المطلوب من المستخدم)
import requests
from datetime import datetime, timezone, timedelta
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

TZ = timezone(timedelta(hours=1))

def _now():
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M")

def send(text, chat_id=None):
    if not TELEGRAM_BOT_TOKEN:
        return False, "no token"
    target = chat_id or TELEGRAM_CHAT_ID
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(url, json={"chat_id": target, "text": text, "parse_mode": "Markdown"}, timeout=15)
        if r.status_code == 200:
            return True, "ok"
        r2 = requests.post(url, json={"chat_id": target, "text": text}, timeout=15)
        return (r2.status_code == 200, "ok no-md" if r2.status_code == 200 else f"fail {r2.status_code}")
    except Exception as e:
        return False, str(e)

def _engines_brief(engines):
    if not engines:
        return "إجماع محركات"
    names = {
        "trend": "الاتجاه متعدد الأطر", "momentum": "الزخم (RSI/MACD)",
        "smc": "Smart Money (SMC)", "ml": "التعلم الآلي",
        "news": "الأخبار والذكاء الاصطناعي", "macro": "الماكرو",
    }
    agreed = [names.get(e["key"], e["key"]) for e in engines if e.get("stance") in ("buy", "sell")]
    total = len(engines)
    if not agreed:
        return f"لا يوجد اتفاق كافٍ من {total} محركات"
    return f"إجماع {len(agreed)}/{total}: {' + '.join(agreed[:4])}"

def format_signal_open(direction, symbol, entry, sl, tp1, tp2, engines, confidence, session=None, regime=None):
    """النموذج الدقيق المطلوب من المستخدم."""
    if direction == "buy":
        header = "🟢 TD-K —"
        label = "BUY"
    elif direction == "sell":
        header = "🔴 TD-K —"
        label = "SELL"
    else:
        return None
    engine_summary = _engines_brief(engines)
    extra = ""
    if session:
        extra = f"\n🕐 الجلسة: {session}"
    if regime:
        extra += f" | {regime}"
    return f"""{header}

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label}
💵 سعر الدخول: {entry:.2f}
🛑 وقف الخسارة: {sl:.2f}
🎯 الهدف الأول: {tp1:.2f}
🎯 الهدف الثاني: {tp2:.2f}

🤖 {engine_summary}
📊 الثقة المحسوبة: {confidence:.0f}%{extra}

━━━━━━━━━━━━━━━━
🕐 {_now()}"""

def format_tp1_hit(symbol, direction, price, pnl_pct, signal_id):
    label = "BUY" if direction == "buy" else "SELL"
    return f"""🎯 *TD-K — تحقق الهدف الأول*

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label}
🆔 الإشارة: #{signal_id}
💵 السعر: {price:.2f}
📈 الحركة: {pnl_pct:+.2f}%

⏳ جاري تتبع الهدف الثاني...

━━━━━━━━━━━━━━━━
🕐 {_now()}"""

def format_tp2_hit(symbol, direction, price, pnl_pct, signal_id):
    label = "BUY" if direction == "buy" else "SELL"
    return f"""🏆 *TD-K — تحقق الهدف الثاني — إغلاق كامل*

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label}
🆔 الإشارة: #{signal_id}
💵 سعر الإغلاق: {price:.2f}
💰 النتيجة: {pnl_pct:+.2f}%

✅ *صفقة ناجحة بالكامل*

━━━━━━━━━━━━━━━━
🕐 {_now()}"""

def format_sl_hit(symbol, direction, price, pnl_pct, signal_id):
    label = "BUY" if direction == "buy" else "SELL"
    return f"""🛑 *TD-K — ضرب وقف الخسارة*

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label}
🆔 الإشارة: #{signal_id}
💵 سعر الوقف: {price:.2f}
📉 النتيجة: {pnl_pct:+.2f}%

━━━━━━━━━━━━━━━━
🕐 {_now()}"""

def format_expired(symbol, direction, signal_id):
    label = "BUY" if direction == "buy" else "SELL"
    return f"""⏳ *TD-K — انتهت صلاحية إشارة*

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label}
🆔 الإشارة: #{signal_id}
📋 السبب: مرور 48 ساعة بدون تحقيق هدف

━━━━━━━━━━━━━━━━
🕐 {_now()}"""
