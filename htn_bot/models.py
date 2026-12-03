"""مدل‌های دامنه."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Status(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Field:
    """کلید پاسخ‌های پرسشنامه (به همین ترتیب از کاربر پرسیده می‌شوند)."""

    NAME = "name"
    DEGREE = "degree"
    FIELD = "field"
    PLACE = "place"
    RESIDENT = "resident"
    SKILLS = "skills"
    EXPERIENCE = "experience"
    LINKS = "links"
    BENEFIT = "benefit"


@dataclass(frozen=True)
class Application:
    id: int
    user_id: int
    username: str | None
    full_name: str
    answers: dict[str, str]
    status: Status
    created_at: int = 0  # زمان ثبت (Unix timestamp، UTC)


@dataclass(frozen=True)
class AppFilter:
    """فیلتر درخواست‌ها (برای پنل، خروجی، آمار و پیام همگانی)؛ None یعنی «همه»."""

    status: Status | None = None
    place: str | None = None
    place_not_in: tuple[str, ...] = ()  # برای «سایر محل‌ها»
    degree: str | None = None
    experience: str | None = None
    resident: str | None = None


class FeedbackKind(str, Enum):
    SUGGESTION = "suggestion"
    CRITICISM = "criticism"
    PROBLEM = "problem"


class FeedbackStatus(str, Enum):
    NEW = "new"
    DONE = "done"


@dataclass(frozen=True)
class Feedback:
    id: int
    user_id: int
    username: str | None
    full_name: str
    kind: FeedbackKind
    body: str
    anonymous: bool
    status: FeedbackStatus
    created_at: int
