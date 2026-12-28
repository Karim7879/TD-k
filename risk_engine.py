
import numpy as np

def kelly_fraction(win_rate, win_loss_ratio, fraction=0.25):
    if win_loss_ratio <= 0: return 0.0
    kelly = win_rate - (1 - win_rate) / win_loss_ratio
    return max(0.0, kelly * fraction)

def build_trade_plan(entry, atr, direction, confidence, account_balance=10000, risk_pct=1.0):
    sl_distance = 1.5 * atr
    if direction == "buy":
        stop_loss, risk_per_unit = entry - sl_distance, sl_distance
        tp1, tp2 = entry + 2 * risk_per_unit, entry + 3 * risk_per_unit
    else:
        stop_loss, risk_per_unit = entry + sl_distance, sl_distance
        tp1, tp2 = entry - 2 * risk_per_unit, entry - 3 * risk_per_unit
    effective_risk_pct = risk_pct * 1.5 if confidence >= 80 else risk_pct if confidence >= 65 else risk_pct * 0.5
    risk_amount = account_balance * (effective_risk_pct / 100)
    position_units = risk_amount / risk_per_unit
    leverage = "1:100" if confidence >= 80 else "1:50" if confidence >= 65 else "1:20"
    win_rate_est, win_loss_ratio = confidence / 100.0, 2.0
    kelly = kelly_fraction(win_rate_est, win_loss_ratio, fraction=0.25)
    return {
        "entry": entry, "stop_loss": stop_loss, "take_profit_1": tp1, "take_profit_2": tp2,
        "risk_reward_1": 2.0, "risk_reward_2": 3.0, "position_units": position_units,
        "risk_amount": risk_amount, "leverage": leverage, "kelly_fraction": kelly,
        "effective_risk_pct": effective_risk_pct
    }
