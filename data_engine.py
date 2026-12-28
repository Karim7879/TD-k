
import yfinance as yf
import pandas as pd
import requests

SYMBOL = "GC=F"
TIMEFRAMES = {
    "1d": {"period": "1y", "interval": "1d"},
    "1h": {"period": "30d", "interval": "1h"},
    "15m": {"period": "7d", "interval": "15m"},
}

def fetch_yf(period, interval):
    try:
        df = yf.download(SYMBOL, period=period, interval=interval, progress=False, auto_adjust=False)
        if df.empty: return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
        df.index = pd.to_datetime(df.index)
        return df.sort_index()
    except: return pd.DataFrame()

def fetch_biquote(interval="1h", limit=500):
    # استخدم 4h بحروف صغيرة لتجنب أخطاء pandas
    interval_safe = "4h" if interval == "4h" else interval
    try:
        r = requests.get(f"https://biquote.io/api/XAUUSD/ohlc?interval={interval_safe}&limit={limit}", timeout=15)
        r.raise_for_status()
        data = r.json()
        df = pd.DataFrame(data)
        if df.empty: return pd.DataFrame()
        df = df.rename(columns={"time": "Date", "open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"})
        df["Date"] = pd.to_datetime(df["Date"])
        df = df.set_index("Date").sort_index()
        for c in ["Open", "High", "Low", "Close", "Volume"]:
            if c in df.columns: df[c] = pd.to_numeric(df[c], errors="coerce")
        return df.dropna(subset=["Open", "High", "Low", "Close"])
    except: return pd.DataFrame()

def resample_4h(df_1h):
    if df_1h.empty: return pd.DataFrame()
    # الحل النهائي لمشكلة pandas: استخدام h الصغيرة
    ohlc = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    return df_1h.resample("4h").agg(ohlc).dropna()

def fetch_fear_greed():
    """مؤشر الخوف والطمع كعامل مساعد للمشاعر"""
    try:
        r = requests.get("https://api.alternative.me/fng/", timeout=10)
        data = r.json()["data"][0]
        return int(data["value"])
    except: return 50

def get_all_timeframes():
    data = {}
    for tf, p in TIMEFRAMES.items():
        df = fetch_yf(p["period"], p["interval"])
        if df.empty: df = fetch_biquote(interval=tf, limit=500)
        data[tf] = df
    if not data.get("1h", pd.DataFrame()).empty:
        data["4h"] = resample_4h(data["1h"])
    else:
        data["4h"] = fetch_biquote(interval="4h", limit=300)
    return data, fetch_fear_greed()
