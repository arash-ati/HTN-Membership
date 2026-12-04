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


_NORMALIZE_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def jalali_to_gregorian(year: int, month: int, day: int) -> tuple[int, int, int]:
    year += 1595
    days = -355668 + 365 * year + (year // 33) * 8 + ((year % 33) + 3) // 4 + day
    days += (month - 1) * 31 if month < 7 else (month - 7) * 30 + 186
    g_year = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        g_year += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    g_year += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        g_year += (days - 1) // 365
        days = (days - 1) % 365
    g_day = days + 1
    month_lengths = (31, 29 if (g_year % 4 == 0 and g_year % 100 != 0) or g_year % 400 == 0 else 28,
                     31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    g_month = 0
    while g_month < 12 and g_day > month_lengths[g_month]:
        g_day -= month_lengths[g_month]
        g_month += 1
    return g_year, g_month + 1, g_day


def parse_schedule_time(text: str, now: int) -> int | None:
    """زمان تایپ‌شده (به وقت تهران) را به Unix timestamp برمی‌گرداند؛ نامعتبر → None.

    قالب‌ها:  «۰۹:۳۰» (نزدیک‌ترین زمان آینده)  یا  «۱۴۰۵/۰۹/۲۰ ۰۹:۳۰» (تاریخ شمسی + ساعت).
    """
    cleaned = text.translate(_NORMALIZE_DIGITS).strip().replace("-", "/").replace("،", " ")
    parts = cleaned.split()
    now_dt = datetime.fromtimestamp(now, IRAN_TZ)

    def clock(raw: str) -> tuple[int, int] | None:
        pieces = raw.replace("٫", ":").split(":")
        if len(pieces) != 2 or not all(piece.isdigit() for piece in pieces):
            return None
        hour, minute = int(pieces[0]), int(pieces[1])
        return (hour, minute) if 0 <= hour <= 23 and 0 <= minute <= 59 else None

    try:
        if len(parts) == 1:
            hm = clock(parts[0])
            if hm is None:
                return None
            moment = now_dt.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
            if moment <= now_dt + timedelta(minutes=1):
                moment += timedelta(days=1)
            return int(moment.timestamp())
        if len(parts) == 2:
            date_parts = parts[0].split("/")
            hm = clock(parts[1])
            if hm is None or len(date_parts) != 3 or not all(piece.isdigit() for piece in date_parts):
                return None
            j_year, j_month, j_day = (int(piece) for piece in date_parts)
            if not (1300 <= j_year <= 1500 and 1 <= j_month <= 12 and 1 <= j_day <= 31):
                return None
            g_year, g_month, g_day = jalali_to_gregorian(j_year, j_month, j_day)
            if gregorian_to_jalali(g_year, g_month, g_day) != (j_year, j_month, j_day):
                return None  # روز نامعتبر (مثلاً ۳۱ شهریور)
            moment = datetime(g_year, g_month, g_day, hm[0], hm[1], tzinfo=IRAN_TZ)
            return int(moment.timestamp())
    except ValueError:
        return None
    return None


def tomorrow_at(hour: int, now: int) -> int:
    """فردا ساعت مشخص (به وقت تهران)."""
    tomorrow = datetime.fromtimestamp(now, IRAN_TZ) + timedelta(days=1)
    return int(tomorrow.replace(hour=hour, minute=0, second=0, microsecond=0).timestamp())
