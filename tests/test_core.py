"""تست‌های هسته‌ی ربات (بدون نیاز به اتصال تلگرام): python -m unittest discover tests"""
import asyncio
import os
import re
import sqlite3
import tempfile
import unittest
from unittest import mock

from htn_bot import dates, texts
from htn_bot.config import ConfigError, Settings
from htn_bot.database import Database
from htn_bot.models import Application, Feedback, FeedbackKind, FeedbackStatus, Field, Status

ANSWERS = {
    Field.NAME: "آرش", Field.DEGREE: "کارشناسی", Field.FIELD: "نرم‌افزار",
    Field.PLACE: "پیام نور", Field.RESIDENT: "بله، ساکن همدان هستم",
    Field.SKILLS: "Python", Field.EXPERIENCE: "جونیور (Junior)",
    Field.LINKS: "ندارد", Field.BENEFIT: "برگزاری ایونت <b>",
}


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.db = Database(os.path.join(self._dir.name, "test.db"))
        asyncio.run(self.db.init())

    def tearDown(self):
        self._dir.cleanup()

    def run_async(self, coro):
        return asyncio.run(coro)

    def _create(self, user_id=1):
        return self.run_async(self.db.create_application(user_id, "arash", "Arash", ANSWERS))

    def test_create_and_get_roundtrip(self):
        app = self._create()
        loaded = self.run_async(self.db.get_application(app.id))
        self.assertEqual(loaded, app)
        self.assertEqual(loaded.status, Status.PENDING)

    def test_active_application_rules(self):
        self.assertFalse(self.run_async(self.db.has_active_application(1)))
        app = self._create()
        self.assertTrue(self.run_async(self.db.has_active_application(1)))
        self.run_async(self.db.transition(app.id, Status.PENDING, Status.REJECTED))
        self.assertFalse(self.run_async(self.db.has_active_application(1)))  # رد‌شده می‌تواند دوباره درخواست دهد

    def test_transition_is_atomic(self):
        app = self._create()
        self.assertTrue(self.run_async(self.db.transition(app.id, Status.PENDING, Status.APPROVED)))
        self.assertFalse(self.run_async(self.db.transition(app.id, Status.PENDING, Status.REJECTED)))
        self.assertTrue(self.run_async(self.db.is_approved(1)))

    def test_contacts(self):
        self.assertIsNone(self.run_async(self.db.get_contact(1)))
        self.run_async(self.db.save_contact(1, "+98900"))
        self.run_async(self.db.save_contact(1, "+98911"))  # بروزرسانی
        self.assertEqual(self.run_async(self.db.get_contact(1)), "+98911")

    def test_init_is_idempotent_with_existing_db(self):
        self.run_async(self.db.init())
        self.assertIsNone(self.run_async(self.db.get_application(999)))

    def test_init_migrates_legacy_applications_and_keeps_existing_rows(self):
        path = os.path.join(self._dir.name, "legacy.db")
        with sqlite3.connect(path) as conn:
            conn.executescript("""
                CREATE TABLE applications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, username TEXT,
                    full_name TEXT, answers TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                    created_at INTEGER NOT NULL
                );
                INSERT INTO applications(user_id, full_name, answers, status, created_at)
                    VALUES (42, 'Legacy', '{"name":"Legacy Form"}', 'rejected', 100);
            """)
        conn.close()

        db = Database(path)
        self.run_async(db.init())
        self.run_async(db.init())
        app = self.run_async(db.get_application(1))
        self.assertEqual((app.user_id, app.status, app.answers["name"]), (42, Status.REJECTED, "Legacy Form"))
        self.assertIsNone(app.rejection_reason)
        self.assertEqual(self.run_async(db.search_admin_audit(limit=5)), ([], 0))


class SearchTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.db = Database(os.path.join(self._dir.name, "test.db"))
        asyncio.run(self.db.init())
        rows = [  # (user, مقطع, محل)
            (1, "کارشناسی", "دانشگاه بوعلی سینا"),
            (2, "کارشناسی", "دانشگاه پیام نور"),
            (3, "کاردانی", "دانشگاه بوعلی سینا"),
            (4, "دیپلم", "شرکت داده‌پردازان"),   # محل متفرقه
        ]
        for user_id, degree, place in rows:
            answers = {**ANSWERS, Field.DEGREE: degree, Field.PLACE: place}
            asyncio.run(self.db.create_application(user_id, None, f"U{user_id}", answers))
        self.known = ("دانشگاه بوعلی سینا", "دانشگاه پیام نور")

    def tearDown(self):
        self._dir.cleanup()

    def search(self, **kwargs):
        apps, total = asyncio.run(self.db.search_applications(limit=10, **kwargs))
        return sorted(a.user_id for a in apps), total

    def test_no_filter_returns_all(self):
        self.assertEqual(self.search(), ([1, 2, 3, 4], 4))

    def test_filter_by_place(self):
        self.assertEqual(self.search(place="دانشگاه بوعلی سینا"), ([1, 3], 2))

    def test_filter_by_degree(self):
        self.assertEqual(self.search(degree="کارشناسی"), ([1, 2], 2))

    def test_filter_other_places(self):
        self.assertEqual(self.search(place_not_in=self.known), ([4], 1))

    def test_combined_filters(self):
        self.assertEqual(self.search(place="دانشگاه بوعلی سینا", degree="کاردانی"), ([3], 1))

    def test_status_filter_and_counts(self):
        asyncio.run(self.db.transition(1, Status.PENDING, Status.APPROVED))
        self.assertEqual(self.search(status=Status.APPROVED), ([1], 1))
        counts = asyncio.run(self.db.count_by_status())
        self.assertEqual(counts, {Status.PENDING: 3, Status.APPROVED: 1})

    def test_pagination_total_is_independent_of_page(self):
        apps, total = asyncio.run(self.db.search_applications(limit=2, offset=2))
        self.assertEqual((len(apps), total), (2, 4))

    def test_newest_first(self):
        apps, _ = asyncio.run(self.db.search_applications(limit=10))
        self.assertEqual([a.user_id for a in apps], [4, 3, 2, 1])

    def test_sql_injection_is_inert(self):
        self.assertEqual(self.search(place="x' OR '1'='1"), ([], 0))


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.db = Database(os.path.join(self._dir.name, "test.db"))
        asyncio.run(self.db.init())

    def tearDown(self):
        self._dir.cleanup()

    def add(self, user_id=1, kind=FeedbackKind.SUGGESTION, body="ایونت بیشتر برگزار کنید", anonymous=False):
        return asyncio.run(self.db.create_feedback(user_id, "u", "کاربر", kind, body, anonymous))

    def test_create_and_get_roundtrip(self):
        created = self.add(anonymous=True)
        self.assertEqual(asyncio.run(self.db.get_feedback(created.id)), created)
        self.assertTrue(created.anonymous)
        self.assertEqual(created.status, FeedbackStatus.NEW)

    def test_filters_counts_and_order(self):
        a = self.add(1, FeedbackKind.SUGGESTION)
        b = self.add(2, FeedbackKind.CRITICISM)
        c = self.add(3, FeedbackKind.CRITICISM)
        asyncio.run(self.db.transition_feedback(b.id, FeedbackStatus.NEW, FeedbackStatus.DONE))
        items, total = asyncio.run(self.db.search_feedback(limit=10))
        self.assertEqual([f.id for f in items], [c.id, b.id, a.id])  # جدیدترین اول
        _, criticisms = asyncio.run(self.db.search_feedback(kind=FeedbackKind.CRITICISM, limit=10))
        self.assertEqual(criticisms, 2)
        done, _ = asyncio.run(self.db.search_feedback(status=FeedbackStatus.DONE, limit=10))
        self.assertEqual([f.id for f in done], [b.id])
        self.assertEqual(asyncio.run(self.db.count_feedback_by_status()),
                         {FeedbackStatus.NEW: 2, FeedbackStatus.DONE: 1})

    def test_transition_is_atomic(self):
        fb = self.add()
        self.assertTrue(asyncio.run(self.db.transition_feedback(fb.id, FeedbackStatus.NEW, FeedbackStatus.DONE)))
        self.assertFalse(asyncio.run(self.db.transition_feedback(fb.id, FeedbackStatus.NEW, FeedbackStatus.DONE)))

    def test_recent_count_for_rate_limit(self):
        self.add(1); self.add(1); self.add(2)
        self.assertEqual(asyncio.run(self.db.count_recent_feedback(1, 0)), 2)
        self.assertEqual(asyncio.run(self.db.count_recent_feedback(1, 2**40)), 0)  # بازه‌ی آینده: هیچ

    def test_anonymous_card_hides_identity(self):
        fb = Feedback(1, 777, "secret_user", "نام واقعی", FeedbackKind.CRITICISM,
                      "سرعت پاسخ‌دهی کم است", True, FeedbackStatus.NEW, 1794744000)
        card = texts.render_feedback(fb)
        self.assertIn("ناشناس", card)
        for leaked in ("777", "secret_user", "نام واقعی"):
            self.assertNotIn(leaked, card)
        self.assertNotIn("نام واقعی", texts.render_feedback_item(1, fb))

    def test_named_card_shows_identity_and_escapes(self):
        fb = Feedback(2, 888, "bob", "Bob", FeedbackKind.PROBLEM, "<script>x</script>",
                      False, FeedbackStatus.DONE, 1794744000)
        card = texts.render_feedback(fb)
        self.assertIn("@bob", card)
        self.assertIn("&lt;script&gt;", card)
        self.assertIn("🐞 گزارش مشکل #2", card)
        self.assertIn("۱۴۰۵/۰۸/۲۴", card)

    def test_list_item_shows_id_username_time_and_text(self):
        fb = Feedback(4, 555, "sara", "سارا", FeedbackKind.SUGGESTION, "کارگاه React برگزار کنید",
                      False, FeedbackStatus.NEW, 1794744000)
        item = texts.render_feedback_item(1, fb)
        for expected in ("سارا", "@sara", "<code>555</code>", "۱۴۰۵/۰۸/۲۴ - ۱۵:۳۰", "کارگاه React برگزار کنید"):
            self.assertIn(expected, item)

    def test_card_and_panel_fit_telegram_limit(self):
        fb = Feedback(1, 1, "u" * 32, "ن" * 64, FeedbackKind.CRITICISM, "ب" * 1000,
                      False, FeedbackStatus.NEW, 1794744000)
        self.assertLess(len(texts.render_feedback(fb)), 4096)
        panel = texts.render_feedback_panel(counts={}, active_filters=["x"], total=5, page=0, pages=1, items=[fb] * 5)
        self.assertLess(len(panel), 4096)

    def test_reply_message_quotes_original_briefly(self):
        text = texts.feedback_reply_to_user(FeedbackKind.SUGGESTION, "ا" * 500, "ممنون <b>")
        self.assertIn("ممنون &lt;b&gt;", text)
        self.assertLess(len(text), 600)


