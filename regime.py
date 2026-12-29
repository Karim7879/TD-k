# regime.py — كشف نظام السوق وتوافق الأطر الزمنية
import numpy as np

TF_WEIGHTS = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}

def detect_regime(df, n=20):
    """Efficiency Ratio للاتجاه + مئين التقلب."""
    if df is None or len(df) < 60:
        return None
    c = df["Close"].astype(float)
    move = c.iloc[-1] - c.iloc[-n - 1]
    path = c.diff().abs().iloc[-n:].sum()
    er = float(abs(move) / path) if path else 0.0
    vol = c.pct_change().rolling(n).std().dropna()
    pct = float((vol <= vol.iloc[-1]).mean())
    direction = int(np.sign(move)) if er >= 0.3 else 0
    name = {1: "اتجاه صاعد", -1: "اتجاه هابط", 0: "عرضي"}[direction]
    if pct > 0.85:
        name += " بتقلب مرتفع"
    return {"name": name, "direction": direction, "efficiency": round(er, 2), "vol_percentile": round(pct, 2)}

def multi_timeframe(data):
    frames = {tf: r for tf in TF_WEIGHTS if (r := detect_regime(data.get(tf)))}
    total = sum(TF_WEIGHTS[t] for t in frames)
    score = sum(TF_WEIGHTS[t] * r["direction"] * r["efficiency"] for t, r in frames.items())
    score = 100 * score / total if total else 0.0
    dirs = {r["direction"] for r in frames.values()}
    return {"frames": frames, "score": round(score, 1), "conflict": {1, -1} <= dirs}
