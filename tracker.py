# tracker.py — تتبع الصفقات الافتراضية المفتوحة
from datetime import datetime, timezone, timedelta
from db import get_open_signals, update_signal_state
from notifier import send, format_tp1_hit, format_tp2_hit, format_sl_hit, format_expired
from config import SIGNAL_EXPIRY_HOURS, SYMBOLS

def _pnl_pct(entry, price, direction):
    side = 1 if direction == "buy" else -1
    return side * (price - entry) / entry * 100.0

def _parse_time(value):
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except Exception:
        return None

def _range_since(candles, created, live):
    """أدنى وأعلى سعر منذ فتح الإشارة. index الشموع بتوقيت UTC دون منطقة."""
    low = high = live
    if candles is None or created is None or candles.empty:
        return low, high
    start = created.astimezone(timezone.utc).replace(tzinfo=None)
    after = candles[candles.index >= start]  # فقط الشموع التي بدأت بعد الفتح
    if not after.empty:
        low = min(low, float(after["Low"].min()))
        high = max(high, float(after["High"].max()))
    return low, high

def check_signals(live_price, symbol="XAUUSD", candles=None):
    """
    يفحص إشارات هذا الرمز. candles (اختياري) تلتقط ما لُمس بين تشغيلين.
    الذهب يُفحص بالسعر اللحظي فقط: شموعه عقود آجلة تختلف عن السعر الفوري.
    """
    if not live_price or live_price <= 0:
        return
    cfg = SYMBOLS.get(symbol, {})
    dec = int(cfg.get("decimals", 2))
    if cfg.get("kind", "gold") == "gold":
        candles = None
    for s in get_open_signals():
        if s.get("symbol", "XAUUSD") != symbol:
            continue
        d, sid, state = s["direction"], s["id"], s["state"]
        side = 1 if d == "buy" else -1
        entry, sl = float(s["entry"]), float(s["stop_loss"])
        tp1, tp2 = float(s["take_profit_1"]), float(s["take_profit_2"])
        if not (side * (entry - sl) > 0 and side * (tp1 - entry) > 0 and side * (tp2 - tp1) >= 0):
            print(f"⚠️ إشارة #{sid}: أسعار غير منطقية (تقريب في قاعدة البيانات؟) — تخطي")
            continue

        created = _parse_time(s.get("created_at") or "")
        low, high = _range_since(candles, created, live_price)
        worst, best = (low, high) if side == 1 else (high, low)

        # إذا لُمس الوقف والهدف معًا نفترض الوقف (الأسوأ)
        if side * (worst - sl) <= 0:
            update_signal_state(sid, "sl_hit", sl, f"وقف عند {sl:.{dec}f}")
            send(format_sl_hit(symbol, d, sl, _pnl_pct(entry, sl, d), sid))
        elif side * (best - tp2) >= 0:
            update_signal_state(sid, "tp2_hit", tp2, f"الهدف الثاني {tp2:.{dec}f}")
            send(format_tp2_hit(symbol, d, tp2, _pnl_pct(entry, tp2, d), sid))
        elif side * (best - tp1) >= 0 and state == "open":
            update_signal_state(sid, "tp1_hit", tp1, f"الهدف الأول {tp1:.{dec}f}")
            send(format_tp1_hit(symbol, d, tp1, _pnl_pct(entry, tp1, d), sid))
        elif created and datetime.now(timezone.utc) - created > timedelta(hours=SIGNAL_EXPIRY_HOURS):
            update_signal_state(sid, "expired", live_price, "انتهت المدة")
            send(format_expired(symbol, d, sid))