# کلمه‌های محاوره‌ای که نباید در هیچ پیامی بیایند (مرز کلمه برای فارسی و نیم‌فاصله)
_L = "\u0600-\u06FF\u200c"
INFORMAL = ["می‌تونی", "میتونی", "بنویس", "بزن", "بفرست", "انتخاب کن", "وارد کن", "ممنون", "هستی", "داری",
            "ازت", "برات", "بهت", "پیامت", "نظرت", "تو", "خواستی", "بشه", "میشه", "می‌شه", "بذار", "رو",
            "پیدا نشد", "پاسخت", "بدی", "نکن"]


class ToneTests(unittest.TestCase):
    def all_messages(self):
        for name, value in vars(texts).items():
            if name.isupper() and isinstance(value, str):
                yield name, value
            elif name.isupper() and isinstance(value, dict):
                for key, item in value.items():
                    if isinstance(item, str):
                        yield f"{name}[{key}]", item
        app = Application(1, 2, "u", "n", ANSWERS, Status.PENDING, 1794744000)
        fb = Feedback(1, 2, "u", "n", FeedbackKind.CRITICISM, "متن", False, FeedbackStatus.NEW, 1794744000)
        yield "approved()", texts.approved("https://t.me/+x", 7)
        yield "submitted()", texts.submitted(5)
        yield "status()", texts.my_status(Application(1, 2, None, "n", {}, Status.PENDING, 1794744000))
        yield "too_long()", texts.too_long(80)
        yield "progress()", texts.progress(3, 9)
        yield "summary()", texts.render_summary(ANSWERS)
        yield "limit()", texts.feedback_limit_reached(5)
        yield "ask_text()", texts.ask_feedback_text(FeedbackKind.PROBLEM, 1000)
        yield "short()", texts.feedback_too_short(5)
        yield "reply()", texts.feedback_reply_to_user(FeedbackKind.SUGGESTION, "ا", "ب")
        yield "card()", texts.render_application(app)
        yield "fbcard()", texts.render_feedback(fb)

    def test_no_informal_words_anywhere(self):
        found = []
        for name, text in self.all_messages():
            for word in INFORMAL:
                if re.search(rf"(?<![{_L}]){re.escape(word)}(?![{_L}])", text):
                    found.append((name, word))
        self.assertEqual(found, [], f"واژه‌های محاوره‌ای: {found}")

    def test_progress_and_echo_and_summary(self):
        self.assertIn("مرحله‌ی ۳ از ۹", texts.progress(3, 9))
        self.assertEqual(texts.progress(3, 9).count("🟣"), 3)
        self.assertIn("✔️ <b>A&lt;B</b>", texts.echo_answer("سؤال", "A<B"))
        summary = texts.render_summary({**ANSWERS, Field.NAME: "<x>"})
        self.assertIn("&lt;x&gt;", summary)
        self.assertIn("مرور نهایی", summary)
        self.assertLess(len(texts.render_summary({k: "م" * 1000 for k in ANSWERS})), 9500)  # فقط وجود سقف معقول

    def test_welcome_has_no_command_hint(self):
        self.assertNotIn("/feedback", texts.WELCOME)
        self.assertNotIn("پیشنهاد", texts.WELCOME)

    def test_my_status_for_each_state(self):
        for status, expected in ((Status.PENDING, "در حال بررسی"), (Status.APPROVED, "تأیید شده"),
                                 (Status.REJECTED, "دوباره درخواست")):
            app = Application(12, 1, None, "n", {}, status, 1794744000)
            text = texts.my_status(app)
            self.assertIn(expected, text)
            self.assertIn("#۱۲", text)

    def test_submitted_shows_tracking_number_in_persian_digits(self):
        self.assertIn("۱۲", texts.submitted(12))


