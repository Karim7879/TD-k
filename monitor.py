# monitor.py — مراقبة 24/7 مع تقييم صارم (لا إشارة < 70)
import traceback
from datetime import datetime, timedelta, timezone
from data_engine import get_all_timeframes
from consensus_engine import evaluate
from notifier import send, format_signal_open, format_system_error
from tracker import check_signals
from db import create_signal, get_open_signals, get_recent_closed_signals, get_meta, set_meta, client, save_json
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
        return {"closed": True}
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
            res["reject"] = "توجد إشارة مفتوحة لهذا الرمز"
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

def save_snapshot(symbol, meta, res=None, error=None):
    """آخر ما رآه المراقب وقرره؛ اللوحة تعرضه كما هو."""
    res = res or {}
    snap = {
        "time": datetime.now(timezone.utc).isoformat(),
        "price": meta.get("live_price"), "source": meta.get("source"),
        "decimals": meta.get("decimals", 2), "error": error,
        "market_closed": bool(res.get("closed")),
        "decision": res.get("decision"), "score": res.get("validation_score", 0),
        "reject": res.get("reject", ""), "total": res.get("total"),
        "engines": [{k: e[k] for k in ("name", "score", "stance")} for e in res.get("engines", [])],
        "smc": res.get("smc", {}).get("reasons", []),
        "news": res.get("news"),
    }
    save_json(f"snapshot_{symbol}", snap)

def run_once():
    if not client():
        raise SystemExit("❌ Supabase غير مضبوطة: تحقق من SUPABASE_URL و SUPABASE_SERVICE_KEY")
    errors = {}
    pulse_lines = [f"📡 *نبض المراقبة — {now_alg().strftime('%H:%M')}*", "━━━━━━━━━━━━━━━━"]
    for sym in list(SYMBOLS):
        meta = {}
        try:
            data, meta = get_all_timeframes(sym)
            live = meta.get("live_price")
            print(f"[{now_alg()}] {sym} live={live} src={meta.get('source')}")
            if not live:
                raise RuntimeError("NoData")
            track_error = track_signals(live, sym, data.get("15m"))
            if track_error:
                errors[sym] = f"تتبع الإشارات: {track_error}"
                pulse_lines.append(f"⚠️ {sym}: تتبع الإشارات متعطل ({track_error})")
            r = process_symbol(sym, data, meta)
            if r is None:
                raise RuntimeError("EvaluateFailed")
            save_snapshot(sym, meta, r, errors.get(sym))
            if not r.get("closed"):
                d = r["decision"]
                emoji = {"buy": "🟢", "sell": "🔴", "wait": "⚪"}[d]
                txt = {"buy": "شراء", "sell": "بيع", "wait": "انتظار"}[d]
                pulse_lines.append(f"{emoji} *{sym}* `{live:.{int(meta.get('decimals', 2))}f}` — "
                                   f"{r.get('validation_score', 0):.0f}/100 ({txt})")
        except Exception as e:
            traceback.print_exc()
            errors[sym] = type(e).__name__
            pulse_lines.append(f"❌ {sym}: خطأ ({type(e).__name__})")
            save_snapshot(sym, meta, error=type(e).__name__)
    save_json("heartbeat", {"time": datetime.now(timezone.utc).isoformat(), "errors": errors})
    pulse_lines.append("━━━━━━━━━━━━━━━━")
    pulse_lines.append("ℹ️ لا إشارة إلا عند تقييم ≥ 70/100")
    if pulse_due():
        ok, _ = send("\n".join(pulse_lines))
        if ok:
            set_meta("last_pulse_sent", datetime.now(timezone.utc).isoformat())
    if should_send_news():
        from news_engine import build_news_message
        ok, _ = send(build_news_message())
        if ok:
            mark_news_sent()
            print("✅ ملخص أخبار مرسل")

def pulse_due():
    """رسالة نبض كل 4 ساعات بدل كل دورة."""
    try:
        last = datetime.fromisoformat(get_meta("last_pulse_sent"))
        return datetime.now(timezone.utc) - last > timedelta(hours=4)
    except (TypeError, ValueError):
        return True

if __name__ == "__main__":
    run_once()
