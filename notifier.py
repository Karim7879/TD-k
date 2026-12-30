# notifier.py — إشعارات مع التفصيل الكامل (100 نقطة)
import requests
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

def _now():
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M")

def _fmt(symbol, value, decimals=None):
    if decimals is None:
        decimals = int(SYMBOLS.get(symbol, {}).get("decimals", 2))
    return f"{value:.{decimals}f}"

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
    names = {"trend": "الاتجاه", "momentum": "الزخم", "smc": "SMC",
             "ml": "ML", "news": "الأخبار", "macro": "الماكرو"}
    agreed = [names.get(e["key"], e["key"]) for e in engines if e.get("stance") in ("buy", "sell")]
    if not agreed:
        return f"لا اتفاق كافٍ من {len(engines)} محركات"
    return f"إجماع {len(agreed)}/{len(engines)}: {' + '.join(agreed[:4])}"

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

🤖 {_engines_brief(engines)}
📊 تقييم الجودة: {confidence:.0f}/100 {label or ''}{extra}
"""
    if breakdown:
        base += "\n━━━━━━━━━━━━━━━━\n*تفصيل التقييم:*\n"
        for c in breakdown:
            base += f"• {c['component']}: {c['score']:.1f}/{c['max']}\n"
        base += "\nℹ️ *هذا تقييم جودة تحليل — ليس احتمال ربح*\n"
    base += f"\n━━━━━━━━━━━━━━━━\n🕐 {_now()}"
    return base

def
