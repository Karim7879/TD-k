# store.py — عمليات قاعدة البيانات الحساسة: أي فشل يرفع خطأ ولا يُخفى
import json
from datetime import datetime, timezone
from db import client

OPEN_STATES = ["open", "tp1_hit"]
CLOSED_STATES = ["tp2_hit", "sl_hit", "expired", "cancelled"]

def _db():
    c = client()
    if not c:
        raise RuntimeError("Supabase غير متصلة")
    return c

def get_signal_events(signal_id):
    res = (_db().table("signal_events").select("*").eq("signal_id", signal_id)
           .order("created_at", desc=False).execute())
    return res.data or []

def cancel_signal(signal_id, note="cancelled by operator"):
    """يُلغى إشارة ما زالت مفتوحة؛ التكرار محمي بتحديث الحالة الحالية فقط."""
    c = _db()
    row = c.table("signals").select("*").eq("id", signal_id).execute()
    if not row.data:
        return False
    sig = row.data[0]
    if sig["state"] not in OPEN_STATES:
        return False
    side = 1 if sig["direction"] == "buy" else -1
    entry = float(sig["entry"])
    upd = {"state": "cancelled", "state_changed_at": _now(), "closed_at": _now(),
           "final_pnl_pct": 0}
    res = (c.table("signals").update(upd)
           .eq("id", signal_id).eq("state", sig["state"]).execute())
    if not res.data:
        return False
    try:
        c.table("signal_events").insert({
            "signal_id": signal_id, "event_type": "cancelled",
            "price": entry, "note": note,
        }).execute()
    except Exception as e:
        print("signal_events cancelled:", e)
    return True

def _now():
    return datetime.now(timezone.utc).isoformat()

def get_open_signals():
    """لا ترجع قائمة فارغة عند الفشل، حتى لا تُفتح صفقات مكررة."""
    res = (_db().table("signals").select("*")
           .in_("state", OPEN_STATES).order("created_at").execute())
    return res.data or []

def get_recent_closed_signals(limit=50):
    res = (_db().table("signals").select("*")
           .in_("state", CLOSED_STATES)
           .order("closed_at", desc=True).limit(limit).execute())
    return res.data or []

def transition_signal(sig, state, price, note=""):
    """يغير الحالة فقط إذا لم تتغير منذ قراءتها. يرجع True عند النجاح."""
    c = _db()
    upd = {"state": state, "state_changed_at": _now()}
    if state in CLOSED_STATES:
        side = 1 if sig["direction"] == "buy" else -1
        entry = float(sig["entry"])
        upd["closed_at"] = _now()
        upd["final_pnl_pct"] = round(side * (price - entry) / entry * 100, 2)
    res = (c.table("signals").update(upd)
           .eq("id", sig["id"]).eq("state", sig["state"]).execute())
    if not res.data:
        return False
    try:  # سجل الأحداث ثانوي: فشله لا يلغي التغيير
        c.table("signal_events").insert({
            "signal_id": sig["id"], "event_type": state,
            "price": float(price), "note": note,
        }).execute()
    except Exception as e:
        print("signal_events:", type(e).__name__)
    return True

def load_outbox():
    res = _db().table("system_meta").select("value").eq("key", "outbox").execute()
    return json.loads(res.data[0]["value"]) if res.data else []

def save_outbox(items):
    _db().table("system_meta").upsert({
        "key": "outbox", "value": json.dumps(items, ensure_ascii=False),
        "updated_at": _now(),
    }).execute()
