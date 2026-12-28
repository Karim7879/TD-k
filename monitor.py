# monitor.py — مراقبة كل 5 دقائق + تتبع الصفقات + أخبار كل 3 ساعات
from datetime import datetime, timedelta, timezone
from data_engine import get_all_timeframes
from consensus_engine import evaluate, format_scan_message
from notifier import send_telegram_message, can_send_signal, mark_sent, _load_state, _save_state

TZ = timezone(timedelta(hours=1))

def now_alg():
    return datetime.now(TZ)

def track_active(live_price):
    state = _load_state()
    active = state.get("active_signals", [])
    if not active or not live_price:
        return
    remaining = []
    for sig in active:
        d = sig["direction"]
        hit = None
        if d == "buy":
            if live_price <= sig["sl"]:
                hit = f"🛑 ضرب وقف الخسارة ({sig['sl']:.2f})"
            elif live_price >= sig["tp2"] and not sig.get("tp2_hit"):
                hit = f"🏆 تحقق الهدف الثاني ({sig['tp2']:.2f})"
                sig["tp2_hit"] = True
            elif live_price >= sig["tp1"] and not sig.get("tp1_hit"):
                hit = f"🎯 تحقق الهدف الأول ({sig['tp1']:.2f})"
                sig["tp1_hit"] = True
        else:
            if live_price >= sig["sl"]:
                hit = f"🛑 ضرب وقف الخسارة ({sig['sl']:.2f})"
            elif live_price <= sig["tp2"] and not sig.get("tp2_hit"):
                hit = f"🏆 تحقق الهدف الثاني ({sig['tp2']:.2f})"
                sig["tp2_hit"] = True
            elif live_price <= sig["tp1"] and not sig.get("tp1_hit"):
                hit = f"🎯 تحقق الهدف الأول ({sig['tp1']:.2f})"
                sig["tp1_hit"] = True
        if hit:
            send_telegram_message(
                f"📢 *تحديث صفقة TD-K*\n{hit}\n💵 السعر الحالي: `{live_price:.2f}`\n🕐 {now_alg().strftime('%Y-%m-%d %H:%M')}"
            )
        expired = False
        try:
            expired = (now_alg() - datetime.fromisoformat(sig["time"])) > timedelta(hours=72)
        except Exception:
            pass
        done = sig.get("tp2_hit") or (hit and "وقف" in hit) or expired
        if not done:
            remaining.append(sig)
    state["active_signals"] = remaining[-5:]
    _save_state(state)

def should_send_news():
    state = _load_state()
    last = state.get("last_news")
    if not last:
        return True
    try:
        return datetime.now() - datetime.fromisoformat(last) > timedelta(hours=3)
    except Exception:
        return True

def mark_news():
    state = _load_state()
    state["last_news"] = datetime.now().isoformat()
    _save_state(state)

def run_once():
    data, meta = get_all_timeframes()
    live = meta.get("live_price")
    print(f"[{now_alg()}] live={live} src={meta.get('source')}")
    track_active(live)

    res = evaluate(data, meta)
    if not res.get("ok"):
        print("evaluate error:", res.get("error"))
        return

    print(f"[{now_alg()}] decision={res['decision']} total={res['total']} conf={res['confidence']}")

    d = res["decision"]
    if d != "wait" and can_send_signal(d):
        msg = "🔔 *إشارة تلقائية TD-K*\n\n" + format_scan_message(res)
        ok, st = send_telegram_message(msg)
        if ok:
            mark_sent(d)
            state = _load_state()
            p = res["plan"]
            state.setdefault("active_signals", []).append({
                "direction": d,
                "entry": p["entry"],
                "sl": p["stop_loss"],
                "tp1": p["take_profit_1"],
                "tp2": p["take_profit_2"],
                "time": datetime.now().isoformat(),
                "tp1_hit": False,
                "tp2_hit": False,
            })
            state["active_signals"] = state["active_signals"][-5:]
            _save_state(state)
            print("✅ تم إرسال الإشارة وحفظها للمتابعة")
        else:
            print("❌ فشل الإرسال:", st)
    else:
        print("لا توجد إشارة جديدة")

    if should_send_news():
        from news_engine import build_news_message
        ok, st = send_telegram_message(build_news_message())
        if ok:
            mark_news()
            print("✅ تم إرسال ملخص الأخبار")

if __name__ == "__main__":
    run_once()
