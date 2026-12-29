# evaluation.py — تقييم Walk-Forward مقارنة بخط أساس
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import accuracy_score, brier_score_loss
from ml_engine import build_features

def walk_forward(df, splits=5, model=None):
    data = build_features(df).iloc[:-1]  # آخر صف لا تُعرف نتيجته بعد
    if len(data) < 150:
        return None
    drop = ["target", "Open", "High", "Low", "Close", "Volume", "atr"]
    X = data[[c for c in data.columns if c not in drop]].values
    y = data["target"].values
    rows = []
    for tr, te in TimeSeriesSplit(n_splits=splits).split(X):
        m = model or RandomForestClassifier(n_estimators=150, max_depth=5, random_state=42)
        m.fit(X[tr], y[tr])
        p = m.predict_proba(X[te])[:, 1]
        base = np.full(len(te), int(y[tr].mean() >= 0.5))
        rows.append({"test_size": len(te), "accuracy": accuracy_score(y[te], p >= 0.5),
                     "baseline": accuracy_score(y[te], base), "brier": brier_score_loss(y[te], p)})
    mean = {k: float(np.mean([r[k] for r in rows])) for k in ("accuracy", "baseline", "brier")}
    return {"folds": rows, **mean, "edge": mean["accuracy"] - mean["baseline"]}
