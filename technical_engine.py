# technical_engine.py — 12 مؤشراً بتصويت منفصل
import pandas as pd
import numpy as np

def add_indicators(df):
    if "Volume" not in df.columns:
        df["Volume"] = 1.0
    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)

    for p in [20, 50, 200]:
        df[f"EMA_{p}"] = close.ewm(span=p, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["RSI"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))

    df["MACD"] = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    df["MACD_Signal"] = df["MACD"].ewm(span=9).mean()

    low14 = low.rolling(14).min()
    high14 = high.rolling(14).max()
    df["Stoch_K"] = 100 * (close - low14) / (high14 - low14).replace(0, np.nan)
    df["Stoch_D"] = df["Stoch_K"].rolling(3).mean()

    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df["BB_Upper"] = sma20 + 2 * std20
    df["BB_Lower"] = sma20 - 2 * std20
    df["BB_Width"] = (df["BB_Upper"] - df["BB_Lower"]) / sma20

    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1/14, adjust=False).mean()

    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr_s = tr.ewm(alpha=1/14, adjust=False).mean()
    pdi = 100 * pd.Series(plus_dm, index=df.index).ewm(alpha=1/14, adjust=False).mean() / tr_s
    mdi = 100 * pd.Series(minus_dm, index=df.index).ewm(alpha=1/14, adjust=False).mean() / tr_s
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    df["ADX"] = dx.ewm(alpha=1/14, adjust=False).mean()
    df["+DI"] = pdi
    df["-DI"] = mdi

    hl2 = (high + low) / 2
    atr10 = tr.ewm(alpha=1/10, adjust=False).mean()
    fu = (hl2 + 3 * atr10).astype(float).values.copy()
    fd = (hl2 - 3 * atr10).astype(float).values.copy()
    cl = close.values.copy()
    n = len(df)
    st = np.zeros(n, dtype=float)
    d = np.ones(n, dtype=float)
    for i in range(1, n):
        if cl[i] > fu[i - 1]:
            d[i] = 1
        elif cl[i] < fd[i - 1]:
            d[i] = -1
        else:
            d[i] = d[i - 1]
            if d[i] == 1 and fd[i] < fd[i - 1]:
                fd[i] = fd[i - 1]
            if d[i] == -1 and fu[i] > fu[i - 1]:
                fu[i] = fu[i - 1]
        st[i] = fd[i] if d[i] == 1 else fu[i]
    df["Supertrend"] = st
    df["ST_Dir"] = d

    df["Tenkan"] = (high.rolling(9).max() + low.rolling(9).min()) / 2
    df["Kijun"] = (high.rolling(26).max() + low.rolling(26).min()) / 2

    price_high20 = close.rolling(20).max()
    rsi_high20 = df["RSI"].rolling(20).max()
    price_low20 = close.rolling(20).min()
    rsi_low20 = df["RSI"].rolling(20).min()
    df["RSI_Bear_Div"] = (close >= price_high20 * 0.999) & (df["RSI"] < rsi_high20 - 5)
    df["RSI_Bull_Div"] = (close <= price_low20 * 1.001) & (df["RSI"] > rsi_low20 + 5)

    tp = (high + low + close) / 3
    vol = df["Volume"].replace(0, np.nan).fillna(1)
    df["VWAP"] = (tp * vol).cumsum() / vol.cumsum()
    return df

def detect_candles(df):
    o = df["Open"]
    h = df["High"]
    l = df["Low"]
    c = df["Close"]
    body = (c - o).abs()
    upper = h - pd.concat([o, c], axis=1).max(axis=1)
    lower = pd.concat([o, c], axis=1).min(axis=1) - l
    return {
        "Doji": body <= (h - l) * 0.1,
        "Hammer": (lower > body * 2) & (upper < body * 0.5) & (c > o),
        "ShootingStar": (upper > body * 2) & (lower < body * 0.5) & (c < o),
        "BullishEngulfing": (c > o) & (c.shift() < o.shift()) & (c >= o.shift()) & (o <= c.shift()),
        "BearishEngulfing": (c < o) & (c.shift() > o.shift()) & (c <= o.shift()) & (o >= c.shift()),
    }

def market_regime(df):
    try:
        adx = float(df["ADX"].iloc[-1])
    except Exception:
        adx = 0.0
    if adx != adx:
        adx = 0.0
    try:
        bb_rank = float(df["BB_Width"].rank(pct=True).iloc[-1])
    except Exception:
        bb_rank = 0.5
    if bb_rank != bb_rank:
        bb_rank = 0.5
    trend = "اتجاه قوي" if adx > 25 else "اتجاه ضعيف" if adx > 20 else "سوق عرضي"
    vol = "تقلب عالٍ" if bb_rank > 0.8 else "تقلب منخفض" if bb_rank < 0.2 else "تقلب طبيعي"
    return {"trend": trend, "volatility": vol, "adx": adx}

