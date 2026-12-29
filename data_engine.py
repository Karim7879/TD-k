# data_engine.py — بيانات حية + شموع متعددة الأطر + DXY + Silver + F&G
import time
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone, timedelta

TZ_ALG = timezone(timedelta(hours=1))
SYMBOL = "GC=F"
_CPR = {}

def now_alg():
    return datetime.now(TZ_ALG)

def _ttl(key, ttl, fn):
    now = time.time()
    if key in _CPR and now - _CPR[key][0] < ttl:
        return _CPR[key][1]
    v = fn()
    _CPR[key] = (now, v)
    return v

def _live_raw():
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", timeout=8)
        if r.status_code == 200:
            p = r.json().get("price")
            if p:
                return float(p), "gold-api.com", now_alg().strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass
    try:
        r = requests.get(
            "https://data-asg.goldprice.org/dbXRates/USD",
            headers={"User-Agent": "Mozilla/5.0"}, timeout=8,
        )
        if r.status_code == 200:
            d = r.json()
            return float(d["items"][0]["xauPrice"]), "goldprice.org", now_alg().strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass
    return None, None, None

def get_live_price():
    return _ttl("live", 10, _live_raw)

def _fg_raw():
    try:
        r = requests.get("https://api.alternative.me/fng/", timeout=8)
        return int(r.json()["data"][0]["value"])
    except Exception:
        return 50

def get_fear_greed():
    return _ttl("fg", 300, _fg_raw)

def _yf_close_raw(sym, period):
    try:
        df = yf.download(sym, period=period, interval="1d", progress=False,
                         auto_adjust=False, threads=False)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        return df["Close"].dropna()
    except Exception:
        return None

def get_dxy_change():
    def _r():
        c = _yf_close_raw("DX-Y.NYB", "10d")
        if c is None or len(c) < 6:
            return 0.0
        return float((c.iloc[-1] / c.iloc[-6] - 1) * 100)
    return _ttl("dxy", 600, _r)

def get_silver_change():
    def _r():
        c = _yf_close_raw("SI=F", "10d")
        if c is None or len(c) < 6:
            return 0.0
        return float((c.iloc[-1] / c.iloc[-6] - 1) * 100)
    return _ttl("silver", 600, _r)

def get_yield_change():
    def _r():
        c = _yf_close_raw("^TNX", "10d")
        if c is None or len(c) < 6:
            return 0.0
        return float((c.iloc[-1] / c.iloc[-6] - 1) * 100)
    return _ttl("yield", 600, _r)

def _fetch_yf(period, interval):
    try:
        df = yf.download(SYMBOL, period=period, interval=interval, progress=False,
                         auto_adjust=False, threads=False)
        if df is None or df.empty:
            return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        keep = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
        df = df[keep].dropna()
        df.index = pd.to_datetime(df.index)
        if getattr(df.index, "tz", None) is not None:
            df.index = df.index.tz_convert("UTC").tz_localize(None)
        return df.sort_index()
    except Exception:
        return pd.DataFrame()

def _fetch_biquote(interval="1h", limit=500):
    iv = "4h" if interval == "4h" else interval
    try:
        r = requests.get(f"https://biquote.io/api/XAUUSD/ohlc?interval={iv}&limit={limit}", timeout=12)
        r.raise_for_status()
        df = pd.DataFrame(r.json())
        if df.empty:
            return pd.DataFrame()
        df = df.rename(columns={"time": "Date", "open": "Open", "high": "High",
                                "low": "Low", "close": "Close", "volume": "Volume"})
        df["Date"] = pd.to_datetime(df["Date"])
        df = df.set_index("Date").sort_index()
        for c in ["Open", "High", "Low", "Close", "Volume"]:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce")
        return df.dropna(subset=["Open", "High", "Low", "Close"])
    except Exception:
        return pd.DataFrame()

def _resample_4h(df_1h):
    if df_1h is None or df_1h.empty:
        return pd.DataFrame()
    ohlc = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    return df_1h.resample("4h").agg(ohlc).dropna()

def _inject_live(df, live):
    if df is None or df.empty or not live:
        return df
    df = df.copy()
    try:
        last_close = float(df["Close"].iloc[-1])
    except Exception:
        last_close = live
    if last_close <= 0:
        return df
    if abs(live - last_close) / last_close > 0.02:
        return df
    idx = df.index[-1]
    try:
        df.at[idx, "Close"] = live
        df.at[idx, "High"] = max(float(df.at[idx, "High"]), live)
        df.at[idx, "Low"] = min(float(df.at[idx, "Low"]), live)
    except Exception:
        pass
    return df

def current_session():
    """تحديد الجلسة الحالية بتوقيت UTC."""
    h = datetime.now(timezone.utc).hour
    if 0 <= h < 7:
        return "Asian"
    if 7 <= h < 12:
        return "London"
    if 12 <= h < 16:
        return "London/NY Overlap"
    if 16 <= h < 21:
        return "New York"
    return "After-Hours"

def session_quality():
    s = current_session()
    if s in ("London", "London/NY Overlap", "New York"):
        return 1.0
    if s == "Asian":
        return 0.7
    return 0.5

def get_all_timeframes():
    live_price, source, live_time = get_live_price()
    df_1d = _fetch_yf("1y", "1d")
    df_1h = _fetch_yf("30d", "60m")
    df_15m = _fetch_yf("7d", "15m")
    if df_1d.empty:
        df_1d = _fetch_biquote("1d", 400)
    if df_1h.empty:
        df_1h = _fetch_biquote("1h", 500)
    if df_15m.empty:
        df_15m = _fetch_biquote("15m", 500)
    df_4h = _resample_4h(df_1h) if not df_1h.empty else _fetch_biquote("4h", 300)
    if live_price:
        df_1d = _inject_live(df_1d, live_price)
        df_4h = _inject_live(df_4h, live_price)
        df_1h = _inject_live(df_1h, live_price)
        df_15m = _inject_live(df_15m, live_price)
    data = {"1d": df_1d, "4h": df_4h, "1h": df_1h, "15m": df_15m}
    if not live_price and not df_1h.empty:
        live_price = float(df_1h["Close"].iloc[-1])
        source = "yfinance (آخر شمعة)"
        live_time = now_alg().strftime("%Y-%m-%d %H:%M:%S")
    meta = {
        "live_price": live_price,
        "source": source or "غير معروف",
        "live_time": live_time or now_alg().strftime("%Y-%m-%d %H:%M:%S"),
        "fear_greed": get_fear_greed(),
        "dxy_change_5d": get_dxy_change(),
        "silver_change_5d": get_silver_change(),
        "yield_change_5d": get_yield_change(),
        "session": current_session(),
        "session_quality": session_quality(),
        "last_candle_1h": df_1h.index[-1].strftime("%Y-%m-%d %H:%M") if not df_1h.empty else "-",
    }
    return data, meta
