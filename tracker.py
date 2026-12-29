# tracker.py — تتبع الإشارات النشطة مقابل السعر اللحظي
from datetime import datetime, timezone, timedelta
from db import get_open_signals, update_signal_state
from notifier import send, format_tp1_hit, format_tp2_hit, format_sl_hit, format_expired
from config import SIGNAL_EXPIRY_HOURS

def _pnl_pct(entry, price, direction):
    if direction == "buy":
        return ((price - entry) / entry) * 100.0
    return ((entry - price) / entry) * 100.0

def check_signals(live_price):
    if not live_price or live_price <= 0:
        return
    signals = get_open_signals()
    for s in signals:
        d = s["direction"]
        entry = float(s["entry"])
        sl = float(s["stop_loss"])
        tp1 = float(s["take_profit_1"])
        tp2 = float(s["take_profit_2"])
        state = s["state"]
        sid = s["id"]
        pnl = _pnl_pct(entry, live_price, d)

        if d == "buy":
            if live_price <= sl:
                update_signal_state(sid, "sl_hit", live_price, f"وقف عند {sl:.2f}")
                send(format_sl_hit("XAUUSD", "buy", live_price, pnl, sid))
                continue
            if live_price >= tp2 and state != "tp2_hit":
                update_signal_state(sid, "tp2_hit", live_price, f"الهدف الثاني {tp2:.2f}")
                send(format_tp2_hit("XAUUSD", "buy", live_price, pnl, sid))
                continue
            if live_price >= tp1 and state == "open":
                update_signal_state(sid, "tp1_hit", live_price, f"الهدف الأول {tp1:.2f}")
                send(format_tp1_hit("XAUUSD", "buy", live_price, pnl, sid))
                continue
        else:
            if live_price >= sl:
                update_signal_state(sid, "sl_hit", live_price, f"وقف عند {sl:.2f}")
                send(format_sl_hit("XAUUSD", "sell", live_price, pnl, sid))
                continue
            if live_price <= tp2 and state != "tp2_hit":
                update_signal_state(sid, "tp2_hit", live_price, f"الهدف الثاني {tp2:.2f}")
                send(format_tp2_hit("XAUUSD", "sell", live_price, pnl, sid))
                continue
            if live_price <= tp1 and state == "open":
                update_signal_state(sid, "tp1_hit", live_price, f"الهدف الأول {tp1:.2f}")
                send(format_tp1_hit("XAUUSD", "sell", live_price, pnl, sid))
                continue

        # فحص انتهاء الصلاحية
        try:
            created = datetime.fromisoformat(s["created_at"].replace("Z", "+00:00"))
            if (datetime.now(timezone.utc) - created) > timedelta(hours=SIGNAL_EXPIRY_HOURS):
                update_signal_state(sid, "expired", live_price, "انتهت المدة")
                send(format_expired("XAUUSD", d, sid))
        except Exception:
            pass
