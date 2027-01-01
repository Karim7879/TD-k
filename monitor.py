# monitor.py — مراقبة 24/7 مع تقييم صارم (لا إشارة < 70)
import json
import os
import time
import traceback
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from data_engine import get_all_timeframes
from consensus_engine import evaluate
from notifier import send, format_signal_open, format_system_error
from tracker import check_signals, flush_outbox, _queue
from reassess import reassess
from notifier import sync_user_command_menus
import data_quality
from db import create_signal, get_meta, set_meta, client, save_json
from store import get_open_signals, get_recent_closed_signals
from config import MAX_OPEN_SIGNALS, SYMBOLS

TZ = timezone(timedelta(hours=1))
NY = ZoneInfo("America/New_York")
HOLIDAYS = {(1, 1), (12, 25)}  # رأس السنة وعيد الميلاد
MAX_DAILY_LOSSES = 3  # بعدها لا إشارات جديدة حتى الغد (UTC)

def now_alg():
    return datetime.now(TZ)

def market_hours_open(now=None):
    """مواعيد الفوركس والذهب بتوقيت نيويورك (يراعي التوقيت الصيفي تلقائياً)."""
    ny = (now or datetime.now(timezone.utc)).astimezone(NY)
    # يوم التداول يبدأ 17:00 نيويورك من اليوم السابق
    trade_day = (ny + timedelta(hours=7)).date()
    if trade_day.weekday() >= 5:  # من إغلاق الجمعة حتى فتح الأحد
        return False
    if (trade_day.month, trade_day.day) in HOLIDAYS:
        return False
    return ny.hour != 17  # ساعة التسوية اليومية

