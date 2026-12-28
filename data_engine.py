
# data_engine.py
# محرك جلب البيانات متعدد الأطر الزمنية
import yfinance as yf
import pandas as pd

SYMBOL = "GC=F"  # العقود الآجلة للذهب

TIMEFRAMES = {
    "1d": {"period": "1y", "interval": "1d"},
    "4h": {"period": "60d", "interval": "1h"},  # yfinance لا يدعم 4h مباشرة، نستخدم 1h ونجمع
    "1h": {"period": "30d", "interval": "1h"},
    "15m": {"period": "7d", "interval": "15m"},
}

def fetch_timeframe(interval, period, yf_interval):
    """جلب شموع إطار زمني واحد."""
    df = yf.download(SYMBOL, period=period, interval=yf_interval, progress=False)
    if df.empty:
        return pd.DataFrame()
    # yfinance يعيد MultiIndex في بعض الإصدارات
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df.index = pd.to_datetime(df.index)
    return df.sort_index()

def resample_4h(df_1h):
    """تجميع شموع الساعة إلى 4 ساعات."""
    ohlc = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    return df_1h.resample("4H").agg(ohlc).dropna()

def get_all_timeframes():
    """إرجاع قاموس بكل الأطر الزمنية."""
    data = {}
    for tf, params in TIMEFRAMES.items():
        if tf == "4h":
            df_1h = fetch_timeframe("1h", "60d", "1h")
            data[tf] = resample_4h(df_1h) if not df_1h.empty else pd.DataFrame()
        else:
            data[tf] = fetch_timeframe(tf, params["period"], params["interval"])
    return data
