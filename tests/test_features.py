"""تست قابلیت‌های مدیریتی (پنل، نقش‌ها، آمار، خروجی، پیام همگانی، یادآوری، ویرایش پروفایل).

بدون اتصال به تلگرام اجرا می‌شود (Session ساختگی):  python -m unittest discover tests
"""
import asyncio
import csv
import datetime as dt
import io
import os
import tempfile
import unittest

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import ChatInviteLink, Message, MessageId

from htn_bot import audience, broadcasting, callbacks, dates, export, keyboards, options, scheduler, stats, texts
from htn_bot.app import build_dispatcher
from htn_bot.config import Settings
from htn_bot.database import Database
from htn_bot.handlers import get_routers
from htn_bot.models import AuditAction, BotUser, BroadcastStatus, FeedbackKind, NoteTarget, Status

BU_ALI, PAYAM = "دانشگاه بوعلی سینا", "دانشگاه پیام نور"
RES_LOCAL, RES_DORM, RES_OTHER = options.RESIDENCY
JUNIOR, SENIOR = options.EXPERIENCE_LEVELS[2], options.EXPERIENCE_LEVELS[4]


class FakeSession(BaseSession):
    """به‌جای تلگرام، درخواست‌ها را ثبت می‌کند. کاربران موجود در blocked ربات را مسدود کرده‌اند."""

    def __init__(self, blocked=()):
        super().__init__()
        self.calls = []
        self.blocked = set(blocked)
        self.invite_failed = False
        self._counter = 1000

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        raise NotImplementedError

    async def make_request(self, bot, method, timeout=None):
        name = type(method).__name__
        self.calls.append((name, method))
        if name in ("CopyMessage", "SendMessage") and getattr(method, "chat_id", None) in self.blocked:
            raise TelegramForbiddenError(method=method, message="blocked")
        if name == "CopyMessage":
            return MessageId(message_id=1)
        if name == "CreateChatInviteLink":
            if self.invite_failed:
                raise TelegramForbiddenError(method=method, message="invite forbidden")
            return ChatInviteLink(
                invite_link="https://t.me/+test", creator={"id": bot.id, "is_bot": True, "first_name": "bot"},
                creates_join_request=False, is_primary=False, is_revoked=False,
            )
        if name in ("SendMessage", "EditMessageText", "SendDocument"):
            self._counter += 1
            return Message.model_validate({
                "message_id": self._counter, "date": 0,
                "chat": {"id": method.chat_id, "type": "private"},
                "text": getattr(method, "text", None) or "x",
            })
        return True

    def of(self, name):
        return [m for n, m in self.calls if n == name]

    def reset(self):
        self.calls.clear()


def _user(uid):
    return {"id": uid, "is_bot": False, "first_name": f"U{uid}"}


def _chat(uid):
    return {"id": uid, "type": "private"}


class BotTestCase(unittest.IsolatedAsyncioTestCase):
    ADMIN, VIEWER, MEMBER, BLOCKED_MEMBER, REJECTED_USER, STRANGER = 1, 3, 11, 13, 14, 99

    async def asyncSetUp(self):
        broadcasting.SEND_DELAY_SECONDS = 0
        self._dir = tempfile.TemporaryDirectory()
        path = os.path.join(self._dir.name, "t.db")
        self.db = Database(path)
        await self.db.init()
        self.settings = Settings(
            bot_token="123456:ABC", group_id=-100, admin_ids=frozenset({1, 2}), db_path=path,
            invite_expire_days=7, proxy_url=None, viewer_ids=frozenset({3}),
        )
        self.session = FakeSession(blocked={self.BLOCKED_MEMBER})
        self.bot = Bot("123456:ABC", session=self.session)
        for router in get_routers():  # روترها سراسری‌اند؛ برای ساخت Dispatcher تازه در هر تست جدا می‌شوند
            router._parent_router = None
        self.dp = build_dispatcher(self.settings, self.db)
        self._seq = 0

    async def asyncTearDown(self):
        self._dir.cleanup()

    # ---- داده‌ی نمونه
    def answers(self, place, resident, experience, **extra):
        return {"name": "n", "degree": "کارشناسی", "field": "cs", "place": place, "resident": resident,
                "skills": "React", "experience": experience, "links": "ندارم", "benefit": "b", **extra}

    async def add(self, uid, answers, status=Status.APPROVED, created_at=None):
        app = await self.db.create_application(uid, f"u{uid}", f"U{uid}", answers)
        if status is not Status.PENDING:
            await self.db.transition(app.id, Status.PENDING, status)
        if created_at is not None:
            await self.db._execute("UPDATE applications SET created_at = ? WHERE id = ?", (created_at, app.id))
        return app

    async def seed_members(self):
        await self.add(11, self.answers(BU_ALI, RES_LOCAL, JUNIOR))
        await self.add(12, self.answers(BU_ALI, RES_DORM, SENIOR))
        await self.add(13, self.answers(BU_ALI, RES_DORM, JUNIOR))  # ربات را مسدود کرده
        await self.add(14, self.answers(PAYAM, RES_OTHER, JUNIOR), Status.REJECTED)

    # ---- ارسال آپدیت به Dispatcher
    def _next(self):
        self._seq += 1
        return self._seq

    async def message(self, uid, **fields):
        await self.dp.feed_raw_update(self.bot, {"update_id": self._next(), "message": {
            "message_id": self._next(), "date": 0, "chat": _chat(uid), "from": _user(uid), **fields}})

    async def click(self, uid, data, *, user=None, chat=None, markup=None):
        fields = {} if markup is None else {"reply_markup": markup.model_dump(exclude_none=True)}
        await self.dp.feed_raw_update(self.bot, {"update_id": self._next(), "callback_query": {
            "id": str(self._next()), "from": user or _user(uid), "chat_instance": "ci", "data": data,
            "message": {"message_id": self._next(), "date": 0, "chat": chat or _chat(uid),
                        "from": {"id": 999, "is_bot": True, "first_name": "bot"}, "text": "old", **fields}}})

    def edited(self):
        return [m.text for m in self.session.of("EditMessageText")]

    def alerts(self):
        return [m.text for m in self.session.of("AnswerCallbackQuery") if m.show_alert]

    def buttons(self, method="EditMessageText"):
        markup = self.session.of(method)[-1].reply_markup
        return {button.text: button for row in markup.inline_keyboard for button in row}

    def button(self, text, method="EditMessageText"):
        return self.buttons(method)[text]


