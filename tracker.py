# tracker.py — تتبع الإشارات النشطة مقابل السعر اللحظي
from datetime import datetime, timezone, timedelta
from db import get_open_signals, update_signal_state
from notifier import send, format_tp1_hit, format_tp2_hit, format_sl_hit, format_expired
from config import SIGNAL_EXPIRY_HOURS

try:
    from config import SYMBOLS
except ImportError:
    SYMBOLS = {}

def _pnl_pct(entry, price, direction):
    if direction == "buy":
        return ((price - entry) / entry) * 100.0
    return ((entry - price) / entry) * 100.0

def _is_expired(created_at):
    try:
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - created) > timedelta(hours=SIGNAL_EXPIRY_HOURS)
    except Exception:
        return False

def check_signals(live_price, symbol="XAUUSD"):
    """يفحص إشارات هذا الرمز فقط."""
    if not live_price or live_price <= 0:
        return
    dec = int(SYMBOLS.get(symbol, {}).get("decimals", 2))
    for s in get_open_signals():
        if s.get("symbol", "XAUUSD") != symbol:
            continue
        d = s["direction"]
        side = 1 if d == "buy" else -1
        entry = float(s["entry"])
        sl = float(s["stop_loss"])
        tp1 = float(s["take_profit_1"])
        tp2 = float(s["take_profit_2"])
        state = s["state"]
        sid = s["id"]
        pnl = _pnl_pct(entry, live_price, d)

        if side * (live_price - sl) <= 0:
            update_signal_state(sid, "sl_hit", live_price, f"وقف عند {sl:.{dec}f}")
            send(format_sl_hit(symbol, d, live_price, pnl, sid))
        elif side * (live_price - tp2) >= 0:
            update_signal_state(sid, "tp2_hit", live_price, f"الهدف الثاني {tp2:.{dec}f}")
            send(format_tp2_hit(symbol, d, live_price, pnl, sid))
        elif side * (live_price - tp1) >= 0 and state == "open":
            update_signal_state(sid, "tp1_hit", live_price, f"الهدف الأول {tp1:.{dec}f}")
            send(format_tp1_hit(symbol, d, live_price, pnl, sid))
        elif _is_expired(s["created_at"]):
            update_signal_state(sid, "expired", live_price, "انتهت المدة")
            send(format_expired(symbol, d, sid))
