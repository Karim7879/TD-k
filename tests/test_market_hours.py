from datetime import datetime, timezone

import market_hours
from monitor import market_hours_open, market_is_open


def t(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_hours():
    assert not market_hours_open(t(2027, 1, 1, 0, 33))    # الإشارة الخاطئة
    assert not market_hours_open(t(2027, 1, 2, 12, 0))    # السبت
    assert not market_hours_open(t(2027, 1, 8, 22, 30))   # بعد إغلاق الجمعة
    assert not market_hours_open(t(2027, 1, 10, 21, 0))   # قبل فتح الأحد
    assert market_hours_open(t(2027, 1, 10, 23, 30))      # بعد فتح الأحد
    assert market_hours_open(t(2027, 1, 5, 10, 0))        # الثلاثاء


def test_stale_data():
    now = t(2027, 1, 5, 10, 0)
    assert market_is_open({"last_candle_1h": "2027-01-05 09:00"}, now)
    assert not market_is_open({"last_candle_1h": "2027-01-05 05:00"}, now)
    assert not market_is_open({}, now)


def test_monitor_uses_shared_market_gate():
    assert market_hours_open is market_hours.market_hours_open
    assert market_is_open is market_hours.market_is_open