class DatesTests(unittest.TestCase):
    def test_jalali_roundtrip(self):
        day = dt.date(1995, 1, 1)
        while day < dt.date(2045, 1, 1):
            jalali = dates.gregorian_to_jalali(day.year, day.month, day.day)
            self.assertEqual(dates.jalali_to_gregorian(*jalali), (day.year, day.month, day.day))
            day += dt.timedelta(days=1)

    def test_parse_schedule_time(self):
        now = int(dt.datetime(2026, 12, 3, 10, 0, tzinfo=dates.IRAN_TZ).timestamp())
        fmt = dates.format_datetime
        self.assertEqual(fmt(dates.parse_schedule_time("18:30", now)), "۱۴۰۵/۰۹/۱۲ - ۱۸:۳۰")
        self.assertEqual(fmt(dates.parse_schedule_time("09:00", now)), "۱۴۰۵/۰۹/۱۳ - ۰۹:۰۰")  # امروز گذشته → فردا
        self.assertEqual(fmt(dates.parse_schedule_time("۱۴۰۵-۰۹-۲۰ ۹:۰۵", now)), "۱۴۰۵/۰۹/۲۰ - ۰۹:۰۵")
        for bad in ("", "abc", "25:00", "10:60", "1405/13/01 10:00", "1405/07/31 10:00", "1405/09/20"):
            self.assertIsNone(dates.parse_schedule_time(bad, now), bad)
        self.assertEqual(fmt(dates.tomorrow_at(9, now)), "۱۴۰۵/۰۹/۱۳ - ۰۹:۰۰")