class DatesTests(unittest.TestCase):
    def test_known_jalali_conversions(self):
        self.assertEqual(dates.gregorian_to_jalali(2024, 3, 20), (1403, 1, 1))   # نوروز ۱۴۰۳
        self.assertEqual(dates.gregorian_to_jalali(2025, 3, 21), (1404, 1, 1))   # نوروز ۱۴۰۴
        self.assertEqual(dates.gregorian_to_jalali(2026, 11, 15), (1405, 8, 24))
        self.assertEqual(dates.gregorian_to_jalali(2025, 3, 20), (1403, 12, 30))  # سال کبیسه

    def test_format_uses_tehran_time_and_persian_digits(self):
        # 2026-11-15 12:00 UTC == 15:30 تهران
        ts = 1794744000
        self.assertEqual(dates.format_datetime(ts), "۱۴۰۵/۰۸/۲۴ - ۱۵:۳۰")


class PanelTextTests(unittest.TestCase):
    def test_render_panel_with_items_and_empty(self):
        app = Application(3, 42, "arash", "A<B>", ANSWERS, Status.PENDING, 1794744000)
        text = texts.render_panel(
            counts={Status.PENDING: 1}, active_filters=[], total=1, page=0, pages=1, applications=[app],
        )
        self.assertIn("۱۴۰۵/۰۸/۲۴", text)
        self.assertIn("پیام نور", text)
        self.assertIn("@arash", text)
        self.assertIn("بدون فیلتر", text)
        self.assertIn("1️⃣", text)
        self.assertIn("🟣 در انتظار: <b>۱</b>", text)
        filtered = texts.render_panel(
            counts={}, active_filters=["🏫 پیام نور", "🎓 دیپلم"], total=0, page=0, pages=1, applications=[],
        )
        self.assertIn(texts.PANEL_EMPTY, filtered)
        self.assertIn("🏫 پیام نور  ·  🎓 دیپلم", filtered)

    def test_panel_page_fits_telegram_limit_in_worst_case(self):
        app = Application(1, 1, "u", "n", {**ANSWERS, Field.NAME: "ن" * 80, Field.DEGREE: "کارشناسی ارشد",
                                           Field.PLACE: "پ" * 80}, Status.APPROVED, 1794744000)
        text = texts.render_panel(
            counts={}, active_filters=["x"] * 3, total=5, page=0, pages=1, applications=[app] * 5,
        )
        self.assertLess(len(text), 4096)

    def test_detail_card_worst_case_fits_and_shows_phone(self):
        longest = {
            Field.NAME: "ن" * 80, Field.DEGREE: "کارشناسی ارشد", Field.FIELD: "ر" * 80,
            Field.PLACE: "پ" * 80, Field.RESIDENT: "بله، ساکن همدان هستم",
            Field.SKILLS: "م" * 400, Field.EXPERIENCE: "میدلور (Mid-level)",
            Field.LINKS: "ل" * 400, Field.BENEFIT: "ب" * 1000,
        }
        app = Application(1, 1, "u" * 32, "n", longest, Status.APPROVED, 1794744000)
        text = texts.render_detail(app, "+989121234567")
        self.assertLess(len(text), 4096)
        self.assertIn("+989121234567", text)
        self.assertIn("تأییدشده", text)


