# data_quality.py — بوابة جودة البيانات: لا إشارة على بيانات مشكوك فيها
from datetime import datetime, timezone

import pandas as pd

MINUTES = {"15m": 15, "1h": 60, "4h": 240, "1d": 1440}
MIN_CANDLES = 50
MAX_AGE_MIN = {"15m": 45, "1h": 150, "1d": 6 * 1440}  # العمر منذ إغلاق آخر شمعة
MAX_GAP = {"gold": 0.02, "forex": 0.01}  # أقصى فرق بين السعر الحي وآخر إغلاق


def _issue(code, message):
    return {"code": code, "message": message}


def clean(df):
    """يحذف الشموع المكررة أو الفاسدة."""
    if df is None or df.empty:
        return pd.DataFrame()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]
    eps = c.abs() * 1e-5  # هامش لتقريب المصدر
    ok = (l > 0) & (h + eps >= pd.concat([o, c], axis=1).max(axis=1)) \
        & (l - eps <= pd.concat([o, c], axis=1).min(axis=1))
    return df[ok]


def closed_only(df, minutes, now):
    """الشموع المغلقة فقط، فلا يتغير التحليل أثناء تكوّن الشمعة."""
    if df is None or df.empty:
        return df
    return df[df.index + pd.Timedelta(minutes=minutes) <= now]


def audit(data, meta, now=None):
    """يرجع (البيانات المغلقة/NaN، قائمة أسباب بالكود والرسالة)."""
    now = pd.Timestamp(now or datetime.now(timezone.utc))
    if now.tzinfo:
        now = now.tz_convert("UTC").tz_localize(None)
    out, issues = {}, []
    data = data or {}
    meta = meta or {}
    for tf, minutes in MINUTES.items():
        df = closed_only(clean(data.get(tf)), minutes, now)
        out[tf] = df
        if df is None or df.empty:
            issues.append(_issue("missing_candles", f"{tf}: لا توجد شموع"))
        elif len(df) < MIN_CANDLES:
            issues.append(_issue("insufficient_candles",
                                 f"{tf}: شموع غير كافية ({len(df)} < {MIN_CANDLES})"))
        elif tf in MAX_AGE_MIN:
            age = (now - df.index[-1]).total_seconds() / 60 - minutes
            if age > MAX_AGE_MIN[tf]:
                issues.append(_issue("stale_candles",
                                     f"{tf}: بيانات قديمة ({age:.0f} دقيقة)"))
    live = meta.get("live_price")
    if not live or live <= 0:
        issues.append(_issue("missing_live_price", "لا يوجد سعر حي"))
    elif not out.get("15m", pd.DataFrame()).empty:
        gap = abs(live / float(out["15m"]["Close"].iloc[-1]) - 1)
        if gap > MAX_GAP.get(meta.get("kind"), 0.02):
            issues.append(_issue("live_price_gap",
                                 f"السعر الحي بعيد عن الشموع ({gap:.1%})"))
    return out, issues


def check(data, meta, now=None):
    """الواجهة القديمة: (البيانات النظيفة، قائمة رسائل المشاكل)."""
    out, issues = audit(data, meta, now)
    return out, [i["message"] for i in issues]