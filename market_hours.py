# market_hours.py — ساعات تداول الرموز بتوقيت نيويورك
from datetime import timedelta, timezone, datetime
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
HOLIDAYS = {(1, 1), (12, 25)}  # رأس السنة وعيد الميلاد


def market_hours_open(now=None):
    """مواعيد الفوركس والذهب بتوقيت نيويورك (يراعي التوقيت الصيفي تلقائياً)."""
    ny = (now or datetime.now(timezone.utc)).astimezone(NY)
    # يوم التداول يبدأ 17:00 نيويورك من اليوم السابق
    trade_day = (ny + timedelta(hours=7)).date()
    if trade_day.weekday() >= 5:  # من إغلاق الجمعة حتى فتح الأحد
        return False
    if (trade_day.month, trade_day.day) in HOLIDAYS:
        return False
    return ny.hour != 17  # ساعة التسوية اليومية


def market_is_open(meta, now=None):
    now = now or datetime.now(timezone.utc)
    if not market_hours_open(now):
        return False
    # حماية إضافية: لا إشارة على بيانات قديمة أو مفقودة
    try:
        lc = datetime.strptime(meta.get("last_candle_1h", ""), "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return False
    return (now - lc.replace(tzinfo=timezone.utc)).total_seconds() < 180 * 60