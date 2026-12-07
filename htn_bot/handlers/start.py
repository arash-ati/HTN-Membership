"""منوی اصلی، قوانین، وضعیت درخواست و انصراف."""
from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import callbacks, keyboards, texts
from ..config import Settings
from ..database import Database
from ..menu import main_menu
from ..models import Status
from .common import remove_prompt_buttons

router = Router(name="start")
router.message.filter(F.chat.type == ChatType.PRIVATE)


@router.message(CommandStart())
@router.message(Command("menu"))
async def on_start(message: Message, state: FSMContext, bot: Bot, db: Database, settings: Settings) -> None:
    await remove_prompt_buttons(bot, message.chat.id, state)
    await state.clear()
    if message.from_user:
        await message.answer(texts.WELCOME, reply_markup=await main_menu(db, settings, message.from_user.id))


@router.callback_query(F.data == callbacks.MENU_HOME)
async def on_home(callback: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await callback.answer()
    await state.clear()
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            texts.MENU_HINT, reply_markup=await main_menu(db, settings, callback.from_user.id)
        )


async def _show_rules(callback: CallbackQuery, db: Database) -> None:
    can_apply = not await db.has_active_application(callback.from_user.id)
    if isinstance(callback.message, Message):
        await callback.message.edit_text(texts.RULES, reply_markup=keyboards.rules_keyboard(can_apply=can_apply))


async def _show_status(callback: CallbackQuery, db: Database) -> None:
    latest = await db.latest_application(callback.from_user.id)
    if not isinstance(callback.message, Message):
        return
    text = texts.my_status(latest) if latest else texts.NO_APPLICATION
    await callback.message.edit_text(text, reply_markup=keyboards.home_keyboard())


@router.callback_query(F.data == callbacks.SHOW_RULES)
async def on_show_rules(callback: CallbackQuery, db: Database) -> None:
    await callback.answer()
    await _show_rules(callback, db)


@router.callback_query(F.data == callbacks.MENU_REGISTER)
async def on_register(callback: CallbackQuery, db: Database) -> None:
    """ثبت‌نام با خواندن قوانین شروع می‌شود؛ اگر درخواست فعال دارد، وضعیتش نشان داده می‌شود."""
    await callback.answer()
    if await db.has_active_application(callback.from_user.id):
        await _show_status(callback, db)
    else:
        await _show_rules(callback, db)


@router.callback_query(F.data == callbacks.MENU_STATUS)
async def on_status(callback: CallbackQuery, db: Database) -> None:
    await callback.answer()
    await _show_status(callback, db)


@router.callback_query(F.data == callbacks.NAV_CANCEL)
async def on_cancel_button(callback: CallbackQuery, state: FSMContext, db: Database,
                           settings: Settings) -> None:
    """دکمه‌ی «انصراف» در همه‌ی مراحل؛ کاربر مستقیم به منو برمی‌گردد."""
    await callback.answer()
    await state.clear()
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            texts.CANCELLED, reply_markup=await main_menu(db, settings, callback.from_user.id)
        )


@router.message(Command("cancel"))
async def on_cancel(message: Message, state: FSMContext, bot: Bot, db: Database, settings: Settings) -> None:
    if message.from_user is None:
        return
    had_state = await state.get_state() is not None
    await remove_prompt_buttons(bot, message.chat.id, state)
    await state.clear()
    await message.answer(
        texts.CANCELLED if had_state else texts.NOTHING_TO_CANCEL,
        reply_markup=await main_menu(db, settings, message.from_user.id),
    )
