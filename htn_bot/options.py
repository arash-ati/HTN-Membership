"""گزینه‌های ثابت پرسشنامه."""
from __future__ import annotations

DEGREES = (
    "محصل",
    "دیپلم",
    "دانشجو",
    "کاردانی",
    "کارشناسی",
    "کارشناسی ارشد",
    "دکترا",
)

OTHER_PLACE = "متفرقه (تایپ کنید)"
PLACES = (
    "دانشگاه آزاد واحد همدان",
    "دانشگاه بوعلی سینا",
    "دانشگاه زینب کبرا",
    "دانشگاه جباریان",
    "دانشگاه مفتح",
    "دانشگاه پیام نور",
    OTHER_PLACE,
)

# گزینه‌های فیلتر پنل: دانشگاه‌های مشخص + «سایر» (هر چیزی که تایپ شده)
KNOWN_PLACES = tuple(place for place in PLACES if place != OTHER_PLACE)
PLACE_FILTERS = (*KNOWN_PLACES, "سایر محل‌ها")

PANEL_PAGE_SIZE = 5

# پیشنهاد و انتقاد
FEEDBACK_MIN_LENGTH = 5
FEEDBACK_DAILY_LIMIT = 5  # حداکثر پیام در ۲۴ ساعت برای هر کاربر (ضد اسپم)

RESIDENCY = (
    "بله، ساکن همدان هستم",
    "بله، خوابگاهی هستم",
    "خیر، شهر دیگری هستم",
)

# برچسب کوتاه برای دکمه‌ی فیلتر (هم‌ترتیب با RESIDENCY)
RESIDENCY_CHIPS = ("ساکن همدان", "خوابگاهی", "شهر دیگر")

EXPERIENCE_LEVELS = (
    "دانشجو",
    "علاقه‌مند",
    "جونیور (Junior)",
    "میدلور (Mid-level)",
    "سنیور (Senior)",
)

# برچسب کوتاه برای دکمه‌ی فیلتر (هم‌ترتیب با EXPERIENCE_LEVELS)
LEVEL_CHIPS = ("دانشجو", "علاقه‌مند", "جونیور", "میدلور", "سنیور")

assert len(RESIDENCY) == len(RESIDENCY_CHIPS) and len(EXPERIENCE_LEVELS) == len(LEVEL_CHIPS)

# حداکثر طول پاسخ‌های متنی (برای جلوگیری از پیام‌های بیش‌ازحد بلند به ادمین)
MAX_LENGTH = {
    "name": 80,
    "field": 80,
    "place": 80,
    "skills": 400,
    "links": 400,
    "benefit": 1000,
    "feedback": 1000,
    "reply": 1000,
}
