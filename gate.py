# gate.py — نفس حماية المراقب للوحة والبوت
import consensus_engine
import data_quality
from monitor import market_is_open


def evaluate(data, meta, *args, **kwargs):
    closed, issues = data_quality.check(data, meta)
    if not market_is_open(meta):
        reason = "السوق مغلق"
    elif issues:
        reason = "جودة البيانات: " + "، ".join(issues)
    else:
        reason = ""
    res = consensus_engine.evaluate(closed, meta, *args, **kwargs)
    if reason and res.get("ok"):
        res.update(decision="wait", plan=None, confidence=0, validation_score=0,
                   validation_label="محجوب", validation_breakdown={},
                   validation_reject=reason, reject=reason)
    return res
