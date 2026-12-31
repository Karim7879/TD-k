# reassess.py — إعادة تقييم الصفقات المفتوحة مع كل تحليل (تنبيه فقط، لا يغير الوقف ولا يغلق)
import json
from store import get_open_signals
from db import get_meta, set_meta
from tracker import _queue, flush_outbox

AGAINST = 20      # درجة المحرك المعاكسة التي تُعد انقلاباً
CONFIRMATIONS = 2  # عدد التحليلات المتتالية قبل تنبيه الضعف
ENGINES = {"trend": "الاتجاه", "momentum": "الزخم"}
META_KEY = "reassess"

def _load():
    try:
        return json.loads(get_meta(META_KEY) or "{}")
    except ValueError:
        return {}

def _message(title, s, res, detail):
    side = "BUY" if s["direction"] == "buy" else "SELL"
    dec = int(res.get("decimals", 2))
    live = res.get("live_price")
    now = f" | السعر الآن: {live:.{dec}f}" if live else ""
    return (f"{title}\n🔁 متابعة صفقة مفتوحة — ليست إشارة جديدة\n━━━━━━━━━━━━━━━━\n"
            f"🆔 #{s['id']} {s.get('symbol', 'XAUUSD')} {side}\n"
            f"الدخول: {float(s['entry']):.{dec}f}{now}\n"
            f"{detail}\n"
            f"📊 التحليل الحالي: {res.get('total', 0):+.0f}/100 (السالب بيع، الموجب شراء)\n\n"
            "تنبيه فقط: لم يتغير الوقف ولا الأهداف. القرار لك.")

def reassess(symbol, res):
    """يستدعى بنتيجة evaluate الأصلية، قبل أي تعديل على القرار."""
    open_signals = get_open_signals()
    open_ids = {str(s["id"]) for s in open_signals}
    saved = _load()
    states = {k: v for k, v in saved.items() if k in open_ids}
    queued = False

    for s in open_signals:
        if s.get("symbol", "XAUUSD") != symbol:
            continue
        side = 1 if s["direction"] == "buy" else -1
        state = {"weak": 0, "weak_sent": False, "opposite_sent": False, "clean": 0,
                 **states.get(str(s["id"]), {})}

        # 1) إشارة معتمدة عكس الصفقة
        opposite = res.get("decision") == ("sell" if side == 1 else "buy")
        if opposite and not state["opposite_sent"]:
            _queue(_message("🔄 *إشارة معتمدة عكس صفقتك*", s, res,
                            f"التقييم المعاكس: {res.get('validation_score', 0):.0f}/100"))
            state["opposite_sent"] = queued = True
        elif res.get("total", 0) * side >= 0:
            # لا يعاد التنبيه إلا إذا عاد التحليل فعلاً إلى جهة الصفقة
            state["opposite_sent"] = False

        # 2) ضعف التأييد في تحليلين متتاليين
        against = [f"{ENGINES[e['key']]} {e['score']:+.0f}" for e in res.get("engines", [])
                   if e["key"] in ENGINES and e["score"] * side <= -AGAINST]
        if against:
            state["weak"] += 1
            state["clean"] = 0
            if state["weak"] >= CONFIRMATIONS and not state["weak_sent"]:
                _queue(_message("⚠️ *ضعف تأييد صفقتك*", s, res,
                                "انقلب ضدها: " + "، ".join(against)))
                state["weak_sent"] = queued = True
        else:
            state["weak"] = 0
            state["clean"] += 1
            if state["clean"] >= CONFIRMATIONS:
                state["weak_sent"] = False

        states[str(s["id"])] = state

    if states != saved:
        set_meta(META_KEY, json.dumps(states))
    if queued:
        flush_outbox()