class AudienceAndExportTests(BotTestCase):
    async def test_filters_and_audience(self):
        await self.seed_members()
        _, total = await self.db.search_applications(audience.build_filter(resident=1), limit=10)
        self.assertEqual(total, 2)
        self.assertEqual(await self.db.member_user_ids(audience.build_filter(place=1, level=2, resident=0)), [11])
        self.assertEqual(await self.db.member_user_ids(), [11, 12, 13])  # فقط تأییدشده‌ها

    async def test_stats(self):
        await self.seed_members()
        apps = await self.db.list_applications()
        for period in (callbacks.STATS_WEEKLY, callbacks.STATS_MONTHLY):
            data = stats.compute(apps, period=period)
            self.assertEqual(data.total, 4)
            self.assertEqual(sum(count for _, count in data.trend), 4)
            self.assertLess(len(texts.render_stats(data, scope="همه", updated_at=0)), 4096)
        self.assertIn("📭", texts.render_stats(stats.compute([], period=0), scope="همه", updated_at=0))

    async def test_export_neutralizes_formulas(self):
        await self.add(21, self.answers(BU_ALI, RES_LOCAL, JUNIOR, skills='=HYPERLINK("http://x")'))
        await self.db.save_contact(21, "+989121234567")
        rows = export.build_rows(await self.db.list_applications(), await self.db.all_contacts())
        parsed = list(csv.reader(io.StringIO(export.to_csv(rows).decode("utf-8-sig"))))
        self.assertTrue(any(cell.startswith("'=HYPERLINK") for row in parsed for cell in row))
        self.assertIn('="+989121234567"', parsed[1])
        from openpyxl import load_workbook
        sheet = load_workbook(io.BytesIO(export.to_xlsx(rows))).active
        values = [cell.value for row in sheet.iter_rows(min_row=2) for cell in row]
        self.assertFalse(any(isinstance(v, str) and v.startswith("=") for v in values))
        self.assertIn("+989121234567", values)

    def test_callback_data_fits_telegram_limit(self):
        def check(markup):
            for row in markup.inline_keyboard:
                for button in row:
                    if button.callback_data:
                        self.assertLessEqual(len(button.callback_data.encode()), 64, button.callback_data)

        panel = callbacks.PanelCb(status=2, place=6, degree=6, resident=2, page=99, arg=100000)
        check(keyboards.panel_list_keyboard(panel, [], 9, ("a", "b", "c", "d"), can_export=True))
        check(keyboards.export_format_keyboard(panel))
        bc = callbacks.BcCb(place=6, degree=6, level=4, resident=2)
        check(keyboards.broadcast_audience_keyboard(bc, ("a", "b", "c", "d"), can_compose=True, scheduled_count=3))
        check(keyboards.broadcast_confirm_keyboard())
        check(keyboards.schedule_time_keyboard())
        check(keyboards.stats_keyboard(callbacks.StatsCb(status=2, period=1)))
        user = BotUser(2**52 - 1, "test_user", "Test User")
        users = callbacks.UsersCb(status=3, search=2**31 - 1, page=(2**63 - 1) // options.PANEL_PAGE_SIZE)
        check(keyboards.users_list_keyboard(users, [user], users.page + 1))
        check(keyboards.user_detail_keyboard(users.model_copy(update={"user_id": user.user_id}), user, is_admin=True))


class RolesAndPanelTests(BotTestCase):
    async def test_permissions(self):
        await self.seed_members()
        await self.click(self.VIEWER, callbacks.MENU_BROADCAST)
        await self.click(self.VIEWER, callbacks.ReviewCb(action="approve", app_id=1).pack())
        await self.click(self.STRANGER, callbacks.PanelCb().pack())
        await self.click(self.VIEWER, callbacks.ExportCb(fmt="csv").pack())
        self.assertEqual(self.alerts(), [texts.NO_PERMISSION] * 4)
        self.assertFalse(self.session.of("SendDocument"))

    async def test_viewer_sees_panel_without_admin_actions(self):
        await self.seed_members()
        await self.click(self.VIEWER, callbacks.PanelCb().pack())
        labels = [b.text for r in self.session.of("EditMessageText")[-1].reply_markup.inline_keyboard for b in r]
        self.assertNotIn(texts.BTN_PANEL_EXPORT, labels)
        self.session.reset()
        await self.click(self.ADMIN, callbacks.PanelCb().pack())
        labels = [b.text for r in self.session.of("EditMessageText")[-1].reply_markup.inline_keyboard for b in r]
        self.assertIn(texts.BTN_PANEL_EXPORT, labels)
        self.session.reset()
        await self.click(self.ADMIN, callbacks.PanelCb(view="list", resident=1).pack())
        self.assertIn("۲ مورد", self.edited()[-1])

    async def test_stats_and_export_flow(self):
        await self.seed_members()
        await self.click(self.VIEWER, callbacks.MENU_STATS)
        self.assertIn("آمار HTN", self.edited()[-1])
        await self.click(self.ADMIN, callbacks.ExportCb(fmt="xlsx", resident=1).pack())
        doc = self.session.of("SendDocument")[0]
        self.assertTrue(doc.document.filename.endswith(".xlsx"))
        self.assertIn("۲ ردیف", doc.caption)


class UsersTests(BotTestCase):
    async def test_existing_applicant_is_listed_once_with_latest_application(self):
        uid = 2**40 + 123
        old = await self.db.create_application(uid, "old_user", "Old Name", {"name": "Old Form"})
        await self.db.transition(old.id, Status.PENDING, Status.REJECTED)
        latest = await self.db.create_application(uid, "new_user", "Telegram Name", {"name": "<New Form>"})
        await self.db.transition(latest.id, Status.PENDING, Status.APPROVED)
        await self.db.save_contact(uid, "+989001234567")

        await self.message(self.VIEWER, text="/start")
        await self.click(self.VIEWER, self.button(texts.BTN_USERS, "SendMessage").callback_data)
        self.assertIn("۲ کاربر", self.edited()[-1])  # متقاضی و ناظر
        details = self.button("Telegram Name · @new_user").callback_data
        await self.click(self.VIEWER, details)
        card = self.edited()[-1]
        for content in (f"<code>{uid}</code>", "@new_user", "&lt;New Form&gt;", f"#{latest.id}", "تأییدشده"):
            self.assertIn(content, card)
        self.assertNotIn("+989001234567", card)
        self.assertEqual(self.button(texts.BTN_USER_PRIVATE_CHAT).url, "https://t.me/new_user")

        await self.message(uid, text="/start", **{"from": {**_user(uid), "username": "current_user"}})
        await self.click(self.VIEWER, callbacks.UsersCb().pack())
        self.assertIn("۲ کاربر", self.edited()[-1])
        details = self.button(f"U{uid} · @current_user").callback_data
        await self.click(self.ADMIN, details)
        self.assertIn("+989001234567", self.edited()[-1])
        self.assertEqual(self.button(texts.BTN_USER_PRIVATE_CHAT).url, "https://t.me/current_user")

    async def test_private_interactions_record_users_and_refresh_their_identity(self):
        uid = self.STRANGER
        await self.message(uid, text="/start", **{"from": {**_user(uid), "username": "old_handle"}})
        await self.message(self.ADMIN, text="/users")
        details = self.button(f"U{uid} · @old_handle", "SendMessage").callback_data

        await self.click(uid, callbacks.SHOW_RULES, user={**_user(uid), "first_name": "Renamed <name>"})
        await self.click(self.ADMIN, details)
        card = self.edited()[-1]
        self.assertIn("Renamed &lt;name&gt;", card)
        self.assertIn(f"<code>{uid}</code>", card)
        self.assertIn(texts.USERS_NO_APPLICATION, card)
        self.assertNotIn("@old_handle", card)
        self.assertEqual(self.button(texts.BTN_USER_PRIVATE_CHAT).url, f"tg://user?id={uid}")

    async def test_back_from_details_restores_the_users_page(self):
        for index in range(options.PANEL_PAGE_SIZE):
            await self.db.save_bot_user(100 + index, None, f"Z{index}")
        await self.message(self.ADMIN, text="/users")
        await self.click(self.ADMIN, self.button(texts.BTN_PANEL_NEXT, "SendMessage").callback_data)
        self.assertIn("صفحه ۲ از ۲", self.edited()[-1])
        last_index = options.PANEL_PAGE_SIZE - 1
        await self.click(self.ADMIN, self.button(f"Z{last_index} · {100 + last_index}").callback_data)
        await self.click(self.ADMIN, self.button(texts.BTN_PANEL_BACK_TO_LIST).callback_data)
        self.assertIn("صفحه ۲ از ۲", self.edited()[-1])

    async def test_users_list_requires_a_private_staff_chat(self):
        group = {"id": -100, "type": "supergroup"}
        list_data = callbacks.UsersCb().pack()
        detail_data = callbacks.UsersCb(view=callbacks.VIEW_DETAIL, user_id=self.MEMBER).pack()
        await self.message(self.ADMIN, text="/users", chat=group)
        for data in (list_data, detail_data):
            await self.click(self.ADMIN, data, chat=group)
            await self.click(self.STRANGER, data)
        self.assertEqual(self.alerts(), [texts.NO_PERMISSION] * 4)
        self.assertFalse(self.edited())
        self.assertFalse(self.session.of("SendMessage"))
        self.assertIsNone(await self.db.get_bot_user(self.ADMIN))

    async def test_filters_by_latest_status_and_users_without_applications(self):
        old = await self.db.create_application(self.MEMBER, "old_user", "Old Name", {})
        await self.db.transition(old.id, Status.PENDING, Status.REJECTED)
        await self.db.create_application(self.MEMBER, "current", "Pending Name", {})
        rejected = await self.db.create_application(self.REJECTED_USER, None, "Rejected Name", {})
        await self.db.transition(rejected.id, Status.PENDING, Status.REJECTED)
        await self.db.save_bot_user(self.STRANGER, None, "Never Applied")

        # دکمه‌ی ذخیره‌شده از نسخه‌ی قبل هم فهرست را باز می‌کند.
        await self.click(self.VIEWER, "users:list:0:0")
        picker = self.button("📌 وضعیت").callback_data
        for status, matching in ((Status.PENDING, "Pending Name · @current"),
                                 (Status.REJECTED, f"Rejected Name · {self.REJECTED_USER}")):
            await self.click(self.VIEWER, picker)
            await self.click(self.VIEWER, self.button(texts.STATUS_TITLES[status]).callback_data)
            self.assertIn("۱ کاربر", self.edited()[-1])
            self.assertIn(matching, self.buttons())
            self.assertNotIn("Old Name · @old_user", self.buttons())

        await self.click(self.VIEWER, picker)
        await self.click(self.VIEWER, self.button(texts.USERS_STATUS_LABELS[-1]).callback_data)
        self.assertIn("۲ کاربر", self.edited()[-1])  # ناظر و کاربری که فرم ندارد
        self.assertIn(f"Never Applied · {self.STRANGER}", self.buttons())
        self.assertNotIn("Pending Name · @current", self.buttons())

    async def test_search_combines_with_status_and_survives_pagination_and_back(self):
        for index in range(options.PANEL_PAGE_SIZE + 1):
            await self.add(200 + index, {"name": "ÉQUIPE <HTN>"})
        await self.add(300, {"name": "ÉQUIPE <HTN>"}, Status.REJECTED)

        await self.click(self.ADMIN, callbacks.UsersCb(status=1).pack())
        await self.click(self.ADMIN, self.button(texts.BTN_USERS_SEARCH).callback_data)
        await self.message(self.ADMIN, text="équipe <htn>")
        self.assertIn("équipe &lt;htn&gt;", self.session.of("SendMessage")[-1].text)
        await self.click(self.ADMIN, self.button(texts.BTN_PANEL_NEXT, "SendMessage").callback_data)
        self.assertIn("صفحه ۲ از ۲", self.edited()[-1])
        uid = 200 + options.PANEL_PAGE_SIZE
        await self.click(self.ADMIN, self.button(f"U{uid} · @u{uid}").callback_data)
        await self.click(self.ADMIN, self.button(texts.BTN_PANEL_BACK_TO_LIST).callback_data)
        self.assertIn("صفحه ۲ از ۲", self.edited()[-1])
        self.assertIn("équipe &lt;htn&gt;", self.edited()[-1])
        await self.click(self.ADMIN, self.button(texts.BTN_USERS_CLEAR_SEARCH).callback_data)
        self.assertNotIn("équipe", self.edited()[-1])
        self.assertIn(texts.STATUS_TITLES[Status.APPROVED], self.edited()[-1])

    async def test_search_matches_telegram_name_handle_and_exact_localized_id(self):
        await self.db.save_bot_user(42, "SomeHandle42", "آرش کیانی")
        await self.db.save_bot_user(142, "OtherHandle", "آرش دیگر")
        search = callbacks.UsersCb(view=callbacks.VIEW_SEARCH).pack()
        for query in ("كياني", "@SOMEHANDLE", "۰۴۲"):
            await self.click(self.VIEWER, search)
            await self.message(self.VIEWER, text=query)
            self.assertIn("۱ کاربر", self.session.of("SendMessage")[-1].text)
            self.assertIn("آرش کیانی · @SomeHandle42", self.buttons("SendMessage"))
        old_result = self.button("آرش کیانی · @SomeHandle42", "SendMessage").callback_data
        await self.click(self.VIEWER, search)
        await self.message(self.VIEWER, text="%_'")
        self.assertIn(texts.PANEL_EMPTY, self.session.of("SendMessage")[-1].text)
        await self.click(self.VIEWER, old_result)
        self.assertEqual(self.alerts()[-1], texts.USERS_SEARCH_EXPIRED)


class AdminActionsTests(BotTestCase):
    async def test_rejection_preserves_the_first_reason_and_notifies_only_the_applicant(self):
        app = await self.db.create_application(self.MEMBER, None, "Applicant", {})
        panel = callbacks.PanelCb(view=callbacks.VIEW_DETAIL, arg=app.id).pack()
        await self.click(self.ADMIN, panel)
        reject = self.button(texts.BTN_REJECT).callback_data
        markup = self.session.of("EditMessageText")[-1].reply_markup
        await self.click(self.ADMIN, reject, markup=markup)
        self.assertEqual((await self.db.get_application(app.id)).status, Status.PENDING)
        await self.message(self.ADMIN, text="/cancel")
        await self.message(self.ADMIN, text="this should not reject")
        self.assertEqual((await self.db.get_application(app.id)).status, Status.PENDING)

        for actor in (self.ADMIN, 2):
            await self.click(actor, reject, markup=markup)
        await self.message(self.ADMIN, text="  ")
        self.assertEqual(self.session.of("SendMessage")[-1].text, texts.USE_TEXT)
        self.session.reset()

        await asyncio.gather(self.message(self.ADMIN, text="<First reason>"), self.message(2, text="<Second reason>"))
        rejected = await self.db.get_application(app.id)
        self.assertEqual(rejected.status, Status.REJECTED)
        self.assertIn(rejected.rejection_reason, ("<First reason>", "<Second reason>"))
        notifications = [method.text for method in self.session.of("SendMessage") if method.chat_id == self.MEMBER]
        self.assertEqual(notifications, [texts.rejected(rejected)])
        self.assertIn(f"&lt;{rejected.rejection_reason[1:-1]}&gt;", notifications[0])
        self.assertIn(texts.ADMIN_ALREADY_REVIEWED, [m.text for m in self.session.of("SendMessage")])
        self.assertIn(texts.BTN_PANEL_BACK_TO_LIST, self.buttons())
        self.assertIn(texts.BTN_MESSAGE_VIA_BOT, self.buttons())
        self.assertNotIn(texts.BTN_REJECT, self.buttons())
        entries, total = await self.db.search_admin_audit(limit=5)
        actor = self.ADMIN if rejected.rejection_reason == "<First reason>" else 2
        self.assertEqual(total, 1)
        self.assertEqual((entries[0].actor_id, entries[0].action, entries[0].target_id),
                         (actor, AuditAction.APPLICATION_REJECTED, app.id))

        await self.click(self.MEMBER, callbacks.MENU_STATUS)
        self.assertEqual(self.edited()[-1], texts.my_status(rejected))
        self.assertIn("دلیل رد", self.edited()[-1])
        await self.click(self.VIEWER, panel)
        self.assertNotIn("دلیل رد", self.edited()[-1])

    async def test_approval_rollback_and_retry_are_audited(self):
        app = await self.db.create_application(self.MEMBER, None, "Applicant", {})
        approve = callbacks.ReviewCb(action=callbacks.APPROVE, app_id=app.id).pack()
        self.session.invite_failed = True
        with self.assertLogs("htn_bot.handlers.admin", level="ERROR"):
            await self.click(2, approve)
        self.assertEqual((await self.db.get_application(app.id)).status, Status.PENDING)
        self.assertEqual(self.alerts(), [texts.ADMIN_INVITE_FAILED])
        self.session.invite_failed = False
        await self.click(self.ADMIN, approve)
        await self.click(2, approve)
        self.assertEqual((await self.db.get_application(app.id)).status, Status.APPROVED)
        self.assertEqual(len(self.session.of("CreateChatInviteLink")), 2)
        entries, _ = await self.db.search_admin_audit(limit=10)
        self.assertEqual([(entry.actor_id, entry.action, entry.target_id) for entry in entries], [
            (self.ADMIN, AuditAction.APPLICATION_APPROVED, app.id),
            (2, AuditAction.APPROVAL_REVERTED, app.id),
            (2, AuditAction.APPLICATION_APPROVED, app.id),
        ])

    async def test_internal_notes_are_separate_by_target_and_require_an_admin(self):
        app = await self.db.create_application(self.MEMBER, None, "Applicant", {})
        detail = callbacks.PanelCb(view=callbacks.VIEW_DETAIL, arg=app.id).pack()
        await self.click(self.VIEWER, detail)
        self.assertNotIn(texts.BTN_ADMIN_NOTES, self.buttons())
        await self.click(self.ADMIN, detail)
        app_notes = self.button(texts.BTN_ADMIN_NOTES).callback_data
        await self.click(self.ADMIN, app_notes)
        await self.click(self.ADMIN, self.button(texts.BTN_ADMIN_ADD_NOTE, "SendMessage").callback_data)
        await self.message(self.ADMIN, text="<internal application note>")
        await self.click(2, app_notes)
        self.assertIn("&lt;internal application note&gt;", self.session.of("SendMessage")[-1].text)

        await self.click(self.ADMIN, callbacks.UsersCb(view=callbacks.VIEW_DETAIL, user_id=self.MEMBER).pack())
        user_notes = self.button(texts.BTN_ADMIN_NOTES).callback_data
        await self.click(self.ADMIN, user_notes)
        self.assertIn(texts.ADMIN_NOTES_EMPTY, self.session.of("SendMessage")[-1].text)
        await self.click(self.ADMIN, self.button(texts.BTN_ADMIN_ADD_NOTE, "SendMessage").callback_data)
        await self.message(self.ADMIN, text="User note")
        for target, target_id, body in ((NoteTarget.APPLICATION, app.id, "<internal application note>"),
                                        (NoteTarget.USER, self.MEMBER, "User note")):
            notes, total = await self.db.search_admin_notes(target, target_id, limit=5)
            self.assertEqual(total, 1)
            self.assertEqual((notes[0].author_id, notes[0].body), (self.ADMIN, body))
        entries, _ = await self.db.search_admin_audit(limit=5)
        self.assertEqual([(entry.action, entry.target_id) for entry in entries], [
            (AuditAction.USER_NOTE_ADDED, self.MEMBER), (AuditAction.APPLICATION_NOTE_ADDED, app.id),
        ])

        self.session.reset()
        await self.click(self.VIEWER, app_notes)
        await self.click(self.ADMIN, user_notes, chat={"id": -100, "type": "supergroup"})
        self.assertEqual(self.alerts(), [texts.NO_PERMISSION] * 2)
        self.assertFalse(self.session.of("SendMessage"))
        self.assertFalse(self.edited())

    async def test_send_via_bot_from_both_cards_reports_blocked_user(self):
        await self.db.save_bot_user(self.STRANGER, None, "No application")
        group = {"id": -100, "type": "supergroup"}
        await self.click(self.ADMIN, callbacks.UsersCb(view=callbacks.VIEW_DETAIL, user_id=self.STRANGER).pack())
        send = self.button(texts.BTN_MESSAGE_VIA_BOT).callback_data
        await self.click(self.VIEWER, send)
        await self.click(self.ADMIN, send, chat=group)
        self.assertEqual(self.alerts(), [texts.NO_PERMISSION] * 2)
        await self.click(self.ADMIN, send)
        self.assertIn(f"<code>{self.STRANGER}</code>", self.session.of("SendMessage")[-1].text)
        await self.message(self.ADMIN, text="Hello <HTN>")
        await self.message(self.ADMIN, text="Another message without opening the button")
        delivered = [m.text for m in self.session.of("SendMessage") if m.chat_id == self.STRANGER]
        self.assertEqual(delivered, [texts.message_from_admin("Hello <HTN>")])
        self.assertIn(texts.ADMIN_MESSAGE_SENT, [m.text for m in self.session.of("SendMessage")])

        blocked = await self.db.create_application(self.BLOCKED_MEMBER, None, "Blocked", {})
        await self.click(self.ADMIN, callbacks.PanelCb(view=callbacks.VIEW_DETAIL, arg=blocked.id).pack())
        await self.click(self.ADMIN, self.button(texts.BTN_MESSAGE_VIA_BOT).callback_data)
        with self.assertLogs("htn_bot.messaging", level="ERROR"):
            await self.message(self.ADMIN, text="Hello")
        self.assertEqual(self.session.of("SendMessage")[-1].text, texts.ADMIN_DELIVERY_FAILED)
        entries, _ = await self.db.search_admin_audit(limit=10)
        self.assertEqual([(e.action, e.target_id) for e in entries], [
            (AuditAction.USER_MESSAGE_FAILED, self.BLOCKED_MEMBER), (AuditAction.USER_MESSAGED, self.STRANGER),
        ])

    async def test_audit_navigation_permissions_and_feedback_actions(self):
        feedback = await self.db.create_feedback(self.MEMBER, None, "Applicant", FeedbackKind.SUGGESTION, "Test")
        await self.click(2, callbacks.FbActionCb(action=callbacks.FB_DONE, feedback_id=feedback.id).pack())
        await self.click(self.ADMIN, callbacks.FbActionCb(action=callbacks.FB_REPLY, feedback_id=feedback.id).pack())
        await self.message(self.ADMIN, text="Thanks")
        for target in range(options.PANEL_PAGE_SIZE):
            await self.db.record_admin_action(self.ADMIN, AuditAction.USER_NOTE_ADDED, 100 + target)

        await self.message(self.VIEWER, text="/start")
        self.assertNotIn(texts.BTN_ADMIN_AUDIT, self.buttons("SendMessage"))
        await self.message(self.ADMIN, text="/start")
        audit = self.button(texts.BTN_ADMIN_AUDIT, "SendMessage").callback_data
        await self.click(self.ADMIN, audit)
        self.assertIn("۷ رویداد", self.edited()[-1])
        await self.message(self.ADMIN, text="/audit")
        next_page = self.button(texts.BTN_PANEL_NEXT, "SendMessage").callback_data
        await self.click(self.ADMIN, next_page)
        for title in ("پاسخ به پیشنهاد یا انتقاد", "بررسی پیشنهاد یا انتقاد", "ادمین: <code>2</code>"):
            self.assertIn(title, self.edited()[-1])
        self.session.reset()
        await self.click(self.VIEWER, next_page)
        await self.click(self.ADMIN, audit, chat={"id": -100, "type": "supergroup"})
        self.assertEqual(self.alerts(), [texts.NO_PERMISSION] * 2)
        self.assertFalse(self.edited())


class ProfileEditTests(BotTestCase):
    async def test_member_edits_profile(self):
        await self.seed_members()
        await self.click(self.REJECTED_USER, callbacks.MENU_PROFILE)
        self.assertIn(texts.NOT_MEMBER, self.edited()[-1])

        await self.click(self.MEMBER, callbacks.EDIT_SKILLS)
        await self.message(self.MEMBER, text="Vue, Go")
        self.assertEqual((await self.db.latest_approved(self.MEMBER)).answers["skills"], "Vue, Go")
        await self.click(self.MEMBER, callbacks.EDIT_LINKS)
        await self.message(self.MEMBER, text="https://github.com/x")
        self.assertEqual((await self.db.latest_approved(self.MEMBER)).answers["links"], "https://github.com/x")
        await self.click(self.MEMBER, callbacks.EDIT_LINKS)
        await self.click(self.MEMBER, callbacks.CLEAR_LINKS)
        self.assertEqual((await self.db.latest_approved(self.MEMBER)).answers["links"], texts.SKIPPED_ANSWER)

        await self.click(self.MEMBER, callbacks.EDIT_SKILLS)
        self.session.reset()
        await self.message(self.MEMBER, text="x" * 500)  # بیش از حد مجاز: ذخیره نمی‌شود
        self.assertIn("طولانی", self.session.of("SendMessage")[-1].text)
        self.assertEqual((await self.db.latest_approved(self.MEMBER)).answers["skills"], "Vue, Go")

    async def test_menu_button_only_for_members(self):
        await self.seed_members()
        for uid, expected in ((self.MEMBER, True), (self.REJECTED_USER, False)):
            self.session.reset()
            await self.message(uid, text="/start")
            markup = self.session.of("SendMessage")[-1].reply_markup
            self.assertEqual(texts.BTN_PROFILE in [b.text for r in markup.inline_keyboard for b in r], expected)


class BroadcastTests(BotTestCase):
    async def compose(self, **filters):
        """ادمین مخاطبان را انتخاب می‌کند و پیام (یک عکس) را می‌فرستد؛ می‌ماند روی صفحه‌ی تأیید."""
        await self.click(self.ADMIN, callbacks.MENU_BROADCAST)
        await self.click(self.ADMIN, callbacks.BcCb(view="compose", **filters).pack())
        await self.message(self.ADMIN, photo=[{"file_id": "f", "file_unique_id": "u", "width": 1, "height": 1}],
                           caption="اطلاعیه")

    async def test_send_now_reports_failures_and_ignores_double_click(self):
        await self.seed_members()
        await self.click(self.ADMIN, callbacks.MENU_BROADCAST)
        self.assertIn("۳ نفر", self.edited()[-1])
        await self.click(self.ADMIN, callbacks.BcCb(view="pick_level", place=1, level=2).pack())
        self.assertIn(texts.BC_PICK_LEVEL, self.edited()[-1])

        self.session.reset()
        await self.compose(place=1, level=2)  # بوعلی + جونیور → ۱۱ و ۱۳
        self.assertIn("۲ نفر", self.session.of("SendMessage")[-1].text)
        self.session.reset()
        await self.click(self.ADMIN, callbacks.BC_CONFIRM)
        self.assertEqual(sorted(m.chat_id for m in self.session.of("CopyMessage")), [11, 13])
        self.assertTrue(any("۱ نفر" in t and "ناموفق" in t for t in self.edited()))
        self.session.reset()
        await self.click(self.ADMIN, callbacks.BC_CONFIRM)
        self.assertFalse(self.session.of("CopyMessage"))
        entries, total = await self.db.search_admin_audit(limit=10)
        self.assertEqual(total, 1)
        self.assertEqual((entries[0].actor_id, entries[0].action), (self.ADMIN, AuditAction.BROADCAST_NOW))

    async def test_schedule_list_cancel_and_run(self):
        await self.seed_members()
        await self.compose(place=1, level=2)
        await self.click(self.ADMIN, callbacks.BC_SCHEDULE)
        self.assertIn(texts.BC_SCHEDULE_ASK, self.edited()[-1])

        # ورودی نامعتبر / گذشته / خیلی دور
        for bad, expected in (("سلام", texts.BC_TIME_INVALID), ("1390/01/01 10:00", texts.BC_TIME_TOO_SOON)):
            self.session.reset()
            await self.message(self.ADMIN, text=bad)
            self.assertEqual(self.session.of("SendMessage")[-1].text, expected)

        # انتخاب فردا ۹ صبح و تأیید
        await self.click(self.ADMIN, callbacks.BC_TOMORROW_MORNING)
        self.assertIn("ارسال در", self.edited()[-1])
        await self.click(self.ADMIN, callbacks.BC_SCHEDULE_OK)
        pending = await self.db.list_scheduled_broadcasts()
        self.assertEqual(len(pending), 1)
        job = pending[0]
        self.assertEqual(job.created_by, self.ADMIN)
        self.assertEqual(dates.format_datetime(job.send_at)[-5:], "۰۹:۰۰")
        self.assertEqual((job.filters["place"], job.filters["level"]), (1, 2))

        # فهرست و لغو
        self.session.reset()
        await self.click(self.ADMIN, callbacks.BcSchedCb().pack())
        self.assertIn(f"#{dates.to_persian_digits(job.id)}", self.edited()[-1])
        cancelled_id = job.id
        await self.click(2, callbacks.BcSchedCb(action="cancel", arg=job.id).pack())
        await self.click(2, callbacks.BcSchedCb(action="cancel", arg=job.id).pack())
        self.assertEqual((await self.db.get_scheduled_broadcast(job.id)).status, BroadcastStatus.CANCELLED)
        self.assertEqual(await scheduler.run_due_broadcasts(self.bot, self.db, now=job.send_at + 5), 0)

        # یک پیام دیگر با زمان تایپ‌شده (تاریخ شمسی)
        await self.compose(place=1, level=2)
        await self.click(self.ADMIN, callbacks.BC_SCHEDULE)
        future = dt.datetime.now(dates.IRAN_TZ) + dt.timedelta(days=10)
        jy, jm, jd = dates.gregorian_to_jalali(future.year, future.month, future.day)
        await self.message(self.ADMIN, text=f"{jy}/{jm:02d}/{jd:02d} 09:00")
        await self.click(self.ADMIN, callbacks.BC_SCHEDULE_OK)
        job = (await self.db.list_scheduled_broadcasts())[0]

        # هنوز زمانش نرسیده؛ بعد از زمان مقرر ارسال می‌شود و گزارش به سازنده می‌رسد
        self.session.reset()
        self.assertEqual(await scheduler.run_due_broadcasts(self.bot, self.db, now=job.send_at - 60), 0)
        self.assertEqual(await scheduler.run_due_broadcasts(self.bot, self.db, now=job.send_at + 5), 1)
        self.assertEqual(sorted(m.chat_id for m in self.session.of("CopyMessage")), [11, 13])
        done = await self.db.get_scheduled_broadcast(job.id)
        self.assertEqual((done.status, done.sent_count, done.failed_count), (BroadcastStatus.SENT, 1, 1))
        self.assertTrue(any(m.chat_id == self.ADMIN and "زمان‌بندی‌شده" in m.text
                            for m in self.session.of("SendMessage")))
        self.session.reset()
        self.assertEqual(await scheduler.run_due_broadcasts(self.bot, self.db, now=job.send_at + 10), 0)  # تکراری نیست
        self.assertFalse(self.session.of("CopyMessage"))
        entries, _ = await self.db.search_admin_audit(limit=10)
        self.assertEqual([(entry.actor_id, entry.action, entry.target_id) for entry in entries], [
            (self.ADMIN, AuditAction.BROADCAST_SENT, job.id),
            (self.ADMIN, AuditAction.BROADCAST_SCHEDULED, job.id),
            (2, AuditAction.BROADCAST_CANCELLED, cancelled_id),
            (self.ADMIN, AuditAction.BROADCAST_SCHEDULED, cancelled_id),
        ])

    async def test_missed_and_interrupted(self):
        await self.seed_members()
        now = 2_000_000_000
        late = await self.db.create_scheduled_broadcast(1, 1, 5, {}, now)
        self.assertEqual(await scheduler.run_due_broadcasts(self.bot, self.db, now=now + 3 * 3600), 1)
        self.assertEqual((await self.db.get_scheduled_broadcast(late)).status, BroadcastStatus.MISSED)
        self.assertFalse(self.session.of("CopyMessage"))

        stuck = await self.db.create_scheduled_broadcast(1, 1, 6, {}, now)
        await self.db.transition_broadcast(stuck, BroadcastStatus.PENDING, BroadcastStatus.SENDING)
        self.session.reset()
        await scheduler.recover_interrupted(self.bot, self.db)
        self.assertEqual((await self.db.get_scheduled_broadcast(stuck)).status, BroadcastStatus.FAILED)
        self.assertIn("قطع", self.session.of("SendMessage")[-1].text)
        entries, _ = await self.db.search_admin_audit(limit=10)
        self.assertEqual([entry.action for entry in entries], [
            AuditAction.BROADCAST_INTERRUPTED, AuditAction.BROADCAST_SCHEDULED,
            AuditAction.BROADCAST_MISSED, AuditAction.BROADCAST_SCHEDULED,
        ])


class ReminderTests(BotTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        # یک ظهر (ساعت ۱۲ به وقت تهران، داخل بازه‌ی مجاز یادآوری) به‌عنوان «اکنون» در تست‌ها
        self.noon = int(dt.datetime(2026, 12, 3, 12, 0, tzinfo=dates.IRAN_TZ).timestamp())

    async def pending(self, uid, hours_old, status=Status.PENDING):
        """درخواستی که در لحظه‌ی «اکنونِ» تست، hours_old ساعت پیش ثبت شده است."""
        return await self.add(uid, self.answers(BU_ALI, RES_LOCAL, JUNIOR), status,
                              created_at=self.noon - hours_old * 3600)

    def reminders(self):
        return [m for m in self.session.of("SendMessage") if "درخواست‌های معطل" in m.text]

    async def test_reminds_once_per_window_and_repeats(self):
        await self.pending(31, 49)
        await self.pending(32, 10)   # هنوز زود است
        await self.pending(33, 100, Status.APPROVED)  # بررسی شده

        remind = lambda now: scheduler.send_due_reminders(self.bot, self.db, self.settings, now=now)
        self.assertEqual(await remind(self.noon), 1)
        self.assertEqual(sorted(m.chat_id for m in self.reminders()), [1, 2])      # فقط ادمین‌ها، نه ناظر
        self.assertIn("۲ روز و ۱ ساعت", self.reminders()[0].text)
        self.session.reset()
        self.assertEqual(await remind(self.noon + 3600), 0)                         # هنوز ۲۴ ساعت نگذشته
        self.assertEqual(await remind(self.noon + 25 * 3600), 1)                    # تکرار روزانه
        self.assertEqual(len(self.reminders()), 2)

    async def test_quiet_hours_disabled_and_once_only(self):
        await self.pending(31, 60)
        night = self.noon - 9 * 3600  # ساعت ۳ بامداد
        self.assertEqual(await scheduler.send_due_reminders(self.bot, self.db, self.settings, now=night), 0)
        import dataclasses
        off = dataclasses.replace(self.settings, reminder_after_hours=0)
        self.assertEqual(await scheduler.send_due_reminders(self.bot, self.db, off, now=self.noon), 0)
        once = dataclasses.replace(self.settings, reminder_repeat_hours=0)
        self.assertEqual(await scheduler.send_due_reminders(self.bot, self.db, once, now=self.noon), 1)
        self.assertEqual(await scheduler.send_due_reminders(self.bot, self.db, once, now=self.noon + 10 * 86400), 0)

    async def test_not_marked_when_nobody_received_it(self):
        await self.pending(31, 60)
        self.session.blocked |= {1, 2}
        self.assertEqual(await scheduler.send_due_reminders(self.bot, self.db, self.settings, now=self.noon), 0)
        self.session.blocked.clear()
        self.assertEqual(await scheduler.send_due_reminders(self.bot, self.db, self.settings, now=self.noon), 1)

    async def test_reminder_buttons_open_pending_detail(self):
        app = await self.pending(31, 60)
        await scheduler.send_due_reminders(self.bot, self.db, self.settings, now=self.noon)
        markup = self.reminders()[0].reply_markup
        first = callbacks.PanelCb.unpack(markup.inline_keyboard[0][0].callback_data)
        self.assertEqual((first.view, first.status, first.arg), (callbacks.VIEW_DETAIL, 0, app.id))


class ConfigTests(unittest.TestCase):
    def test_roles_and_reminder_settings(self):
        env = {"BOT_TOKEN": "1:x", "GROUP_ID": "-100", "ADMIN_IDS": "1,2", "VIEWER_IDS": "2, 3",
               "REMINDER_AFTER_HOURS": "72", "REMINDER_REPEAT_HOURS": "0"}
        from unittest import mock
        with mock.patch.dict(os.environ, env, clear=False), mock.patch("htn_bot.config.load_dotenv"):
            settings = Settings.from_env()
        self.assertTrue(settings.is_admin(1) and not settings.is_admin(3))
        self.assertTrue(settings.is_staff(3) and not settings.is_staff(9))
        self.assertEqual(settings.viewer_ids, frozenset({3}))  # ادمین‌ها از ناظرها حذف می‌شوند
        self.assertEqual((settings.reminder_after_hours, settings.reminder_repeat_hours), (72, 0))


if __name__ == "__main__":
    unittest.main()
