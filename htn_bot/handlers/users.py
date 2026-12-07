"""فهرست کاربران ربات و نمای جزئیات آن‌ها (/users)."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, TelegramObject

from .. import audience, callbacks, keyboards, options, texts
from ..callbacks import UsersCb
from ..config import Settings
from ..database import Database
from ..states import UsersSearch
from .common import NOT_COMMAND, ask_for_text, edit_screen, read_text, remove_prompt_buttons
from .filters import IsStaff

router = Router(name="users")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsStaff())
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE, IsStaff())

Screen = tuple[str, InlineKeyboardMarkup]
UserSearches = dict[int, tuple[int, str]]  # آخرین جستجو به‌ازای هر ادمین یا ناظر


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


async def _list_screen(db: Database, view: UsersCb, query: str = "") -> Screen:
    size = options.PANEL_PAGE_SIZE
    users, total = await db.search_bot_users(
        limit=size, offset=view.page * size, query=query,
        status=audience.pick(audience.STATUS_FILTERS, view.status),
        without_application=view.status == len(audience.STATUS_FILTERS),
    )
    pages = max(1, (total + size - 1) // size)
    if view.page >= pages:
        return await _list_screen(db, view.model_copy(update={"page": pages - 1}), query)

    view = view.model_copy(update={"view": callbacks.VIEW_LIST, "user_id": 0})
    label = audience.pick(texts.USERS_STATUS_LABELS, view.status)
    return (
        texts.render_users_list(total=total, page=view.page, pages=pages, status=label, query=query),
        keyboards.users_list_keyboard(view, users, pages, status_label=label or ""),
    )


async def _detail_screen(db: Database, state: UsersCb, *, is_admin: bool) -> Screen | None:
    user = await db.get_bot_user(state.user_id)
    if user is None:
        return None
    application = await db.latest_application(user.user_id)
    phone = await db.get_contact(user.user_id) if is_admin else None
    return (
        texts.render_user_detail(user, application, phone, show_reason=is_admin),
        keyboards.user_detail_keyboard(state, user, is_admin=is_admin),
    )


@router.message(Command("users"))
async def on_users(message: Message, db: Database) -> None:
    text, markup = await _list_screen(db, UsersCb())
    await message.answer(text, reply_markup=markup)


@router.callback_query(UsersCb.filter(F.view == callbacks.VIEW_SEARCH))
async def on_search_prompt(callback: CallbackQuery, callback_data: UsersCb, state: FSMContext) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await ask_for_text(
            callback.message, state, UsersSearch.query, texts.USERS_SEARCH_PROMPT, status=callback_data.status,
        )


@router.message(UsersSearch.query, NOT_COMMAND)
async def on_search_text(message: Message, state: FSMContext, db: Database,
                         bot: Bot, users_searches: UserSearches) -> None:
    query = await read_text(message, options.USER_SEARCH_MAX_LENGTH)
    if query is None or message.from_user is None:
        return
    data = await state.get_data()
    view = UsersCb(status=data["status"], search=message.message_id)
    text, markup = await _list_screen(db, view, query)
    await message.answer(text, reply_markup=markup)
    users_searches[message.from_user.id] = (view.search, query)
    await remove_prompt_buttons(bot, message.chat.id, state)
    await state.clear()


@router.callback_query(UsersCb.filter())
async def on_users_navigation(callback: CallbackQuery, callback_data: UsersCb,
                              db: Database, settings: Settings, users_searches: UserSearches) -> None:
    message = callback.message
    if not isinstance(message, Message) or callback_data.view == callbacks.VIEW_NOOP:
        await callback.answer()
        return

    query = ""
    if callback_data.search:
        token, query = users_searches.get(callback.from_user.id, (0, ""))
        if token != callback_data.search:
            await callback.answer(texts.USERS_SEARCH_EXPIRED, show_alert=True)
            return

    if callback_data.view == callbacks.VIEW_DETAIL:
        screen = await _detail_screen(db, callback_data, is_admin=settings.is_admin(callback.from_user.id))
        if screen is None:
            await callback.answer(texts.USERS_NOT_FOUND, show_alert=True)
            return
    elif callback_data.view == callbacks.VIEW_PICK_STATUS:
        screen = texts.USERS_PICK_STATUS, keyboards.panel_picker_keyboard(
            callback_data, "status", texts.USERS_STATUS_LABELS, callback_data.status,
        )
    else:
        screen = await _list_screen(db, callback_data, query)

    await edit_screen(message, *screen)
    await callback.answer()
