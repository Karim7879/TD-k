# health.py — فحوصات صحة مركزية (Supabase/Telegram/النبضة/المحركات)
from datetime import datetime, timezone


def _age_minutes(iso):
    try:
        if not iso:
            return None
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).total_seconds() / 60
    except (TypeError, ValueError):
        return None


def supabase_status():
    try:
        from db import client
        return client() is not None
    except Exception:
        return False


def telegram_status():
    try:
        from notifier import check_telegram
        return check_telegram()
    except Exception as e:
        return False, type(e).__name__


def heartbeat_status():
    try:
        from db import load_json
        beat = load_json("heartbeat")
    except Exception:
        beat = None
    if not beat:
        return {"ok": False, "age_minutes": None, "time": None, "errors": {}}
    age = _age_minutes(beat.get("time"))
    return {
        "ok": age is not None and age <= 20,
        "age_minutes": None if age is None else round(age, 1),
        "time": beat.get("time"),
        "errors": beat.get("errors") or {},
    }


def last_gate_status():
    try:
        from db import load_json
        snap = load_json("snapshot_XAUUSD") or {}
        return snap.get("gate") or {"accepted": None, "reason_code": "unknown"}
    except Exception:
        return {"accepted": None, "reason_code": "unavailable"}


def collect_health(res=None, meta=None):
    """حالة صحة مجمّعة للوحة Streamlit وصيانة GitHub Actions."""
    supabase_ok = supabase_status()
    telegram_ok, telegram_detail = telegram_status()
    beat = heartbeat_status()
    gate = last_gate_status()
    problems = []
    if not supabase_ok:
        problems.append("Supabase غير متصل")
    if not telegram_ok:
        problems.append(f"Telegram غير متصل: {telegram_detail}")
    if not beat["ok"]:
        problems.append("المراقبة لا تُحدّث النبضة" if beat["time"] else "لا توجد نبضة مراقبة")
    for symbol, error in (beat.get("errors") or {}).items():
        problems.append(f"{symbol}: {error}")
    if res is not None and not res.get("ok"):
        problems.append("Gate/المحرك يعيد خطأ")

    engines = []
    if res and res.get("ok"):
        engines = [{"name": e.get("name"), "score": e.get("score"),
                    "stance": e.get("stance"), "ok": e.get("score") is not None}
                   for e in res.get("engines", [])]

    last_update = None
    if meta and meta.get("live_time"):
        last_update = meta["live_time"]
    elif beat.get("time"):
        last_update = beat["time"]

    return {
        "ok": not problems,
        "supabase": supabase_ok,
        "telegram": {"ok": telegram_ok, "detail": telegram_detail},
        "heartbeat": beat,
        "last_gate": gate,
        "last_update": last_update,
        "engines": engines,
        "problems": problems,
    }