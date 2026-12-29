# monitor.py — المراقبة الحية 24/7
from datetime import datetime, timedelta, timezone
from data_engine import get_all_timeframes
from consensus_engine import evaluate
from notifier import send, format_signal_open
from tracker import check_signals
from db import create_signal, get_open_signals, get_meta, set_meta
from config import SIGNAL_THRESHOLD, MAX_OPEN_SIGNALS

TZ = timezone(timedelta(hours=1))

def now_alg():
    return datetime.now(TZ)

def market_is_open(meta):
    last_candle = meta.get("last_candle_1h", "")
    if not last_candle or last_candle == "-":
        return True
    try:
        lc = datetime.strptime(last_candle, "%Y-%m-%d %H:%M")
        age_min = (now_alg().replace(tzinfo=None) - lc).total_seconds() / 60.0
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

def run_once():
    data, meta = get_all_timeframes()
    live = meta.get("live_price")
    print(f"[{now_alg()}] live={live} src={meta.get('source')} session={meta.get('session')}")

    check_signals(live)

    if not market_is_open(meta):
        print("⏸️ السوق مغلق — تخطي التحليل")
        return

    res = evaluate(data, meta)
    if not res.get("ok"):
        print("evaluate error:", res.get("error"))
        return

    d = res["decision"]
    print(f"[{now_alg()}] decision={d} total={res['total']} conf={res['confidence']}")

    if d != "wait":
        open_sigs = get_open_signals()
        if len(open_sigs) >= MAX_OPEN_SIGNALS:
            print(f"⚠️ {len(open_sigs)} إشارات مفتوحة — تخطي")
        else:
            p = res.get("plan")
            if p:
                smc_summary = {
                    "obs_count": len(res["smc"].get("obs", [])),
                    "fvgs_count": len(res["smc"].get("fvgs", [])),
                    "bos": res["smc"].get("bos"),
                    "choch": res["smc"].get("choch"),
                    "has_sweep": bool(res["smc"].get("sweep")),
                }
                regime = res["tf_results"].get("1h", {}).get("regime", {}).get("trend", "")
                sid = create_signal(
                    "XAUUSD", d,
                    p["entry"], p["stop_loss"],
                    p["take_profit_1"], p["take_profit_2"],
                    res["engines"], None, res["confidence"],
                    smc_data=smc_summary,
                    market_regime=regime,
                    session=meta.get("session"),
                )
                if sid:
                    msg = format_signal_open(
                        d, "XAUUSD",
                        p["entry"], p["stop_loss"],
                        p["take_profit_1"], p["take_profit_2"],
                        res["engines"], res["confidence"],
                        session=meta.get("session"),
                        regime=regime,
                    )
                    if msg:
                        send(msg)
                    print(f"✅ إشارة #{sid} أُرسلت")

    if should_send_news():
        from news_engine import build_news_message
        ok, _ = send(build_news_message())
        if ok:
            mark_news_sent()
            print("✅ ملخص أخبار مرسل")

if __name__ == "__main__":
    run_once()
