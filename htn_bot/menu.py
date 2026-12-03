"""منوی اصلی: کاربر بعد از هر مرحله به همین منو برمی‌گردد و نیازی به /start مجدد ندارد."""
from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup

from . import keyboards
from .config import Settings
from .database import Database
from .models import Status


async def main_menu(db: Database, settings: Settings, user_id: int) -> InlineKeyboardMarkup:
    latest = await db.latest_application(user_id)
    return keyboards.main_menu_keyboard(
        can_register=latest is None or latest.status is Status.REJECTED,
        has_application=latest is not None,
        is_member=latest is not None and latest.status is Status.APPROVED,
        is_staff=settings.is_staff(user_id),
        is_admin=settings.is_admin(user_id),
    )
