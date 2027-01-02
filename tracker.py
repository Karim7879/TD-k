# tracker.py — تتبع الصفقات مع استعادة ما فات أثناء انقطاع السيرفر
import traceback
from datetime import datetime, timezone, timedelta
import store
from notifier import send, format_tp1_hit, format_tp2_hit, format_sl_hit, format_expired, format_cancelled
from config import SIGNAL_EXPIRY_HOURS, SYMBOLS
from logging_config import get_logger

log = get_logger("tracker")

def _parse_time(value):
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (AttributeError, ValueError):
        return None

def _price_path(candles, created, deadline, live):
    """الشموع بالترتيب الزمني (UTC بلا منطقة) ثم السعر الحالي."""
    if candles is not None and created is not None and not candles.empty:
        start = created.astimezone(timezone.utc).replace(tzinfo=None)
        end = deadline.astimezone(timezone.utc).replace(tzinfo=None)
        window = candles[(candles.index >= start) & (candles.index < end)]
        for _, row in window.sort_index().iterrows():
            yield float(row["Low"]), float(row["High"])
    if deadline is None or datetime.now(timezone.utc) < deadline:
        yield live, live

def _gold_spot_candles(live):
    """شموع 15 دقيقة للذهب الفوري لاسترجاع ما فات؛ تُهمل إن لم تطابق السعر والوقت."""
    from data_engine import _fetch_biquote
    df = _fetch_biquote("15m", 500)
    if df.empty:
        return None
    if df.index.tz is not None:
        df.index = df.index.tz_convert("UTC").tz_localize(None)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    age = (now - df.index[-1]).total_seconds() / 60
    if not -1 <= age <= 30 or abs(float(df["Close"].iloc[-1]) - live) / live > 0.003:
        log.warning("gold.candles_rejected")
        return None
    return df

def _queue(message):
    """Outbox بمنع تكرار نفس الرسالة (مثلاً بعد إعادة محاولة غير ناجحة)."""
    items = store.load_outbox()
    if any(item == message for item in items):
        return
    items.append(message)
    store.save_outbox(items[-200:])

def flush_outbox():
    """يرسل الرسائل المعلقة بالترتيب؛ ما فشل يبقى للمحاولة القادمة."""
    items = store.load_outbox()
    while items:
        ok, info = send(items[0])
        if not ok:
            print("Telegram: مؤجل —", len(items), "رسالة")
            return False
        items.pop(0)
        store.save_outbox(items)
    return True

def _track_one(s, symbol, live, candles):
    d, sid = s["direction"], s["id"]
    side = 1 if d == "buy" else -1
    dec = int(SYMBOLS.get(symbol, {}).get("decimals", 2))
    entry, sl = float(s["entry"]), float(s["stop_loss"])
    tp1, tp2 = float(s["take_profit_1"]), float(s["take_profit_2"])
    if not (side * (entry - sl) > 0 and side * (tp1 - entry) > 0 and side * (tp2 - tp1) >= 0):
        raise ValueError(f"أسعار غير منطقية في الإشارة #{sid}")

    def pnl(price):
        return side * (price - entry) / entry * 100.0

    def move(state, price, note, message):
        if not store.transition_signal(s, state, price, note):
            return False
        s["state"] = state
        _queue(message)
        return True

    created = _parse_time(s.get("created_at"))
    deadline = created + timedelta(hours=SIGNAL_EXPIRY_HOURS) if created else None

    # بعد الهدف الأول لا تُفحص إلا الأسعار التي جاءت بعده،
    # وإلا حُسبت حركة ما قبل الهدف عند سعر الدخول خروجاً
    start = created
    if s["state"] == "tp1_hit":
        changed = _parse_time(s.get("state_changed_at"))
        if changed and created:
            start = max(created, changed)
        else:
            candles = None

    for low, high in _price_path(candles, start, deadline, live):
        worst, best = (low, high) if side == 1 else (high, low)
        # بعد الهدف الأول يصبح الوقف هو سعر الدخول
        if s["state"] == "tp1_hit" and side * (worst - entry) <= 0:
            # تُسجل "expired" بنتيجة 0% فلا تُحسب ربحاً ولا خسارة
            move("expired", entry, "خروج عند سعر الدخول بعد الهدف الأول",
                 f"⚖️ *TD-K — رجع السعر إلى الدخول*\n"
                 f"📊 {symbol} | 🆔 #{sid}\n"
                 f"تحقق الهدف الأول ثم عاد السعر إلى {entry:.{dec}f}.\n"
                 f"أُغلقت المتابعة دون خسارة. أغلق ما تبقى من الصفقة.")
            return
        # إذا لُمس الوقف والهدف في نفس الشمعة نفترض الوقف (الأسوأ)
        if s["state"] == "open" and side * (worst - sl) <= 0:
            move("sl_hit", sl, f"وقف عند {sl:.{dec}f}",
                 format_sl_hit(symbol, d, sl, pnl(sl), sid))
            return
        if side * (best - tp2) >= 0:
            move("tp2_hit", tp2, f"الهدف الثاني {tp2:.{dec}f}",
                 format_tp2_hit(symbol, d, tp2, pnl(tp2), sid))
            return
        if side * (best - tp1) >= 0 and s["state"] == "open":
            if not move("tp1_hit", tp1, f"الهدف الأول {tp1:.{dec}f}",
                        format_tp1_hit(symbol, d, tp1, pnl(tp1), sid)
                        + f"\n\n🔒 انقل وقف الخسارة إلى سعر الدخول: {entry:.{dec}f}"):
                return

    if deadline and datetime.now(timezone.utc) >= deadline:
        move("expired", live, "انتهت المدة", format_expired(symbol, d, sid))

