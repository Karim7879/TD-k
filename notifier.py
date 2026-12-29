# notifier.py — إشعارات مع التفصيل الكامل (100 نقطة)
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
    names = {"trend": "الاتجاه", "momentum": "الزخم", "smc": "SMC",
             "ml": "ML", "news": "الأخبار", "macro": "الماكرو"}
    agreed = [names.get(e["key"], e["key"]) for e in engines if e.get("stance") in ("buy", "sell")]
    if not agreed:
        return f"لا اتفاق كافٍ من {len(engines)} محركات"
    return f"إجماع {len(agreed)}/{len(engines)}: {' + '.join(agreed[:4])}"

def format_signal_open(direction, symbol, entry, sl, tp1, tp2, engines, confidence,
                       session=None, regime=None, decimals=2, breakdown=None, label=None):
    if direction not in ("buy", "sell"):
        return None
    header = "🟢 TD-K —" if direction == "buy" else "🔴 TD-K —"
    label_txt = "BUY" if direction == "buy" else "SELL"
    engine_summary = _engines_brief(engines)
    extra = ""
    if session:
        extra = f"\n🕐 الجلسة: {session}"
    if regime:
        extra += f" | {regime}"
    e = f"{entry:.{decimals}f}"
    s = f"{sl:.{decimals}f}"
    t1 = f"{tp1:.{decimals}f}"
    t2 = f"{tp2:.{decimals}f}"
    base = f"""{header}

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label_txt}
💵 سعر الدخول: {e}
🛑 وقف الخسارة: {s}
🎯 الهدف الأول: {t1}
🎯 الهدف الثاني: {t2}

🤖 {engine_summary}
📊 تقييم الجودة: {confidence:.0f}/100 {label or ''}{extra}
"""
    if breakdown:
        base += "\n━━━━━━━━━━━━━━━━\n*تفصيل التقييم:*\n"
        for c in breakdown:
            base += f"• {c['component']}: {c['score']:.1f}/{c['max']}\n"
        base += "\nℹ️ *هذا تقييم جودة تحليل — ليس احتمال ربح*\n"
    base += f"\n━━━━━━━━━━━━━━━━\n🕐 {_now()}"
    return base

def format_tp1_hit(symbol, direction, price, pnl_pct, signal_id, decimals=2):
    label = "BUY" if direction == "buy" else "SELL"
    return f"""🎯 *TD-K — تحقق الهدف الأول*

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label}
🆔 الإشارة: #{signal_id}
💵 السعر: {price:.{decimals}f}
📈 الحركة: {pnl_pct:+.2f}%

⏳ جاري تتبع الهدف الثاني...

━━━━━━━━━━━━━━━━
🕐 {_now()}"""

def format_tp2_hit(symbol, direction, price, pnl_pct, signal_id, decimals=2):
    label = "BUY" if direction == "buy" else "SELL"
    return f"""🏆 *TD-K — تحقق الهدف الثاني — إغلاق كامل*

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label}
🆔 الإشارة: #{signal_id}
💵 سعر الإغلاق: {price:.{decimals}f}
💰 النتيجة: {pnl_pct:+.2f}%

✅ *صفقة ناجحة بالكامل*

━━━━━━━━━━━━━━━━
🕐 {_now()}"""

def format_sl_hit(symbol, direction, price, pnl_pct, signal_id, decimals=2):
    label = "BUY" if direction == "buy" else "SELL"
    return f"""🛑 *TD-K — ضرب وقف الخسارة*

━━━━━━━━━━━━━━━━
📊 الأصل: {symbol}
📈 الاتجاه: {label}
🆔 الإشارة: #{signal_id}
💵 سعر الوقف: {price:.{decimals}f}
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

def format_rejection(symbol, validation_score, label, breakdown, reject_reason):
    """إشعار داخلي (للأدمن) عند رفض إشارة"""
    lines = [f"⚪ *إشارة مرفوضة — {symbol}*",
             "━━━━━━━━━━━━━━━━",
             f"📊 التقييم: {validation_score:.0f}/100 — {label}",
             f"📋 السبب: {reject_reason}",
             ""]
    if breakdown:
        lines.append("*تفصيل:*")
        for c in breakdown:
            lines.append(f"• {c['component']}: {c['score']:.1f}/{c['max']}")
    lines.append("━━━━━━━━━━━━━━━━")
    return "\n".join(lines)
