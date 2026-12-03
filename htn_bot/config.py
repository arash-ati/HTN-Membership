"""بارگذاری و اعتبارسنجی تنظیمات از متغیرهای محیطی."""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

SECONDS_PER_DAY = 24 * 3600


class ConfigError(RuntimeError):
    """تنظیمات ناقص یا نامعتبر."""


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(f"متغیر محیطی {name} تنظیم نشده است. فایل .env را چک کن.")
    return value


def _as_int(name: str, raw: str) -> int:
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"مقدار {name} باید عدد باشد، نه «{raw}».") from exc


@dataclass(frozen=True)
class Settings:
    bot_token: str
    group_id: int
    admin_ids: frozenset[int]
    db_path: str
    invite_expire_days: int
    proxy_url: str | None
    viewer_ids: frozenset[int] = frozenset()  # فقط مشاهده (بدون تأیید/رد، پاسخ، پیام همگانی و خروجی)

    def is_admin(self, user_id: int) -> bool:
        """دسترسی کامل: تأیید/رد، پاسخ به پیشنهادها، پیام همگانی و خروجی."""
        return user_id in self.admin_ids

    def is_staff(self, user_id: int) -> bool:
        """ادمین یا ناظر؛ هر دو پنل و آمار را می‌بینند."""
        return user_id in self.admin_ids or user_id in self.viewer_ids

    @property
    def invite_expire_seconds(self) -> int:
        return self.invite_expire_days * SECONDS_PER_DAY

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv()
        admin_ids = frozenset(
            _as_int("ADMIN_IDS", part.strip())
            for part in _required("ADMIN_IDS").split(",")
            if part.strip()
        )
        if not admin_ids:
            raise ConfigError("حداقل یک آیدی در ADMIN_IDS لازم است.")
        viewer_ids = frozenset(
            _as_int("VIEWER_IDS", part.strip())
            for part in os.getenv("VIEWER_IDS", "").split(",")
            if part.strip()
        ) - admin_ids
        return cls(
            bot_token=_required("BOT_TOKEN"),
            group_id=_as_int("GROUP_ID", _required("GROUP_ID")),
            admin_ids=admin_ids,
            db_path=os.getenv("DB_PATH", "applications.db"),
            invite_expire_days=_as_int("INVITE_EXPIRE_DAYS", os.getenv("INVITE_EXPIRE_DAYS", "7")),
            proxy_url=os.getenv("PROXY_URL", "").strip() or None,
            viewer_ids=viewer_ids,
        )
