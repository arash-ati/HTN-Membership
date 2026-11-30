"""دریافت اختیاری شماره‌ی تماس (فقط اعضای تأییدشده، فقط با دکمه‌ی رسمی تلگرام)."""
from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.types import Message, ReplyKeyboardRemove

from .. import texts
from ..config import Settings
from ..database import Database
from ..messaging import notify_admins

router = Router(name="contact")
router.message.filter(F.chat.type == ChatType.PRIVATE)


def _normalize_phone(raw: str) -> str:
    raw = raw.strip()
    return raw if raw.startswith("+") else f"+{raw}"


@router.message(F.contact)
async def on_contact(message: Message, db: Database, settings: Settings, bot: Bot) -> None:
    user, contact = message.from_user, message.contact
    if user is None or contact is None:
        return

    # فقط شماره‌ی خودِ همین اکانت (نه مخاطب فوروارد‌شده‌ی دیگران)
    if contact.user_id != user.id:
        await message.answer(texts.CONTACT_NOT_OWN, reply_markup=ReplyKeyboardRemove())
        return
    if not await db.is_approved(user.id):
        await message.answer(texts.CONTACT_MEMBERS_ONLY, reply_markup=ReplyKeyboardRemove())
        return

    phone = _normalize_phone(contact.phone_number)
    await db.save_contact(user.id, phone)
    await message.answer(texts.CONTACT_SAVED, reply_markup=ReplyKeyboardRemove())
    await notify_admins(
        bot, settings.admin_ids,
        texts.contact_notification(user.full_name, user.username, user.id, phone),
    )


@router.message(F.text == texts.BTN_CONTACT_SKIP)
async def on_contact_skip(message: Message) -> None:
    await message.answer(texts.CONTACT_SKIPPED, reply_markup=ReplyKeyboardRemove())
