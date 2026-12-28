
# ml_engine.py
import pandas as pd
import numpy as np
from xgboost import XGBClassifier
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import accuracy_score

def build_features(df):
    """بناء الميزات من بيانات OHLCV."""
    df = df.copy()
    close = df["Close"]
    
    # عوائد متعددة الآجال
    for lag in [1, 2, 3, 5, 10, 20]:
        df[f"ret_{lag}d"] = close.pct_change(lag)
    
    # تقلب
    df["vol_20d"] = close.pct_change().rolling(20).std()
    
    # مسافات من المتوسطات
    for p in [20, 50, 200]:
        ema = close.ewm(span=p).mean()
        df[f"dist_ema_{p}"] = (close - ema) / ema
    
    # RSI, MACD, ATR
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    df["macd"] = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    df["macd_signal"] = df["macd"].ewm(span=9).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]
    
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - close.shift()).abs(),
        (df["Low"] - close.shift()).abs()
    ], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()
    df["atr_pct"] = df["atr"] / close
    
    # الهدف: هل يرتفع السعر غدًا؟
    df["target"] = (close.shift(-1) > close).astype(int)
    
    return df.dropna()

def train_and_predict(df, n_estimators=300):
    """تدريب النموذج وإرجاع احتمالية الصعود."""
    data = build_features(df)
    if len(data) < 100:
        return None
    
    feature_cols = [c for c in data.columns if c not in ["target", "Open", "High", "Low", "Close", "Volume"]]
    X = data[feature_cols].values
    y = data["target"].values
    
    # تقسيم زمني
    split = int(len(X) * 0.8)
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y[:split], y[split:]
    
    model = XGBClassifier(
        n_estimators=n_estimators,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        eval_metric="logloss",
        use_label_encoder=False,
        verbosity=0,
    )
    model.fit(X_train, y_train)
    
    # آخر صف للتنبؤ
    last_features = X[-1].reshape(1, -1)
    prob_up = float(model.predict_proba(last_features)[0][1])
    
    # دقة على مجموعة الاختبار
    preds = model.predict(X_test)
    acc = accuracy_score(y_test, preds) if len(y_test) > 0 else 0.0
    
    return {
        "prob_up": prob_up,
        "accuracy": acc,
        "n_features": len(feature_cols),
        "n_samples": len(data),
    }
