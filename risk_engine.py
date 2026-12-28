# risk_engine.py
def kelly_fraction(win_rate, win_loss_ratio, fraction=0.25):
    if win_loss_ratio <= 0:
        return 0.0
    k = win_rate - (1 - win_rate) / win_loss_ratio
    return max(0.0, k * fraction)

def build_trade_plan(entry, atr, direction, confidence, account_balance=10000, risk_pct=1.0):
    entry = float(entry)
    atr = float(atr) if atr and float(atr) > 0 else entry * 0.003
    sl_dist = 1.5 * atr
    if direction == "buy":
        sl = entry - sl_dist
        tp1 = entry + 2 * sl_dist
        tp2 = entry + 3 * sl_dist
    else:
        sl = entry + sl_dist
        tp1 = entry - 2 * sl_dist
        tp2 = entry - 3 * sl_dist
    eff = risk_pct * (1.5 if confidence >= 80 else 1.0 if confidence >= 65 else 0.5)
    risk_amount = account_balance * eff / 100
    units = risk_amount / sl_dist if sl_dist > 0 else 0.0
    leverage = "1:100" if confidence >= 80 else "1:50" if confidence >= 65 else "1:20"
    kelly = kelly_fraction(confidence / 100.0, 2.0, 0.25)
    return {
        "entry": round(entry, 2),
        "stop_loss": round(sl, 2),
        "take_profit_1": round(tp1, 2),
        "take_profit_2": round(tp2, 2),
        "risk_per_unit": round(sl_dist, 2),
        "position_units": round(units, 3),
        "risk_amount": round(risk_amount, 2),
        "leverage": leverage,
        "kelly_fraction": round(kelly, 3),
        "effective_risk_pct": round(eff, 2),
    }
