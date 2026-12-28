
# technical_engine.py
import pandas as pd
import numpy as np

# ---------- المؤشرات ----------
def add_indicators(df):
    close, high, low, volume = df["Close"], df["High"], df["Low"], df["Volume"]
    
    # المتوسطات
    for p in [20, 50, 200]:
        df[f"EMA_{p}"] = close.ewm(span=p, adjust=False).mean()
    
    # RSI
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["RSI"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    
    # MACD
    df["MACD"] = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    df["MACD_Signal"] = df["MACD"].ewm(span=9).mean()
    
    # Stochastic
    low14 = low.rolling(14).min()
    high14 = high.rolling(14).max()
    df["Stoch_K"] = 100 * (close - low14) / (high14 - low14)
    df["Stoch_D"] = df["Stoch_K"].rolling(3).mean()
    
    # Bollinger
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df["BB_Upper"] = sma20 + 2 * std20
    df["BB_Lower"] = sma20 - 2 * std20
    df["BB_Width"] = (df["BB_Upper"] - df["BB_Lower"]) / sma20
    
    # ATR
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1/14, adjust=False).mean()
    
    # ADX
    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr_smooth = tr.ewm(alpha=1/14, adjust=False).mean()
    plus_di = 100 * pd.Series(plus_dm, index=df.index).ewm(alpha=1/14, adjust=False).mean() / tr_smooth
    minus_di = 100 * pd.Series(minus_dm, index=df.index).ewm(alpha=1/14, adjust=False).mean() / tr_smooth
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    df["ADX"] = dx.ewm(alpha=1/14, adjust=False).mean()
    df["+DI"] = plus_di
    df["-DI"] = minus_di
    
    # Ichimoku (مبسط)
    df["Tenkan"] = (high.rolling(9).max() + low.rolling(9).min()) / 2
    df["Kijun"] = (high.rolling(26).max() + low.rolling(26).min()) / 2
    
    return df

# ---------- أنماط الشموع (13 نمطًا) ----------
def detect_candles(df):
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]
    body = (c - o).abs()
    upper = h - pd.concat([o, c], axis=1).max(axis=1)
    lower = pd.concat([o, c], axis=1).min(axis=1) - l
    
    patterns = {}
    patterns["Doji"] = body <= (h - l) * 0.1
    patterns["Hammer"] = (lower > body * 2) & (upper < body * 0.5) & (c > o)
    patterns["ShootingStar"] = (upper > body * 2) & (lower < body * 0.5) & (c < o)
    patterns["BullishEngulfing"] = (c > o) & (c.shift() < o.shift()) & (c >= o.shift()) & (o <= c.shift())
    patterns["BearishEngulfing"] = (c < o) & (c.shift() > o.shift()) & (c <= o.shift()) & (o >= c.shift())
    
    return patterns

# ---------- نظام السوق ----------
def market_regime(df):
    adx = df["ADX"].iloc[-1]
    bb_width = df["BB_Width"].iloc[-1]
    bb_rank = df["BB_Width"].rank(pct=True).iloc[-1]
    
    if adx > 25:
        trend = "اتجاه قوي"
    elif adx > 20:
        trend = "اتجاه ضعيف"
    else:
        trend = "سوق عرضي"
    
    if bb_rank > 0.8:
        vol = "تقلب عالٍ"
    elif bb_rank < 0.2:
        vol = "تقلب منخفض"
    else:
        vol = "تقلب طبيعي"
    
    return {"trend": trend, "volatility": vol, "adx": adx}

def analyze_timeframe(df):
    if df.empty or len(df) < 50:
        return None
    df = add_indicators(df.copy())
    patterns = detect_candles(df)
    regime = market_regime(df)
    
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    
    # تسجيل الاتجاه
    score = 0
    reasons = []
    
    if latest["EMA_20"] > latest["EMA_50"] > latest["EMA_200"]:
        score += 25
        reasons.append("ترتيب صاعد للمتوسطات (20>50>200)")
    elif latest["EMA_20"] < latest["EMA_50"] < latest["EMA_200"]:
        score -= 25
        reasons.append("ترتيب هابط للمتوسطات (20<50<200)")
    
    if latest["MACD"] > latest["MACD_Signal"]:
        score += 15
        reasons.append("MACD فوق الإشارة")
    else:
        score -= 15
        reasons.append("MACD تحت الإشارة")
    
    if 50 < latest["RSI"] < 70:
        score += 10
        reasons.append("RSI في منطقة إيجابية")
    elif 30 < latest["RSI"] < 50:
        score -= 10
        reasons.append("RSI في منطقة سلبية")
    elif latest["RSI"] >= 70:
        score -= 5
        reasons.append("RSI تشبع شرائي")
    elif latest["RSI"] <= 30:
        score += 5
        reasons.append("RSI تشبع بيعي")
    
    if latest["Close"] > latest["EMA_20"]:
        score += 10
        reasons.append("السعر فوق EMA20")
    else:
        score -= 10
        reasons.append("السعر تحت EMA20")
    
    if latest["+DI"] > latest["-DI"]:
        score += 10
        reasons.append("+DI فوق -DI")
    else:
        score -= 10
        reasons.append("-DI فوق +DI")
    
    # أنماط الشموع
    for name, condition in patterns.items():
        if condition.iloc[-1]:
            if "Bullish" in name or name == "Hammer":
                score += 10
                reasons.append(f"نمط {name} صاعد")
            elif "Bearish" in name or name == "ShootingStar":
                score -= 10
                reasons.append(f"نمط {name} هابط")
    
    score = max(-100, min(100, score))
    
    return {
        "score": score,
        "reasons": reasons,
        "regime": regime,
        "latest": latest,
        "df": df,
    }
