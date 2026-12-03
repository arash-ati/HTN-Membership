"""خروجی اعضا (Excel و CSV) برای ادمین‌ها؛ از منوی اصلی یا با فیلترهای فعال پنل."""
from __future__ import annotations

import asyncio
import datetime as dt
import logging

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from .. import audience, callbacks, export as exporter, keyboards, options, texts
from ..callbacks import ExportCb
from ..dates import IRAN_TZ
from ..database import Database
from .filters import IsAdmin

logger = logging.getLogger(__name__)

router = Router(name="export")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsAdmin())
router.callback_query.filter(IsAdmin())


def _filter_names(state: ExportCb) -> list[str]:
    parts = (
        ("📌", audience.pick(tuple(texts.STATUS_TITLES[s] for s in audience.STATUS_FILTERS), state.status)),
        ("🏫", audience.pick(options.PLACE_FILTERS, state.place)),
        ("🎓", audience.pick(options.DEGREES, state.degree)),
        ("📍", audience.pick(options.RESIDENCY_CHIPS, state.resident)),
    )
    return [f"{icon} {label}" for icon, label in parts if label is not None]


@router.message(Command("export"))
async def on_export_command(message: Message) -> None:
    await message.answer(texts.EXPORT_PICK, reply_markup=keyboards.export_format_keyboard())


@router.callback_query(F.data == callbacks.MENU_EXPORT)
async def on_export_menu(callback: CallbackQuery) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.edit_text(texts.EXPORT_PICK, reply_markup=keyboards.export_format_keyboard())


@router.callback_query(ExportCb.filter())
async def on_export(callback: CallbackQuery, callback_data: ExportCb, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer()
        return

    flt = audience.build_filter(status=callback_data.status, place=callback_data.place,
                                degree=callback_data.degree, resident=callback_data.resident)
    applications = await db.list_applications(flt)
    if not applications:
        await callback.answer(texts.EXPORT_EMPTY, show_alert=True)
        return
    await callback.answer()

    rows = exporter.build_rows(applications, await db.all_contacts())
    if callback_data.fmt == callbacks.EXPORT_CSV:
        data, extension = await asyncio.to_thread(exporter.to_csv, rows), "csv"
    else:
        data, extension = await asyncio.to_thread(exporter.to_xlsx, rows), "xlsx"

    stamp = dt.datetime.now(IRAN_TZ).strftime("%Y%m%d-%H%M")
    logger.info("خروجی %s برای ادمین %s (%d ردیف)", extension, callback.from_user.id, len(rows))
    await message.answer_document(
        BufferedInputFile(data, filename=f"htn-members-{stamp}.{extension}"),
        caption=texts.export_caption(len(rows), _filter_names(callback_data)),
    )