class TextsTests(unittest.TestCase):
    def test_render_escapes_html_and_numbers_in_persian(self):
        app = Application(7, 42, None, "n", {**ANSWERS, Field.NAME: "A<B>"}, Status.PENDING)
        text = texts.render_application(app)
        self.assertIn("#7", text)
        self.assertIn("A&lt;B&gt;", text)
        self.assertIn("برگزاری ایونت &lt;b&gt;", text)
        self.assertIn("<code>42</code>", text)
        self.assertNotIn("<blockquote>", text)  # رنگ آن از دست ربات خارج است
        self.assertEqual(text.count("<b>"), text.count("</b>"))

    def test_render_shows_request_date_when_known(self):
        app = Application(1, 1, "u", "n", ANSWERS, Status.PENDING, 1794744000)
        self.assertIn("۱۴۰۵/۰۸/۲۴ - ۱۵:۳۰", texts.render_application(app))

    def test_render_handles_missing_answers(self):
        app = Application(1, 1, "u", "n", {}, Status.PENDING)
        self.assertIn("-", texts.render_application(app))

    def test_callback_data_fits_telegram_limit(self):
        # ۶۴ بایت: بلندترین حالت ChoiceCb و ReviewCb
        self.assertLess(len("choice:experience:99".encode()), 64)
        self.assertLess(len("review:approve:999999999".encode()), 64)


class ConfigTests(unittest.TestCase):
    ENV = {"BOT_TOKEN": "t", "GROUP_ID": "-100", "ADMIN_IDS": "1, 2"}

    def test_valid(self):
        with mock.patch.dict(os.environ, self.ENV, clear=True), mock.patch("htn_bot.config.load_dotenv"):
            s = Settings.from_env()
        self.assertEqual(s.admin_ids, frozenset({1, 2}))
        self.assertEqual(s.invite_expire_seconds, 7 * 86400)
        self.assertIsNone(s.proxy_url)

    def test_missing_and_invalid(self):
        with mock.patch("htn_bot.config.load_dotenv"):
            with mock.patch.dict(os.environ, {}, clear=True), self.assertRaises(ConfigError):
                Settings.from_env()
            with mock.patch.dict(os.environ, {**self.ENV, "ADMIN_IDS": "x"}, clear=True), self.assertRaises(ConfigError):
                Settings.from_env()


if __name__ == "__main__":
    unittest.main()
