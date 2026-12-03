"""ساخت فیلتر مخاطبان از شماره‌ی گزینه‌ها (مشترک بین پنل، خروجی، آمار و پیام همگانی)."""
from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar

from . import options
from .models import AppFilter, Status

T = TypeVar("T")

STATUS_FILTERS = (Status.PENDING, Status.APPROVED, Status.REJECTED)


def pick(choices: Sequence[T], index: int) -> T | None:
    """گزینه‌ی شماره‌ی index؛ برای -1 (یعنی «همه») یا شماره‌ی نامعتبر None."""
    return choices[index] if 0 <= index < len(choices) else None


def build_filter(*, status: int = -1, place: int = -1, degree: int = -1,
                 level: int = -1, resident: int = -1) -> AppFilter:
    chosen_place: str | None = None
    place_not_in: tuple[str, ...] = ()
    if 0 <= place < len(options.KNOWN_PLACES):
        chosen_place = options.KNOWN_PLACES[place]
    elif place == len(options.KNOWN_PLACES):  # «سایر محل‌ها»
        place_not_in = options.KNOWN_PLACES
    return AppFilter(
        status=pick(STATUS_FILTERS, status),
        place=chosen_place,
        place_not_in=place_not_in,
        degree=pick(options.DEGREES, degree),
        experience=pick(options.EXPERIENCE_LEVELS, level),
        resident=pick(options.RESIDENCY, resident),
    )
