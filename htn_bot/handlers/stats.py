"""داشبورد آمار: توزیع بر اساس دانشگاه، مقطع، سطح و سکونت + روند ثبت‌نام (/stats)."""
from __future__ import annotations

import time

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import audience, callbacks, keyboards, stats, texts
from ..callbacks import StatsCb
from ..database import Database
from ..models import AppFilter
from .filters import IsStaff

router = Router(name="stats")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsStaff())
router.callback_query.filter(IsStaff())

_SCOPE_LABELS = (texts.PANEL_ALL, *(texts.STATUS_TITLES[status] for status in audience.STATUS_FILTERS))


async def _screen(db: Database, state: StatsCb) -> tuple[str, InlineKeyboardMarkup]:
    status = audience.pick(audience.STATUS_FILTERS, state.status)
    applications = await db.list_applications(AppFilter(status=status))
    data = stats.compute(applications, period=state.period)
    scope = _SCOPE_LABELS[state.status + 1] if -1 <= state.status < len(audience.STATUS_FILTERS) else _SCOPE_LABELS[0]
    return (
        texts.render_stats(data, scope=scope, updated_at=int(time.time())),
        keyboards.stats_keyboard(state),
    )


@router.message(Command("stats"))
async def on_stats_command(message: Message, db: Database) -> None:
    text, markup = await _screen(db, StatsCb())
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data == callbacks.MENU_STATS)
async def on_stats_menu(callback: CallbackQuery, db: Database) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        text, markup = await _screen(db, StatsCb())
        await callback.message.edit_text(text, reply_markup=markup)


@router.callback_query(StatsCb.filter())
async def on_stats_navigation(callback: CallbackQuery, callback_data: StatsCb, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer()
        return
    text, markup = await _screen(db, callback_data)
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):
            raise
    await callback.answer()
