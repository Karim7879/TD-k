# market_hours.py — ساعات تداول الفوركس والذهب (تُحسب بتوقيت نيويورك وتعمل مع UTC)
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
HOLIDAYS = {(1, 1), (12, 25)}  # رأس السنة وعيد الميلاد


def _good_friday(year):
    """الجمعة العظيمة (يغلق فيها الذهب): يومان قبل عيد الفصح."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    day = (h + l - 7 * m + 33 * month + 19) % 32
    return date(year, month, day) - timedelta(days=2)


def market_hours_open(now=None, kind="forex"):
    """من فتح الأحد 17:00 إلى إغلاق الجمعة 17:00 بتوقيت نيويورك.

    بالتوقيت العالمي: 22:00 شتاءً و21:00 صيفاً.
    الذهب يتوقف أيضاً ساعة يومياً ويفتح الأحد بعد الفوركس بساعة.
    """
    ny = (now or datetime.now(timezone.utc)).astimezone(NY)
    # يوم التداول يبدأ 17:00 نيويورك من اليوم السابق
    trade_day = (ny + timedelta(hours=7)).date()
    if trade_day.weekday() >= 5:  # من إغلاق الجمعة حتى فتح الأحد
        return False
    if (trade_day.month, trade_day.day) in HOLIDAYS:
        return False
    if kind == "gold":
        return ny.hour != 17 and trade_day != _good_friday(trade_day.year)
    return True


def market_is_open(meta, now=None):
    now = now or datetime.now(timezone.utc)
    if not market_hours_open(now, meta.get("kind", "forex")):
        return False
    # حماية إضافية: لا إشارة على بيانات قديمة أو مفقودة
    try:
        lc = datetime.strptime(meta.get("last_candle_1h", ""), "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return False
    return (now - lc.replace(tzinfo=timezone.utc)).total_seconds() < 180 * 60
