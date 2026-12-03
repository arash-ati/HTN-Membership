"""محاسبه‌ی آمار درخواست‌ها (بدون وابستگی به تلگرام؛ قابل تست مستقل)."""
from __future__ import annotations

import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from . import options
from .callbacks import STATS_MONTHLY
from .dates import IRAN_TZ, gregorian_to_jalali, to_persian_digits
from .models import Application, Field

OTHER_PLACES = "سایر محل‌ها"
UNKNOWN = "نامشخص"
WEEKS_SHOWN = 8
MONTHS_SHOWN = 6
_SATURDAY = 5  # date.weekday(): دوشنبه=۰ ... شنبه=۵
_JALALI_MONTHS = (
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
)


@dataclass(frozen=True)
class Distribution:
    title: str
    rows: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class Stats:
    total: int
    last_7_days: int
    last_30_days: int
    distributions: tuple[Distribution, ...]
    trend_title: str
    trend: tuple[tuple[str, int], ...]


def _distribution(title: str, values: Iterable[str], order: Sequence[str],
                  *, other_label: str | None = None) -> Distribution:
    """ترتیب گزینه‌ها همان ترتیب پرسش‌نامه است؛ موارد صفر نمایش داده نمی‌شوند."""
    counter = Counter(value or UNKNOWN for value in values)
    rows = [(label, counter.pop(label)) for label in order if counter.get(label)]
    if other_label is not None:
        leftover = sum(counter.values())
        if leftover:
            rows.append((other_label, leftover))
    else:
        rows += sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return Distribution(title, tuple(rows))


def _week_start(day: date) -> date:
    """هفته‌ی ایرانی از شنبه شروع می‌شود."""
    return day - timedelta(days=(day.weekday() - _SATURDAY) % 7)


def _jalali_label(day: date) -> str:
    _, month, jday = gregorian_to_jalali(day.year, day.month, day.day)
    return to_persian_digits(f"{month:02d}/{jday:02d}")


def _weekly_trend(created: Sequence[datetime], now: datetime) -> tuple[tuple[str, int], ...]:
    current = _week_start(now.date())
    weeks = [current - timedelta(weeks=offset) for offset in range(WEEKS_SHOWN - 1, -1, -1)]
    counter = Counter(_week_start(moment.date()) for moment in created)
    return tuple((f"هفته‌ی {_jalali_label(week)}", counter.get(week, 0)) for week in weeks)


def _monthly_trend(created: Sequence[datetime], now: datetime) -> tuple[tuple[str, int], ...]:
    def key(moment: datetime) -> tuple[int, int]:
        year, month, _ = gregorian_to_jalali(moment.year, moment.month, moment.day)
        return year, month

    year, month = key(now)
    months: list[tuple[int, int]] = []
    for _ in range(MONTHS_SHOWN):
        months.append((year, month))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    months.reverse()

    counter = Counter(key(moment) for moment in created)
    return tuple(
        (to_persian_digits(f"{_JALALI_MONTHS[m - 1]} {y}"), counter.get((y, m), 0)) for y, m in months
    )


def compute(applications: Sequence[Application], *, period: int, now: int | None = None) -> Stats:
    current = int(time.time()) if now is None else now
    now_dt = datetime.fromtimestamp(current, IRAN_TZ)
    created = [datetime.fromtimestamp(app.created_at, IRAN_TZ) for app in applications if app.created_at]

    def answers(key: str) -> list[str]:
        return [app.answers.get(key, "") for app in applications]

    monthly = period == STATS_MONTHLY
    return Stats(
        total=len(applications),
        last_7_days=sum(1 for app in applications if app.created_at >= current - 7 * 86400),
        last_30_days=sum(1 for app in applications if app.created_at >= current - 30 * 86400),
        distributions=(
            _distribution("🏫 دانشگاه / محل", answers(Field.PLACE), options.KNOWN_PLACES,
                          other_label=OTHER_PLACES),
            _distribution("🎓 مقطع", answers(Field.DEGREE), options.DEGREES),
            _distribution("🎯 سطح تجربه", answers(Field.EXPERIENCE), options.EXPERIENCE_LEVELS),
            _distribution("📍 سکونت", answers(Field.RESIDENT), options.RESIDENCY),
        ),
        trend_title="روند ماهانه" if monthly else "روند هفتگی",
        trend=_monthly_trend(created, now_dt) if monthly else _weekly_trend(created, now_dt),
    )
