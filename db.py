# db.py — طبقة Supabase (محدّث: trial_ends_at صريح عند الإنشاء)
import json
from datetime import datetime, timedelta, timezone
from config import SUPABASE_URL, SUPABASE_SERVICE_KEY, TRIAL_DAYS

_client = None

def client():
    global _client
    if _client is None:
        if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
            return None
        try:
            from supabase import create_client
            _client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
        except Exception as e:
            print("Supabase init error:", e)
            return None
    return _client

def _now():
    return datetime.now(timezone.utc)

def _parse_iso(s):
    try:
        if not s:
            return None
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None

# ---------- USERS ----------
def get_or_create_user(telegram_id, username=""):
    c = client()
    if not c:
        return None
    try:
        tid = str(telegram_id)
        res = c.table("users").select("*").eq("telegram_id", tid).execute()
        if res.data:
            u = res.data[0]
            # إصلاح ذاتي: إذا كانت trial_ends_at فارغة، امنحه 7 أيام
            if not u.get("is_owner") and not u.get("trial_ends_at"):
                trial_end = (_now() + timedelta(days=TRIAL_DAYS)).isoformat()
                c.table("users").update({"trial_ends_at": trial_end}).eq("id", u["id"]).execute()
                u["trial_ends_at"] = trial_end
            return u
        # مستخدم جديد: امنحه 7 أيام صراحةً
        trial_end = (_now() + timedelta(days=TRIAL_DAYS)).isoformat()
        row = {
            "telegram_id": tid,
            "username": username,
            "trial_ends_at": trial_end,
        }
        res = c.table("users").insert(row).execute()
        return res.data[0] if res.data else None
    except Exception as e:
        print("get_or_create_user:", e)
        return None

def is_owner(telegram_id):
    c = client()
    if not c:
        return False
    try:
        res = c.table("users").select("is_owner").eq("telegram_id", str(telegram_id)).execute()
        return bool(res.data and res.data[0].get("is_owner"))
    except Exception:
        return False

def has_active_access(telegram_id):
    c = client()
    if not c:
        return False
    try:
        res = c.table("users").select("*").eq("telegram_id", str(telegram_id)).execute()
        if not res.data:
            return False
        u = res.data[0]
        if u.get("is_owner"):
            return True
        te = _parse_iso(u.get("trial_ends_at"))
        if te and te > _now():
            return True
        subs = c.table("subscriptions").select("*").eq("user_id", u["id"]).eq("status", "active").execute()
        for s in (subs.data or []):
            ee = _parse_iso(s.get("ends_at"))
            if ee and ee > _now():
                return True
        return False
    except Exception as e:
        print("has_active_access:", e)
        return False

def subscription_status(telegram_id):
    c = client()
    if not c:
        return {"type": "unknown"}
    try:
        res = c.table("users").select("*").eq("telegram_id", str(telegram_id)).execute()
        if not res.data:
            return {"type": "new"}
        u = res.data[0]
        if u.get("is_owner"):
            return {"type": "owner"}
        te = _parse_iso(u.get("trial_ends_at"))
        if te and te > _now():
            return {"type": "trial", "days_left": (te - _now()).days}
        subs = c.table("subscriptions").select("*").eq("user_id", u["id"]).eq("status", "active").execute()
        for s in (subs.data or []):
            ee = _parse_iso(s.get("ends_at"))
            if ee and ee > _now():
                return {"type": "paid", "days_left": (ee - _now()).days}
        return {"type": "expired"}
    except Exception:
        return {"type": "error"}

# ---------- SIGNALS ----------
def create_signal(symbol, direction, entry, sl, tp1, tp2, engines, engine_summary,
                  confidence, smc_data=None, market_regime=None, session=None):
    c = client()
    if not c:
        return None
    try:
        row = {
            "symbol": symbol, "direction": direction,
            "entry": float(entry), "stop_loss": float(sl),
            "take_profit_1": float(tp1), "take_profit_2": float(tp2),
            "engines": engines, "engine_summary": engine_summary,
            "confidence": float(confidence), "state": "open",
            "smc_data": smc_data, "market_regime": market_regime, "session": session,
        }
        res = c.table("signals").insert(row).execute()
        return res.data[0]["id"] if res.data else None
    except Exception as e:
        print("create_signal:", e)
        return None

def get_open_signals():
    c = client()
    if not c:
        return []
    try:
        res = (c.table("signals").select("*")
               .in_("state", ["open", "tp1_hit"])
               .order("created_at", desc=False).execute())
        return res.data or []
    except Exception as e:
        print("get_open_signals:", e)
        return []

def update_signal_state(signal_id, state, price, note=""):
    c = client()
    if not c:
        return
    try:
        row = c.table("signals").select("*").eq("id", signal_id).execute()
        if not row.data:
            return
        sig = row.data[0]
        entry = float(sig["entry"])
        d = sig["direction"]
        pnl_pct = ((price - entry) / entry * 100.0) if d == "buy" else ((entry - price) / entry * 100.0)
        upd = {"state": state, "state_changed_at": _now().isoformat()}
        if state in ("tp2_hit", "sl_hit", "expired"):
            upd["closed_at"] = _now().isoformat()
            upd["final_pnl_pct"] = round(pnl_pct, 2)
        c.table("signals").update(upd).eq("id", signal_id).execute()
        c.table("signal_events").insert({
            "signal_id": signal_id, "event_type": state,
            "price": float(price), "note": note,
        }).execute()
    except Exception as e:
        print("update_signal_state:", e)

