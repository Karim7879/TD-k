# accuracy.py — دقة الإشارات من الصفقات المغلقة
def summarize(signals):
    done = [s for s in signals if s.get("state") in ("tp2_hit", "sl_hit", "expired")]
    wins = sum(s["state"] == "tp2_hit" for s in done)
    losses = sum(s["state"] == "sl_hit" for s in done)
    rs = []
    for s in done:
        entry, sl = float(s["entry"]), float(s["stop_loss"])
        risk = abs(entry - sl) / entry * 100
        if risk and s.get("final_pnl_pct") is not None:
            rs.append(float(s["final_pnl_pct"]) / risk)
    return {"الصفقات": len(done), "رابحة": wins, "خاسرة": losses,
            "منتهية": len(done) - wins - losses,
            "نسبة النجاح %": round(wins / (wins + losses) * 100, 1) if wins + losses else None,
            "متوسط R": round(sum(rs) / len(rs), 2) if rs else None}

def _bucket(s):
    c = float(s.get("confidence") or 0)
    return "70-79" if 70 <= c < 80 else "80-89" if 80 <= c < 90 else "90+" if c >= 90 else "<70"

def group(signals, key):
    fn = _bucket if key == "score" else lambda s: s.get("symbol", "XAUUSD")
    groups = {}
    for s in signals:
        groups.setdefault(fn(s), []).append(s)
    return [{"المجموعة": k, **summarize(v)} for k, v in sorted(groups.items())]
