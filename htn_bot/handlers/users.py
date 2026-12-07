"""فهرست کاربران ربات و نمای جزئیات آن‌ها (/users)."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, TelegramObject

from .. import callbacks, keyboards, options, texts
from ..callbacks import UsersCb
from ..config import Settings
from ..database import Database
from .filters import IsStaff

router = Router(name="users")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsStaff())
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE, IsStaff())

Screen = tuple[str, InlineKeyboardMarkup]


async def track_private_user(
    handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
    event: TelegramObject,
    data: dict[str, Any],
) -> Any:
    chat, user = data.get("event_chat"), data.get("event_from_user")
    if chat is not None and chat.type == ChatType.PRIVATE and user is not None and not user.is_bot:
        db: Database = data["db"]
        await db.save_bot_user(user.id, user.username, user.full_name)
    return await handler(event, data)


async def _list_screen(db: Database, page: int) -> Screen:
    size = options.PANEL_PAGE_SIZE
    users, total = await db.search_bot_users(limit=size, offset=page * size)
    pages = max(1, (total + size - 1) // size)
    if page >= pages:
        return await _list_screen(db, pages - 1)

    return (
        texts.render_users_list(total=total, page=page, pages=pages),
        keyboards.users_list_keyboard(UsersCb(page=page), users, pages),
    )


async def _detail_screen(db: Database, state: UsersCb, *, is_admin: bool) -> Screen | None:
    user = await db.get_bot_user(state.user_id)
    if user is None:
        return None
    application = await db.latest_application(user.user_id)
    phone = await db.get_contact(user.user_id) if is_admin else None
    return texts.render_user_detail(user, application, phone), keyboards.user_detail_keyboard(state, user)


@router.message(Command("users"))
async def on_users(message: Message, db: Database) -> None:
    text, markup = await _list_screen(db, page=0)
    await message.answer(text, reply_markup=markup)


@router.callback_query(UsersCb.filter())
async def on_users_navigation(callback: CallbackQuery, callback_data: UsersCb,
                              db: Database, settings: Settings) -> None:
    message = callback.message
    if not isinstance(message, Message) or callback_data.view == callbacks.VIEW_NOOP:
        await callback.answer()
        return

    if callback_data.view == callbacks.VIEW_DETAIL:
        screen = await _detail_screen(db, callback_data, is_admin=settings.is_admin(callback.from_user.id))
        if screen is None:
            await callback.answer(texts.USERS_NOT_FOUND, show_alert=True)
            return
    else:
        screen = await _list_screen(db, callback_data.page)

    text, markup = screen
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):
            raise
    await callback.answer()