def get_recent_closed_signals(limit=50):
    c = client()
    if not c:
        return []
    try:
        res = (c.table("signals").select("*")
               .in_("state", ["tp2_hit", "sl_hit", "expired"])
               .order("closed_at", desc=True).limit(limit).execute())
        return res.data or []
    except Exception:
        return []

def get_stats():
    closed = get_recent_closed_signals(limit=200)
    if not closed:
        return {"total": 0, "wins": 0, "losses": 0, "expired": 0,
                "win_rate": 0.0, "avg_pnl": 0.0}
    wins = sum(1 for s in closed if s["state"] == "tp2_hit")
    losses = sum(1 for s in closed if s["state"] == "sl_hit")
    expired = sum(1 for s in closed if s["state"] == "expired")
    decided = wins + losses
    win_rate = (wins / decided * 100.0) if decided > 0 else 0.0
    pnls = [float(s.get("final_pnl_pct") or 0) for s in closed if s.get("final_pnl_pct") is not None]
    avg_pnl = sum(pnls) / len(pnls) if pnls else 0.0
    return {
        "total": len(closed), "wins": wins, "losses": losses, "expired": expired,
        "win_rate": round(win_rate, 1), "avg_pnl": round(avg_pnl, 2),
    }

# ---------- META ----------
def get_meta(key):
    c = client()
    if not c:
        return None
    try:
        res = c.table("system_meta").select("value").eq("key", key).execute()
        return res.data[0]["value"] if res.data else None
    except Exception:
        return None

def set_meta(key, value):
    c = client()
    if not c:
        return
    try:
        c.table("system_meta").upsert({
            "key": key, "value": str(value), "updated_at": _now().isoformat()
        }).execute()
    except Exception as e:
        print("set_meta:", e)

# ---------- SNAPSHOTS (ذاكرة المراقب) ----------
def save_json(key, obj):
    """على عكس set_meta: يرفع الخطأ حتى لا يفشل المراقب بصمت."""
    c = client()
    if not c:
        raise RuntimeError("Supabase غير متصلة")
    c.table("system_meta").upsert({
        "key": key, "value": json.dumps(obj, ensure_ascii=False, default=float),
        "updated_at": _now().isoformat()
    }).execute()

def load_json(key):
    v = get_meta(key)
    try:
        return json.loads(v) if v else None
    except ValueError:
        return None

# ---------- BACKTEST ----------
def save_backtest(period_start, period_end, total, wins, losses, expired,
                  win_rate, avg_pnl, max_dd, profit_factor, details):
    c = client()
    if not c:
        return None
    try:
        row = {
            "period_start": period_start, "period_end": period_end,
            "total_signals": total, "wins": wins, "losses": losses, "expired": expired,
            "win_rate": win_rate, "avg_pnl_pct": avg_pnl,
            "max_drawdown_pct": max_dd, "profit_factor": profit_factor,
            "details": details,
        }
        res = c.table("backtest_runs").insert(row).execute()
        return res.data[0]["id"] if res.data else None
    except Exception as e:
        print("save_backtest:", e)
        return None

# ---------- PAYMENTS ----------
def create_payment_request(user_id, plan_id, amount, tx_hash, method="usdt_trc20"):
    c = client()
    if not c:
        return None
    try:
        res = c.table("payment_requests").insert({
            "user_id": user_id, "plan_id": plan_id,
            "amount_usdt": amount, "tx_hash": tx_hash,
            "status": "pending", "method": method,
        }).execute()
        return res.data[0]["id"] if res.data else None
    except Exception as e:
        print("create_payment_request:", e)
        return None

def _reviewer_id(c, telegram_id):
    """reviewed_by يشير إلى users.id وليس إلى رقم تيليغرام."""
    res = c.table("users").select("id").eq("telegram_id", str(telegram_id)).execute()
    return res.data[0]["id"] if res.data else None

def _claim_payment(c, payment_id, status, reviewed_by):
    """يغير الحالة فقط إذا كانت الدفعة معلقة، فلا تُعالج مرتين."""
    res = (c.table("payment_requests")
           .update({"status": status, "reviewed_by": _reviewer_id(c, reviewed_by)})
           .eq("id", payment_id).eq("status", "pending").execute())
    return res.data[0] if res.data else None

def approve_payment(payment_id, reviewed_by):
    c = client()
    if not c:
        return False
    try:
        req = _claim_payment(c, payment_id, "approved", reviewed_by)
        if not req:
            return False
        try:
            plan = c.table("plans").select("*").eq("id", req["plan_id"]).execute().data[0]
            ends = (_now() + timedelta(days=plan["duration_days"])).isoformat()
            c.table("subscriptions").insert({
                "user_id": req["user_id"], "plan_id": req["plan_id"],
                "ends_at": ends, "status": "active",
            }).execute()
        except Exception:
            # فشل إنشاء الاشتراك: أعد الدفعة إلى المعلقة
            c.table("payment_requests").update({"status": "pending"}).eq("id", payment_id).execute()
            raise
        return True
    except Exception as e:
        print("approve_payment:", e)
        return False

def reject_payment(payment_id, reviewed_by):
    c = client()
    if not c:
        return False
    try:
        return bool(_claim_payment(c, payment_id, "rejected", reviewed_by))
    except Exception as e:
        print("reject_payment:", e)
        return False