def cancel_signal(signal_id, reason="operator cancelled"):
    """إلغاء إشارة مفتوحة مع تسجيل الحدث وإشعار تيليغرام (مرة واحدة)."""
    sid = str(signal_id)
    for s in store.get_open_signals():
        if str(s["id"]) != sid:
            continue
        if not store.transition_signal(s, "cancelled", float(s["entry"]), reason):
            return False
        _queue(format_cancelled(s["symbol"], s["direction"], s["id"], reason))
        flush_outbox()
        log.info("signal.cancelled", extra={"event": "signal.cancelled", "signal_id": sid,
                                            "reason": reason})
        return True
    return False


def recover_open_signals(live_by_symbol=None):
    """استعادة بعد إعادة تشغيل: تتتبع كل إشارة مفتوحة بشموعها وسعرها الحي."""
    from data_engine import get_all_timeframes
    live_by_symbol = live_by_symbol or {}
    symbols = sorted({s.get("symbol", "XAUUSD") for s in store.get_open_signals()})
    recovered = 0
    for sym in symbols:
        live = live_by_symbol.get(sym)
        candles = None
        if not live:
            try:
                data, meta = get_all_timeframes(sym)
                candles = data.get("15m")
                live = meta.get("live_price")
            except Exception as e:
                log.warning("recovery.price_unavailable", extra={"event": "recovery.price_unavailable",
                                                                 "symbol": sym,
                                                                 "reason": type(e).__name__})
                continue
        if not live:
            continue
        try:
            check_signals(live, sym, candles)
            recovered += 1
        except Exception as e:
            log.error("recovery.symbol_failed", extra={"event": "recovery.symbol_failed",
                                                       "symbol": sym,
                                                       "reason": type(e).__name__})
    return recovered


def check_signals(live_price, symbol="XAUUSD", candles=None):
    """خطأ في صفقة لا يمنع تتبع البقية؛ يُرفع ملخص الأخطاء في النهاية."""
    if not live_price or live_price <= 0:
        return
    if SYMBOLS.get(symbol, {}).get("kind", "gold") == "gold":
        candles = None  # شموع الذهب عقود آجلة تختلف عن السعر الفوري
        if any(s.get("symbol", "XAUUSD") == symbol for s in store.get_open_signals()):
            candles = _gold_spot_candles(live_price)
    failed = []
    for s in store.get_open_signals():
        if s.get("symbol", "XAUUSD") != symbol:
            continue
        try:
            _track_one(s, symbol, live_price, candles)
        except Exception:
            traceback.print_exc()
            failed.append(s.get("id"))
    flush_outbox()
    if failed:
        raise RuntimeError(f"فشل تتبع الإشارات {failed}")
