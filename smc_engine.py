# smc_engine.py — Smart Money Concepts: Order Blocks + FVG + BOS + Sweeps
import pandas as pd
import numpy as np

def find_swings(df, lookback=3):
    highs = df["High"].values
    lows = df["Low"].values
    n = len(df)
    sh, sl = [], []
    for i in range(lookback, n - lookback):
        if highs[i] == highs[i - lookback:i + lookback + 1].max():
            sh.append((i, float(highs[i])))
        if lows[i] == lows[i - lookback:i + lookback + 1].min():
            sl.append((i, float(lows[i])))
    return sh, sl

def detect_order_blocks(df, lookback=30):
    """آخر شمعة معاكسة قبل اندفاع قوي."""
    sub = df.tail(lookback + 3).copy()
    if len(sub) < 5:
        return []
    body = (sub["Close"] - sub["Open"]).abs()
    rng = (sub["High"] - sub["Low"]).replace(0, np.nan)
    ratio = body / rng
    obs = []
    for i in range(len(sub) - 1):
        o0, c0 = float(sub["Open"].iloc[i]), float(sub["Close"].iloc[i])
        h0, l0 = float(sub["High"].iloc[i]), float(sub["Low"].iloc[i])
        o1, c1 = float(sub["Open"].iloc[i + 1]), float(sub["Close"].iloc[i + 1])
        h1, l1 = float(sub["High"].iloc[i + 1]), float(sub["Low"].iloc[i + 1])
        r1 = float(ratio.iloc[i + 1]) if not pd.isna(ratio.iloc[i + 1]) else 0
        if c0 < o0 and c1 > h0 and r1 > 0.55:
            obs.append({"type": "bullish", "top": h0, "bottom": l0,
                        "idx": sub.index[i], "strength": round(r1 * 100, 1)})
        elif c0 > o0 and c1 < l0 and r1 > 0.55:
            obs.append({"type": "bearish", "top": h0, "bottom": l0,
                        "idx": sub.index[i], "strength": round(r1 * 100, 1)})
    return obs

def detect_fvg(df, lookback=30):
    """Fair Value Gaps — فجوة بين قمة شمعة وقاع شمعة بعدها بشمعة."""
    sub = df.tail(lookback + 3)
    if len(sub) < 4:
        return []
    fvgs = []
    for i in range(1, len(sub) - 1):
        prev_h = float(sub["High"].iloc[i - 1])
        next_l = float(sub["Low"].iloc[i + 1])
        prev_l = float(sub["Low"].iloc[i - 1])
        next_h = float(sub["High"].iloc[i + 1])
        if next_l > prev_h:
            fvgs.append({"type": "bullish", "top": next_l, "bottom": prev_h, "idx": sub.index[i]})
        elif prev_l > next_h:
            fvgs.append({"type": "bearish", "top": prev_l, "bottom": next_h, "idx": sub.index[i]})
    return fvgs

def detect_bos_choch(df, lookback=60):
    if df is None or len(df) < lookback:
        return {"bos": None, "choch": None}
    sub = df.tail(lookback)
    sh, sl = find_swings(sub, 3)
    if not sh or not sl:
        return {"bos": None, "choch": None}
    last_high_price = sh[-1][1]
    last_low_price = sl[-1][1]
    last_close = float(sub["Close"].iloc[-1])
    last_high = float(sub["High"].iloc[-1])
    last_low = float(sub["Low"].iloc[-1])
    bos = None
    choch = None
    if last_high > last_high_price:
        if len(sh) >= 2 and sh[-1][1] > sh[-2][1]:
            bos = "bullish"
        else:
            choch = "bullish"
    if last_low < last_low_price:
        if len(sl) >= 2 and sl[-1][1] < sl[-2][1]:
            bos = "bearish"
        else:
            choch = "bearish"
    return {"bos": bos, "choch": choch}

def detect_liquidity_sweep(df, lookback=20):
    sub = df.tail(lookback + 2)
    if len(sub) < 4:
        return None
    recent_high = float(sub["High"].iloc[:-2].max())
    recent_low = float(sub["Low"].iloc[:-2].min())
    last = sub.iloc[-1]
    lh = float(last["High"]); ll = float(last["Low"]); lc = float(last["Close"])
    if ll < recent_low and lc > recent_low:
        return {"type": "bullish", "level": recent_low, "close": lc}
    if lh > recent_high and lc < recent_high:
        return {"type": "bearish", "level": recent_high, "close": lc}
    return None

def analyze_smc(df, live_price=None):
    if df is None or len(df) < 50:
        return {"score": 0, "reasons": [], "obs": [], "fvgs": [], "bos": None, "sweep": None}
    obs = detect_order_blocks(df)
    fvgs = detect_fvg(df)
    bc = detect_bos_choch(df)
    sweep = detect_liquidity_sweep(df)
    price = float(live_price) if live_price else float(df["Close"].iloc[-1])
    score = 0
    reasons = []
    # Order Blocks
    for ob in obs[-3:]:
        tol = 0.1 * (ob["top"] - ob["bottom"])  # هامش من حجم المنطقة نفسها
        if ob["type"] == "bullish" and ob["bottom"] <= price <= ob["top"] + tol:
            score += 30
            reasons.append(f"🟢 السعر داخل Order Block صاعد [{ob['bottom']:.6g} - {ob['top']:.6g}]")
            break
        if ob["type"] == "bearish" and ob["bottom"] - tol <= price <= ob["top"]:
            score -= 30
            reasons.append(f"🔴 السعر داخل Order Block هابط [{ob['bottom']:.6g} - {ob['top']:.6g}]")
            break
    # FVG
    for fvg in fvgs[-3:]:
        if fvg["type"] == "bullish" and fvg["bottom"] <= price <= fvg["top"]:
            score += 25
            reasons.append(f"🟢 السعر يملأ FVG صاعد [{fvg['bottom']:.6g} - {fvg['top']:.6g}]")
            break
        if fvg["type"] == "bearish" and fvg["bottom"] <= price <= fvg["top"]:
            score -= 25
            reasons.append(f"🔴 السعر يملأ FVG هابط [{fvg['bottom']:.6g} - {fvg['top']:.6g}]")
            break
    # BOS/CHoCH
    if bc["bos"] == "bullish":
        score += 20; reasons.append("🟢 Break of Structure صاعد (استمرار)")
    elif bc["bos"] == "bearish":
        score -= 20; reasons.append("🔴 Break of Structure هابط (استمرار)")
    if bc["choch"] == "bullish":
        score += 25; reasons.append("🟢 Change of Character — بداية انعكاس صاعد")
    elif bc["choch"] == "bearish":
        score -= 25; reasons.append("🔴 Change of Character — بداية انعكاس هابط")
    # Liquidity Sweep
    if sweep:
        if sweep["type"] == "bullish":
            score += 25; reasons.append(f"🟢 Liquidity Sweep صاعد (اقتناص سيولة عند {sweep['level']:.6g})")
        else:
            score -= 25; reasons.append(f"🔴 Liquidity Sweep هابط (اقتناص سيولة عند {sweep['level']:.6g})")
    return {
        "score": max(-100, min(100, score)),
        "reasons": reasons,
        "obs": obs[-3:],
        "fvgs": fvgs[-3:],
        "bos": bc.get("bos"),
        "choch": bc.get("choch"),
        "sweep": sweep,
    }
