# monitor.py — مراقبة 24/7 مع تقييم صارم (لا إشارة < 70)
import traceback
from datetime import datetime, timedelta, timezone
from data_engine import get_all_timeframes
from consensus_engine import evaluate
from notifier import send, format_signal_open, format_system_error
from tracker import check_signals
from db import create_signal, get_open_signals, get_recent_closed_signals, get_meta, set_meta
from config import MAX_OPEN_SIGNALS, SYMBOLS

TZ = timezone(timedelta(hours=1))
MAX_DAILY_LOSSES = 3  # بعدها لا إشارات جديدة حتى الغد (UTC)

def now_alg():
    return datetime.now(TZ)

def market_is_open(meta):
    last_candle = meta.get("last_candle_1h", "")
    if not last_candle or last_candle == "-":
        return True
    try:
        lc = datetime.strptime(last_candle, "%Y-%m-%d %H:%M")
        age_min = (datetime.now(timezone.utc).replace(tzinfo=None) - lc).total_seconds() / 60.0
        return age_min < 180
    except Exception:
        return True

def should_send_news():
    last = get_meta("last_news_sent")
    if not last:
        return True
    try:
        last_dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - last_dt) > timedelta(hours=3)
    except Exception:
        return True

def mark_news_sent():
    set_meta("last_news_sent", datetime.now(timezone.utc).isoformat())

def daily_loss_limit_reached():
    today = datetime.now(timezone.utc).date().isoformat()
    losses = sum(1 for s in get_recent_closed_signals(limit=50)
                 if s.get("state") == "sl_hit" and str(s.get("closed_at", "")).startswith(today))
    return losses >= MAX_DAILY_LOSSES

def track_signals(live, symbol, candles=None):
    """تتبع الإشارات المفتوحة. يرجع اسم الخطأ إن فشل، دون إيقاف التحليل."""
    try:
        check_signals(live, symbol, candles)
        return None
    except Exception as e:
        traceback.print_exc()
        return type(e).__name__

def process_symbol(symbol, data, meta):
    if not market_is_open(meta):
        print(f"⏸️ {symbol}: السوق مغلق")
        return None
    res = evaluate(data, meta, symbol=symbol)
    if not res.get("ok"):
        print(f"{symbol} evaluate error: {res.get('error')}")
        return None
    d = res["decision"]
    vs = res.get("validation_score", 0)
    dec = int(res.get("decimals", 2))
    print(f"[{now_alg()}] {symbol} decision={d} score={vs:.0f} total={res['total']}")
    if d != "wait":
        open_sigs = get_open_signals()
        if daily_loss_limit_reached():
            print(f"⛔ حد الخسائر اليومي — تخطي {symbol}")
            res["decision"] = "wait"
            res["reject"] = "بلغ حد الخسائر اليومي"
        elif len(open_sigs) >= MAX_OPEN_SIGNALS:
            print(f"⚠️ {len(open_sigs)} إشارات مفتوحة — تخطي {symbol}")
            res["decision"] = "wait"
            res["reject"] = "الحد الأقصى للإشارات المفتوحة"
        elif any(s.get("symbol", "XAUUSD") == symbol for s in open_sigs):
            print(f"⚠️ {symbol}: توجد إشارة مفتوحة — لا تكرار")
        else:
            p = res.get("plan")
            if p:
                regime = res["tf_results"].get("1h", {}).get("regime", {}).get("trend", "")
                smc_summary = {
                    "obs_count": len(res["smc"].get("obs", [])),
                    "fvgs_count": len(res["smc"].get("fvgs", [])),
                    "bos": res["smc"].get("bos"),
                    "choch": res["smc"].get("choch"),
                    "has_sweep": bool(res["smc"].get("sweep")),
                }
                sid = create_signal(
                    symbol, d,
                    p["entry"], p["stop_loss"],
                    p["take_profit_1"], p["take_profit_2"],
                    res["engines"], None, vs,
                    smc_data=smc_summary,
                    market_regime=regime,
                    session=meta.get("session"),
                )
                if sid:
                    msg = format_signal_open(
                        d, symbol,
                        p["entry"], p["stop_loss"],
                        p["take_profit_1"], p["take_profit_2"],
                        res["engines"], vs,
                        session=meta.get("session"),
                        regime=regime,
                        decimals=dec,
                        breakdown=res.get("validation_breakdown"),
                        label=res.get("validation_label", ""),
                    )
                    if msg:
                        send(msg)
                    set_meta("last_signal_time", datetime.now(timezone.utc).isoformat())
                    print(f"✅ إشارة #{sid} أُرسلت ({symbol}, score {vs:.0f})")
    return res

def run_once():
    symbols = list(SYMBOLS.keys()) if SYMBOLS else ["XAUUSD"]
    pulse_lines = [f"📡 *نبض المراقبة — {now_alg().strftime('%H:%M')}*", "━━━━━━━━━━━━━━━━"]
    for sym in symbols:
        try:
            data, meta = get_all_timeframes(sym)
            live = meta.get("live_price")
            print(f"[{now_alg()}] {sym} live={live} src={meta.get('source')}")
            track_error = track_signals(live, sym, data.get("15m"))
            if track_error:
                pulse_lines.append(f"⚠️ {sym}: تتبع الإشارات متعطل ({track_error})")
            r = process_symbol(sym, data, meta)
            if r:
                lp = r.get("live_price") or 0
                dec = int(r.get("decimals", 2))
                d = r["decision"]
                emoji = {"buy": "🟢", "sell": "🔴", "wait": "⚪"}[d]
                vs = r.get("validation_score", 0)
                txt = {"buy": "شراء", "sell": "بيع", "wait": "انتظار"}[d]
                pulse_lines.append(f"{emoji} *{sym}* `{lp:.{dec}f}` — {vs:.0f}/100 ({txt})")
        except Exception as e:
            traceback.print_exc()
            pulse_lines.append(f"❌ {sym}: خطأ ({type(e).__name__})")
            send(format_system_error(f"المراقبة {sym}", type(e).__name__))
    pulse_lines.append("━━━━━━━━━━━━━━━━")
    pulse_lines.append("ℹ️ لا إشارة إلا عند تقييم ≥ 70/100")
    send("\n".join(pulse_lines))
    if should_send_news():
        from news_engine import build_news_message
        ok, _ = send(build_news_message())
        if ok:
            mark_news_sent()
            print("✅ ملخص أخبار مرسل")

if __name__ == "__main__":
    run_once()
