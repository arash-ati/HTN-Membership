"""ابزارهای مشترک هندلرها."""
from __future__ import annotations

import contextlib
from collections.abc import Sequence
from typing import TypeVar

from aiogram import Bot, F
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import texts
from ..callbacks import ChoiceCb

T = TypeVar("T")

# متنی که با «/» شروع نشود (تا دستورها به‌عنوان پاسخ ثبت نشوند)
TEXT = F.text.regexp(r"^[^/]")


async def remember_prompt(state: FSMContext, sent: Message) -> None:
    """شناسه‌ی آخرین پرسش را نگه می‌دارد تا پس از پاسخ متنی، دکمه‌هایش برداشته شود."""
    await state.update_data(prompt_id=sent.message_id)


async def remove_prompt_buttons(bot: Bot, chat_id: int, state: FSMContext) -> None:
    """دکمه‌های پرسش قبلی را برمی‌دارد تا کلیک روی پیام قدیمی گیج‌کننده نباشد."""
    prompt_id = (await state.get_data()).get("prompt_id")
    if prompt_id:
        with contextlib.suppress(TelegramAPIError):
            await bot.edit_message_reply_markup(chat_id=chat_id, message_id=prompt_id, reply_markup=None)


async def pick_choice(callback: CallbackQuery, callback_data: ChoiceCb, choices: Sequence[T],
                      labels: Sequence[str] | None = None) -> tuple[Message, T] | None:
    """گزینه‌ی انتخاب‌شده را برمی‌گرداند.

    دکمه‌ها از پیام برداشته می‌شوند و پاسخ انتخاب‌شده زیر پرسش نوشته می‌شود تا کاربر
    مطمئن شود انتخابش ثبت شده است.
    """
    message = callback.message
    valid = isinstance(message, Message) and 0 <= callback_data.index < len(choices)
    await callback.answer()
    if not valid:
        return None
    shown = (labels if labels is not None else choices)[callback_data.index]
    await message.edit_text(texts.echo_answer(message.html_text, str(shown)), reply_markup=None)
    return message, choices[callback_data.index]
