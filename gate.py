# gate.py — البوابة الوحيدة لإصدار الإشارات (monitor + bot + pages)
import logging
from datetime import datetime, timezone

import consensus_engine
import data_quality
from market_hours import market_is_open

log = logging.getLogger("tdk.gate")


def _now():
    return datetime.now(timezone.utc).isoformat()


def _blocked(base, reasons, closed=None):
    """قرار رفض موحّد: لا plan ولا إشارة عند أي رفض."""
    base = dict(base or {})
    reason_text = "؛ ".join(r["message"] for r in reasons)
    out = {
        "ok": True,
        "symbol": base.get("symbol"),
        "kind": base.get("kind"),
        "decimals": base.get("decimals", 2),
        "decision": "wait",
        "confidence": 0,
        "validation_score": 0,
        "validation_label": "محجوب",
        "validation_breakdown": [],
        "validation_reject": reason_text,
        "reject": reason_text,
        "total": 0,
        "bull_weight": 0,
        "bear_weight": 0,
        "engines": [],
        "tf_results": {},
        "smc": {},
        "plan": None,
        "live_price": base.get("live_price"),
        "news": base.get("news"),
        "gate": {
            "accepted": False,
            "reason_code": reasons[0]["code"] if reasons else "rejected",
            "reasons": reasons,
            "checked_at": _now(),
            "data_quality": "rejected" if closed is not None else "unavailable",
        },
        "closed": any(reason["code"] == "market_closed" for reason in reasons),
    }
    return out


def evaluate(data, meta, *args, **kwargs):
    """تقييم واحد يمر عبر جودة البيانات وساعات السوق قبل أي محرك.

    يرجع قرار wait موثقاً عبر gate عند رفض السوق أو البيانات. أخطاء المحرك
    تبقى ok=False. لا يُصدر plan إلا عند القبول.
    """
    data = data or {}
    meta = meta or {}
    reasons = []

    if not market_is_open(meta):
        reasons.append({"code": "market_closed", "message": "السوق مغلق"})
        log.warning("gate.rejected", extra={"event": "gate.rejected", "reason_code": "market_closed",
                                            "reason": reasons[0]["message"], "symbol": meta.get("symbol")})
        return _blocked(meta, reasons)

    closed, issues = data_quality.audit(data, meta)
    if issues:
        log.warning("gate.rejected", extra={"event": "gate.rejected", "reason_code": issues[0]["code"],
                                            "reason": "؛ ".join(i["message"] for i in issues),
                                            "symbol": meta.get("symbol")})
        return _blocked(meta, issues, closed=closed)

    res = consensus_engine.evaluate(closed, meta, *args, **kwargs)
    if not res.get("ok"):
        reasons.append({"code": "engine_error",
                        "message": res.get("error") or "فشل محرك القرار"})
        log.warning("gate.rejected", extra={"event": "gate.rejected", "reason_code": "engine_error",
                                            "reason": reasons[0]["message"],
                                            "symbol": meta.get("symbol")})
        out = _blocked(res, reasons, closed=closed)
        out["ok"] = False
        return out

    out = dict(res)
    out["gate"] = {
        "accepted": True,
        "reason_code": "accepted",
        "reasons": [],
        "checked_at": _now(),
        "data_quality": "clean",
        "decision": out.get("decision"),
    }
    log.info("gate.accepted", extra={"event": "gate.accepted", "reason_code": "accepted",
                                     "symbol": meta.get("symbol"),
                                     "decision": out.get("decision"),
                                     "score": out.get("validation_score")})
    return out