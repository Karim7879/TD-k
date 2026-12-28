# ml_engine.py
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier, ExtraTreesClassifier, VotingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score

_ML_CACHE = {"key": None, "res": None}

def build_features(df):
    df = df.copy()
    if "Volume" not in df.columns:
        df["Volume"] = 1.0
    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)

    for lag in [1, 2, 3, 5, 10, 20]:
        df[f"ret_{lag}d"] = close.pct_change(lag)
    df["vol_20d"] = close.pct_change().rolling(20).std()
    for p in [20, 50, 200]:
        ema = close.ewm(span=p).mean()
        df[f"dist_ema_{p}"] = (close - ema) / ema

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    df["macd"] = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    df["macd_signal"] = df["macd"].ewm(span=9).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()
    df["atr_pct"] = df["atr"] / close
    df["hl_range"] = (high - low) / close
    df["gap"] = (df["Open"] - close.shift()).abs() / close
    df["target"] = (close.shift(-1) > close).astype(int)
    return df.dropna()

def train_and_predict(df):
    if df is None or df.empty or len(df) < 120:
        return None
    try:
        key = (len(df), str(df.index[-1].date()))
    except Exception:
        key = (len(df), "unknown")
    if _ML_CACHE["key"] == key and _ML_CACHE["res"] is not None:
        return _ML_CACHE["res"]
    data = build_features(df)
    if len(data) < 100:
        return None
    feature_cols = [c for c in data.columns if c not in ["target", "Open", "High", "Low", "Close", "Volume"]]
    X = data[feature_cols].values
    y = data["target"].values
    split = int(len(X) * 0.8)
    X_train = X[:split]
    X_test = X[split:]
    y_train = y[:split]
    y_test = y[split:]
    scaler = StandardScaler()
    X_train_sc = scaler.fit_transform(X_train)
    X_test_sc = scaler.transform(X_test)
    model = VotingClassifier(
        estimators=[
            ("rf", RandomForestClassifier(n_estimators=200, max_depth=7, random_state=42, n_jobs=1)),
            ("gb", GradientBoostingClassifier(n_estimators=200, max_depth=5, learning_rate=0.05, random_state=42)),
            ("et", ExtraTreesClassifier(n_estimators=200, max_depth=8, random_state=42, n_jobs=1)),
        ],
        voting="soft",
    )
    try:
        model.fit(X_train_sc, y_train)
    except Exception as e:
        print("ML fit error:", e)
        return None
    last_sc = scaler.transform(X[-1].reshape(1, -1))
    prob_up = float(model.predict_proba(last_sc)[0][1])
    preds = model.predict(X_test_sc)
    acc = float(accuracy_score(y_test, preds)) if len(y_test) > 0 else 0.0
    res = {"prob_up": prob_up, "accuracy": acc, "n_features": len(feature_cols), "n_samples": len(data)}
    _ML_CACHE["key"] = key
    _ML_CACHE["res"] = res
    return res
