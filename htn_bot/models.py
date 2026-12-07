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
class BotUser:
    user_id: int
    username: str | None
    full_name: str


class BroadcastStatus(str, Enum):
    PENDING = "pending"        # منتظر زمان ارسال
    SENDING = "sending"
    SENT = "sent"
    CANCELLED = "cancelled"
    MISSED = "missed"          # ربات در زمان ارسال خاموش بود و دیر شد
    FAILED = "failed"          # ارسال وسط کار قطع شد


@dataclass(frozen=True)
class ScheduledBroadcast:
    id: int
    created_by: int
    source_chat_id: int
    source_message_id: int
    filters: dict[str, int]    # place / degree / level / resident (شماره‌ی گزینه؛ -1 یعنی همه)
    send_at: int
    status: BroadcastStatus
    sent_count: int = 0
    failed_count: int = 0
    created_at: int = 0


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