def market_is_open(meta, now=None):
    now = now or datetime.now(timezone.utc)
    if not market_hours_open(now):
        return False
    # حماية إضافية: لا إشارة على بيانات قديمة أو مفقودة
    try:
        lc = datetime.strptime(meta.get("last_candle_1h", ""), "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return False
    return (now - lc.replace(tzinfo=timezone.utc)).total_seconds() < 180 * 60

def alert_new_news():
    """يرسل الأخبار التي لم تُرسل من قبل فقط."""
    from news_engine import get_news_summary
    digest = get_news_summary().get("digest", [])
    try:
        seen = json.loads(get_meta("news_seen") or "[]")
    except ValueError:
        seen = []
    fresh = [n for n in digest if n["title"] not in seen]
    if not fresh:
        return
    lines = ["📰 *أخبار جديدة — TD-K*"]
    for n in fresh[:4]:
        mark = "🟢" if n["score"] > 0.1 else "🔴" if n["score"] < -0.1 else "⚪"
        lines.append(f"\n{mark} {n.get('ar') or n['en']}\nالمصدر: {n['source']} {n.get('importance', '')}")
    lines.append("\nالعلامة = التأثير المقدر على الذهب")
    ok, _ = send("\n".join(lines))
    if ok:
        set_meta("news_seen", json.dumps((seen + [n["title"] for n in fresh])[-100:], ensure_ascii=False))

_last_error = {}

def alert_error(where, error_name):
    """تنبيه فوري، مرة كل 30 دقيقة لنفس الخطأ."""
    key = f"{where}:{error_name}"
    if time.time() - _last_error.get(key, 0) > 1800:
        _last_error[key] = time.time()
        send(format_system_error(where, error_name))

def safe(where, fn, *args, **kwargs):
    """خطأ في جزء لا يوقف بقية المراقبة."""
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        traceback.print_exc()
        alert_error(where, type(e).__name__)
        return None

def report_open_trades(symbol, live):
    """تحذير عند الاقتراب من الوقف، وتقرير كل ساعة عن كل صفقة مفتوحة."""
    for s in get_open_signals():
        if s.get("symbol", "XAUUSD") != symbol or not live:
            continue
        side = 1 if s["direction"] == "buy" else -1
        entry, sl = float(s["entry"]), float(s["stop_loss"])
        risk = side * (entry - sl)
        if risk <= 0:
            continue
        r = side * (live - entry) / risk  # الربح أو الخسارة بوحدات المخاطرة
        dec = int(SYMBOLS.get(symbol, {}).get("decimals", 2))
        text = (f"#{s['id']} {symbol} {s['direction'].upper()}\n"
                f"الدخول {entry:.{dec}f} | الآن {live:.{dec}f} | الوقف {sl:.{dec}f}\n"
                f"النتيجة: {r:+.2f} من المخاطرة")
        if r <= -0.7 and not get_meta(f"warned_{s['id']}"):
            ok, _ = send("⚠️ *اقتراب من وقف الخسارة*\n" + text)
            if ok:
                set_meta(f"warned_{s['id']}", "1")
        last = get_meta(f"report_{s['id']}")
        if not last or time.time() - float(last) >= 3600:
            ok, _ = send("📌 *متابعة صفقة مفتوحة*\n" + text)
            if ok:
                set_meta(f"report_{s['id']}", time.time())

def track_symbol(sym):
    data, meta = get_all_timeframes(sym)
    live = meta.get("live_price")
    if not live:
        raise RuntimeError("NoData")
    error = track_signals(live, sym, data.get("15m"))
    if error:
        alert_error(f"تتبع {sym}", error)
    report_open_trades(sym, live)

def track_open_only():
    """كل رمز معزول: فشله لا يوقف بقية الرموز."""
    for sym in sorted({s.get("symbol", "XAUUSD") for s in get_open_signals()}):
        safe(f"تتبع {sym}", track_symbol, sym)

def run_forever(minutes, track_every=60, scan_every=60):
    """مواعيد ثابتة على ساعة لا تتأثر بتغيير وقت النظام، دون انجراف."""
    start = time.monotonic()
    end = start + minutes * 60
    next_tick = next_scan = start
    while time.monotonic() < end:
        if time.monotonic() >= next_scan:
            safe("التحليل", run_once)
            while next_scan <= time.monotonic():
                next_scan += scan_every
        else:
            safe("التتبع", track_open_only)
        safe("الرسائل", flush_outbox)
        while next_tick <= time.monotonic():
            next_tick += track_every
        time.sleep(max(0, min(next_tick, end) - time.monotonic()))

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
    data, issues = data_quality.check(data, meta)
    if issues:
        reason = "جودة البيانات: " + "، ".join(issues)
        print(f"⚠️ {symbol}: {reason}")
        return {"decision": "wait", "reject": reason}
    res = evaluate(data, meta, symbol=symbol)
    if not res.get("ok"):
        print(f"{symbol} evaluate error: {res.get('error')}")
        return None
    safe(f"إعادة تقييم {symbol}", reassess, symbol, res)  # قبل أن تغير حدود المخاطر القرار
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
                        _queue(msg)
                        flush_outbox()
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
    safe("تحديث أوامر المستخدمين حسب الاشتراك", sync_user_command_menus)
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
            safe("حفظ اللقطة", save_snapshot, sym, meta, r, errors.get(sym))
            if errors.get(sym):
                alert_error(sym, errors[sym])
            safe(f"متابعة {sym}", report_open_trades, sym, live)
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
            alert_error(f"المراقبة {sym}", type(e).__name__)
            safe("حفظ اللقطة", save_snapshot, sym, meta, error=type(e).__name__)
    safe("نبض النظام", save_json, "heartbeat", {"time": datetime.now(timezone.utc).isoformat(), "errors": errors})
    pulse_lines.append("━━━━━━━━━━━━━━━━")
    pulse_lines.append("ℹ️ لا إشارة إلا عند تقييم ≥ 70/100")
    if pulse_due():
        ok, _ = send("\n".join(pulse_lines))
        if ok:
            set_meta("last_pulse_sent", datetime.now(timezone.utc).isoformat())
    safe("الأخبار", alert_new_news)

def pulse_due():
    """رسالة نبض كل 4 ساعات بدل كل دورة."""
    try:
        last = datetime.fromisoformat(get_meta("last_pulse_sent"))
        return datetime.now(timezone.utc) - last > timedelta(hours=4)
    except (TypeError, ValueError):
        return True

if __name__ == "__main__":
    loop_minutes = int(os.getenv("MONITOR_LOOP_MINUTES", "0"))
    if loop_minutes:
        run_forever(loop_minutes)
    else:
        run_once()
