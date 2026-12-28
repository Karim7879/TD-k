
# risk_engine.py
import numpy as np

def kelly_fraction(win_rate, win_loss_ratio, fraction=0.25):
    """
    نسبة كيلي الجزئية.
    fraction: 0.25 = ربع كيلي (متحفظ)، 0.5 = نصف كيلي.
    """
    if win_loss_ratio <= 0:
        return 0.0
    kelly = win_rate - (1 - win_rate) / win_loss_ratio
    return max(0.0, kelly * fraction)

def build_trade_plan(entry, atr, direction, confidence, account_balance=10000, risk_pct=1.0):
    """
    بناء خطة الصفقة.
    direction: "buy" أو "sell"
    confidence: 0-100
    """
    # وقف الخسارة: 1.5 * ATR
    sl_distance = 1.5 * atr
    if direction == "buy":
        stop_loss = entry - sl_distance
        risk_per_unit = sl_distance
        tp1 = entry + 2 * risk_per_unit
        tp2 = entry + 3 * risk_per_unit
    else:
        stop_loss = entry + sl_distance
        risk_per_unit = sl_distance
        tp1 = entry - 2 * risk_per_unit
        tp2 = entry - 3 * risk_per_unit
    
    # نسبة الثقة تؤثر على نسبة المخاطرة المسموحة
    if confidence >= 80:
        effective_risk_pct = risk_pct * 1.5
    elif confidence >= 65:
        effective_risk_pct = risk_pct
    else:
        effective_risk_pct = risk_pct * 0.5
    
    risk_amount = account_balance * (effective_risk_pct / 100)
    
    # حجم المركز بوحدات الذهب (أونصة)
    position_units = risk_amount / risk_per_unit
    
    # الرافعة المالية المقترحة
    if confidence >= 80:
        leverage = "1:100"
    elif confidence >= 65:
        leverage = "1:50"
    else:
        leverage = "1:20"
    
    # نسبة كيلي (تقديرية بناءً على الثقة)
    win_rate_est = confidence / 100.0
    win_loss_ratio = 2.0  # هدف 1:2
    kelly = kelly_fraction(win_rate_est, win_loss_ratio, fraction=0.25)
    
    return {
        "entry": entry,
        "stop_loss": stop_loss,
        "take_profit_1": tp1,
        "take_profit_2": tp2,
        "risk_reward_1": 2.0,
        "risk_reward_2": 3.0,
        "position_units": position_units,
        "risk_amount": risk_amount,
        "leverage": leverage,
        "kelly_fraction": kelly,
        "effective_risk_pct": effective_risk_pct,
    }
