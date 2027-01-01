import pandas as pd

import data_quality as dq

NOW = pd.Timestamp("2027-01-05 10:07")


def candles(minutes, n=80):
    end = NOW.floor(f"{minutes}min")  # آخر شمعة ما زالت تتكوّن
    idx = pd.date_range(end=end, periods=n, freq=f"{minutes}min")
    return pd.DataFrame({"Open": 1.1, "High": 1.101, "Low": 1.099, "Close": 1.1}, index=idx)


def sample():
    return {tf: candles(m) for tf, m in dq.MINUTES.items()}


META = {"live_price": 1.1, "kind": "forex"}


def test_good_data_drops_forming_candle():
    out, issues = dq.check(sample(), META, NOW)
    assert issues == []
    for tf, m in dq.MINUTES.items():
        assert out[tf].index[-1] + pd.Timedelta(minutes=m) <= NOW


def test_bad_data_is_blocked():
    stale = sample()
    stale["15m"] = stale["15m"].iloc[:-10]
    assert dq.check(stale, META, NOW)[1]
    assert dq.check({**sample(), "1h": None}, META, NOW)[1]
    assert dq.check(sample(), {"live_price": 1.2, "kind": "forex"}, NOW)[1]
    assert dq.check(sample(), {"kind": "forex"}, NOW)[1]


def test_broken_candle_removed():
    df = candles(15)
    df.iloc[5, df.columns.get_loc("High")] = 0.5
    assert len(dq.clean(df)) == len(df) - 1
