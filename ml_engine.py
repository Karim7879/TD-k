
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier, VotingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score

def build_features(df):
    df = df.copy()
    close = df["Close"]
    for lag in [1, 2, 3, 5, 10, 20]: df[f"ret_{lag}d"] = close.pct_change(lag)
    df["vol_20d"] = close.pct_change().rolling(20).std()
    for p in [20, 50, 200]: ema = close.ewm(span=p).mean(); df[f"dist_ema_{p}"] = (close - ema) / ema
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    df["macd"] = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    df["macd_signal"] = df["macd"].ewm(span=9).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - close.shift()).abs(), (df["Low"] - close.shift()).abs()], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()
    df["atr_pct"] = df["atr"] / close
    df["target"] = (close.shift(-1) > close).astype(int)
    return df.dropna()

def train_and_predict(df):
    data = build_features(df)
    if len(data) < 100: return None
    feature_cols = [c for c in data.columns if c not in ["target", "Open", "High", "Low", "Close", "Volume"]]
    X, y = data[feature_cols].values, data["target"].values
    split = int(len(X) * 0.8)
    X_train, X_test, y_train, y_test = X[:split], X[split:], y[:split], y[split:]
    scaler = StandardScaler()
    X_train_sc, X_test_sc = scaler.fit_transform(X_train), scaler.transform(X_test)
    model = VotingClassifier(
        estimators=[
            ('rf', RandomForestClassifier(n_estimators=200, max_depth=7, random_state=42)),
            ('gb', GradientBoostingClassifier(n_estimators=200, max_depth=5, learning_rate=0.05, random_state=42))
        ], voting='soft'
    )
    model.fit(X_train_sc, y_train)
    last_features_sc = scaler.transform(X[-1].reshape(1, -1))
    prob_up = float(model.predict_proba(last_features_sc)[0][1])
    preds = model.predict(X_test_sc)
    acc = accuracy_score(y_test, preds) if len(y_test) > 0 else 0.0
    return {"prob_up": prob_up, "accuracy": acc, "n_features": len(feature_cols), "n_samples": len(data)}
