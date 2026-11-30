"""تاریخ شمسی و ارقام فارسی (بدون وابستگی خارجی)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

# ایران از ۱۴۰۱ ساعت تابستانی ندارد؛ آفست ثابت ۳:۳۰ کافی و دقیق است.
IRAN_TZ = timezone(timedelta(hours=3, minutes=30))

_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_DAYS_BEFORE_MONTH = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)


def to_persian_digits(value: object) -> str:
    return str(value).translate(_PERSIAN_DIGITS)


def gregorian_to_jalali(year: int, month: int, day: int) -> tuple[int, int, int]:
    leap_year = year + 1 if month > 2 else year
    days = (
        355666 + 365 * year
        + (leap_year + 3) // 4 - (leap_year + 99) // 100 + (leap_year + 399) // 400
        + day + _DAYS_BEFORE_MONTH[month - 1]
    )
    j_year = -1595 + 33 * (days // 12053)
    days %= 12053
    j_year += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        j_year += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return j_year, 1 + days // 31, 1 + days % 31
    return j_year, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def format_datetime(timestamp: int) -> str:
    """مثال: ۱۴۰۵/۰۸/۲۴ - ۱۵:۳۰ (به وقت تهران)."""
    moment = datetime.fromtimestamp(timestamp, IRAN_TZ)
    year, month, day = gregorian_to_jalali(moment.year, moment.month, moment.day)
    return to_persian_digits(f"{year}/{month:02d}/{day:02d} - {moment:%H:%M}")