def indicator_votes(df):
    if df is None or len(df) < 2:
        return [], 0.0, {"bull": 0, "bear": 0, "neutral": 0, "total": 0}
    latest = df.iloc[-1]

    def f(x):
        try:
            v = float(x)
            return v if v == v else 0.0
        except Exception:
            return 0.0

    votes = []

    def add(name, bull, bear, rb, rs, neutral="محايد"):
        if bull:
            votes.append({"name": name, "vote": 1, "reason": rb})
        elif bear:
            votes.append({"name": name, "vote": -1, "reason": rs})
        else:
            votes.append({"name": name, "vote": 0, "reason": neutral})

    e20 = f(latest.get("EMA_20"))
    e50 = f(latest.get("EMA_50"))
    e200 = f(latest.get("EMA_200"))
    add("اتجاه المتوسطات 20/50/200", e20 > e50 > e200, e20 < e50 < e200, "ترتيب صاعد", "ترتيب هابط")

    macd = f(latest.get("MACD"))
    sig = f(latest.get("MACD_Signal"))
    add("MACD", macd > sig, macd < sig, "فوق خط الإشارة", "تحت خط الإشارة")

    rsi = f(latest.get("RSI"))
    add("RSI(14)", rsi >= 55, rsi <= 45, f"{rsi:.1f} زخم إيجابي", f"{rsi:.1f} زخم سلبي", f"{rsi:.1f} محايد")

    k = f(latest.get("Stoch_K"))
    dd = f(latest.get("Stoch_D"))
    add("Stochastic", (k > dd and k < 80) or k <= 20, (k < dd and k > 20) or k >= 80, "تقاطع صاعد/تشبع بيعي", "تقاطع هابط/تشبع شرائي")

    close = f(latest.get("Close"))
    mid = (f(latest.get("BB_Upper")) + f(latest.get("BB_Lower"))) / 2
    add("Bollinger", close > mid, close < mid, "فوق الوسط", "تحت الوسط")

    adx = f(latest.get("ADX"))
    pdi = f(latest.get("+DI"))
    mdi = f(latest.get("-DI"))
    add("ADX/DI", adx > 20 and pdi > mdi, adx > 20 and mdi > pdi, f"ADX {adx:.1f} +DI غالب", f"ADX {adx:.1f} -DI غالب", "اتجاه ضعيف/عرضي")

    stdir = f(latest.get("ST_Dir"))
    add("Supertrend", stdir == 1, stdir == -1, "صاعد", "هابط")

    kij = f(latest.get("Kijun"))
    ten = f(latest.get("Tenkan"))
    add("Ichimoku", close > kij and ten > kij, close < kij and ten < kij, "فوق كيجون", "تحت كيجون", "متذبذب")

    vwap = f(latest.get("VWAP"))
    add("VWAP", close > vwap, close < vwap, "فوق VWAP", "تحت VWAP")

    pats = detect_candles(df)
    bull_pat = bool(pats["Hammer"].iloc[-1] or pats["BullishEngulfing"].iloc[-1])
    bear_pat = bool(pats["ShootingStar"].iloc[-1] or pats["BearishEngulfing"].iloc[-1])
    add("أنماط الشموع", bull_pat, bear_pat, "نمط انعكاسي صاعد", "نمط انعكاسي هابط")

    add("تباعد RSI", bool(latest.get("RSI_Bull_Div")), bool(latest.get("RSI_Bear_Div")), "تباعد صاعد", "تباعد هابط")

    if len(df) > 21:
        c20 = f(df["Close"].iloc[-21])
        add("الزخم (20 شمعة)", close > c20, close < c20, "صعود خلال 20 شمعة", "هبوط خلال 20 شمعة")

    bull = sum(1 for v in votes if v["vote"] > 0)
    bear = sum(1 for v in votes if v["vote"] < 0)
    neutral = len(votes) - bull - bear
    score = 0.0 if not votes else max(-100.0, min(100.0, (bull - bear) / len(votes) * 100))
    return votes, round(score, 1), {"bull": bull, "bear": bear, "neutral": neutral, "total": len(votes)}

def analyze_timeframe(df):
    if df is None or df.empty or len(df) < 50:
        return None
    d = add_indicators(df.copy())
    votes, ind_score, ind_summary = indicator_votes(d)
    regime = market_regime(d)
    base = ind_score
    if regime["adx"] > 25:
        base = max(-100.0, min(100.0, base * 1.1))
    reasons = [f"{v['name']}: {v['reason']}" for v in votes if v["vote"] != 0][:8]
    return {
        "score": round(base, 1),
        "reasons": reasons,
        "regime": regime,
        "latest": d.iloc[-1],
        "df": d,
        "votes": votes,
        "ind_summary": ind_summary,
    }
