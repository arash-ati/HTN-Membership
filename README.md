# HTN Bot

[فارسی](#فارسی) · [English](#english)

------------------------------------------------------------------------

`<a id="فارسی">`{=html}`</a>`{=html}

## فارسی

**HTN Bot** ربات تلگرام شبکه تخصصی فناوری همدان (Hamadan Tech Network)
است که فرایند ثبت‌نام و بررسی درخواست‌های عضویت، مدیریت پیشنهادها و ارتباط
با اعضا را ساده‌تر می‌کند. این ربات با پنل مدیریتی، سطح دسترسی ناظر،
گزارش‌های آماری، خروجی داده و پیام همگانی، ابزارهای اصلی مدیریت جامعه را
در اختیار تیم اجرایی قرار می‌دهد.

## فهرست مطالب

-   [قابلیت‌ها](#قابلیتهای-فارسی)
-   [پیش‌نیازها](#پیشنیازها)
-   [نصب و راه‌اندازی](#نصب-و-راهاندازی)
-   [پیکربندی](#پیکربندی)
-   [اجرا](#اجرا)
-   [دستورات و امکانات](#دستورات-و-امکانات)
-   [آزمون‌ها](#آزمونها)
-   [امنیت و ملاحظات انتشار](#امنیت-و-ملاحظات-انتشار)
-   [ساختار پروژه](#ساختار-پروژه)
-   [تغییرات اخیر](#تغییرات-اخیر)

## قابلیت‌ها `<a id="قابلیتهای-فارسی">`{=html}`</a>`{=html}

### ثبت‌نام و مدیریت اعضا

-   دریافت درخواست عضویت از طریق فرم مرحله‌ای.
-   ثبت اطلاعات دانشگاه، مقطع تحصیلی، سطح، مهارت‌ها، لینک‌ها، شماره تماس و
    وضعیت سکونت.
-   پشتیبانی از سه وضعیت سکونت: **ساکن همدان، خوابگاهی و شهر دیگر**.
-   ارسال خودکار نتیجه درخواست به متقاضی پس از تأیید یا رد درخواست.
-   ساخت لینک دعوت یک‌بارمصرف با محدودیت یک عضو (`member_limit=1`) و
    اعتبار هفت‌روزه.
-   امکان ویرایش یا حذف مهارت‌ها و لینک‌ها توسط اعضای تأییدشده از منوی
    اصلی.

### نقش‌ها و سطح دسترسی

  -----------------------------------------------------------------------
  نقش                     محل پیکربندی            سطح دسترسی
  ----------------------- ----------------------- -----------------------
  مدیر (Admin)            `ADMIN_IDS` در فایل     دسترسی کامل مدیریتی
                          `.env`                  

  ناظر (Viewer)           `VIEWER_IDS` در فایل    مشاهده پنل، پیشنهادها و
                          `.env`                  آمار؛ بدون امکان انجام
                                                  عملیات مدیریتی حساس
  -----------------------------------------------------------------------

**محدودیت‌های نقش ناظر:** ناظر امکان تأیید یا رد درخواست، پاسخ به متقاضی،
ارسال پیام همگانی و دریافت خروجی را ندارد و به شماره تماس اعضا نیز
دسترسی ندارد.

### پنل مدیریت

-   مشاهده و بررسی درخواست‌های عضویت.
-   فیلتر درخواست‌ها و اعضا بر اساس وضعیت سکونت.
-   پشتیبانی از گزینه‌های ساکن، خوابگاهی و شهر دیگر.
-   دریافت خروجی Excel یا CSV بر اساس فیلترهای فعال.

### آمار و گزارش‌گیری

دستور `/stats` گزارش‌هایی از اطلاعات ثبت‌شده ارائه می‌دهد:

-   توزیع اعضا بر اساس دانشگاه، مقطع تحصیلی، سطح و سکونت.
-   فیلتر بر اساس وضعیت درخواست یا عضویت.
-   نمایش روند هفتگی یا ماهانه.
-   دسترسی برای مدیران و ناظران.

### خروجی Excel و CSV

-   دریافت خروجی از منوی اصلی یا پنل مدیریت.
-   اعمال فیلترهای فعال هنگام تولید فایل.
-   شامل بودن ستون شماره تماس در خروجی مدیران.
-   خنثی‌سازی مقادیر متنی خطرناک که با `=` یا `+` شروع می‌شوند، برای کاهش
    خطر Formula Injection در نرم‌افزارهای صفحه‌گسترده.

> فایل خروجی شامل اطلاعات شخصی اعضاست؛ آن را فقط در اختیار افراد مجاز
> قرار دهید.

### پیام همگانی

با دستور `/broadcast` مدیر می‌تواند مخاطبان پیام را بر اساس دانشگاه،
مقطع، سطح و سکونت فیلتر کند.

-   نمایش تعداد گیرندگان پیش از ارسال.
-   دریافت تأیید مدیر قبل از شروع ارسال.
-   ارسال پیام فقط برای اعضای تأییدشده.
-   پشتیبانی از متن، عکس و فایل.
-   ارائه گزارش تعداد ارسال‌های موفق و ناموفق.

## پیش‌نیازها `<a id="پیشنیازها">`{=html}`</a>`{=html}

-   Python نسخه سازگار با وابستگی‌های تعریف‌شده در `requirements.txt`.
-   توکن ربات تلگرام از طریق BotFather.
-   شناسه عددی تلگرام مدیران و در صورت نیاز ناظران.
-   دسترسی شبکه برای ارتباط با Telegram Bot API.

## نصب و راه‌اندازی `<a id="نصب-و-راهاندازی">`{=html}`</a>`{=html}

۱. مخزن را دریافت کنید:

``` bash
git clone <REPOSITORY_URL>
cd <PROJECT_DIRECTORY>
```

۲. محیط مجازی پایتون بسازید و فعال کنید:

``` bash
python -m venv .venv

# Linux / macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

۳. وابستگی‌ها را نصب کنید:

``` bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

در صورت استفاده از قابلیت خروجی Excel، بسته `openpyxl` باید در
وابستگی‌های پروژه نصب باشد. بهتر است این وابستگی در `requirements.txt`
ثبت شود تا نصب پروژه برای همه محیط‌ها یکسان باشد.

## پیکربندی `<a id="پیکربندی">`{=html}`</a>`{=html}

فایل نمونه تنظیمات را کپی کنید و نام آن را به `.env` تغییر دهید. اگر
فایل `.env.example` در مخزن وجود دارد:

``` bash
cp .env.example .env
```

سپس مقادیر واقعی را در `.env` قرار دهید:

``` env
BOT_TOKEN=YOUR_TELEGRAM_BOT_TOKEN
ADMIN_IDS=111111111,222222222
VIEWER_IDS=333333333,444444444
```

  متغیر          ضروری   توضیح
  -------------- ------- -----------------------------------
  `BOT_TOKEN`    بله     توکن ربات تلگرام
  `ADMIN_IDS`    بله     شناسه عددی مدیران، جداشده با کاما
  `VIEWER_IDS`   خیر     شناسه عددی ناظران، جداشده با کاما

**نکات پیکربندی:**

-   مقادیر نمونه را با اطلاعات واقعی جایگزین کنید.
-   فایل `.env` را در Git ثبت نکنید.
-   فایل `.env.example` باید فقط نام متغیرها و مقادیر نمونه یا خالی
    داشته باشد؛ هرگز توکن یا شناسه خصوصی واقعی را در آن قرار ندهید.
-   اگر `VIEWER_IDS` استفاده نمی‌شود، می‌توان آن را خالی گذاشت یا مطابق
    پیاده‌سازی پروژه حذف کرد.

## اجرا `<a id="اجرا">`{=html}`</a>`{=html}

از مسیر اصلی پروژه اجرا کنید:

``` bash
python -m htn_bot
```

برای توقف ربات، در ترمینال از `Ctrl+C` استفاده کنید.

## دستورات و امکانات `<a id="دستورات-و-امکانات">`{=html}`</a>`{=html}

  دستور / امکان    کاربرد
  ---------------- ----------------------------------------------
  `/start`         شروع تعامل و نمایش منوی اصلی
  `/stats`         مشاهده آمار و گزارش‌ها برای نقش‌های مجاز
  `/broadcast`     آغاز فرایند پیام همگانی برای مدیران مجاز
  پنل مدیریت       بررسی درخواست‌ها، فیلتر و عملیات مدیریتی
  ویرایش پروفایل   ویرایش یا حذف مهارت‌ها و لینک‌های عضو تأییدشده

دسترسی هر دستور باید مطابق نقش کاربر کنترل شود؛ مخفی‌کردن دکمه به‌تنهایی
جایگزین بررسی مجوز در سمت منطق برنامه نیست.

## آزمون‌ها `<a id="آزمونها">`{=html}`</a>`{=html}

برای اجرای آزمون‌های خودکار:

``` bash
pytest
```

آزمون‌های فعلی از Telegram mock استفاده می‌کنند؛ بنابراین اجرای موفق آن‌ها
به‌تنهایی تضمین‌کننده عملکرد کامل ربات در محیط واقعی تلگرام نیست.

**پیش از انتشار، آزمون دستی روی یک ربات آزمایشی واقعی انجام دهید**؛ از
جمله ثبت‌نام، تأیید و رد درخواست، لینک دعوت، ویرایش پروفایل، سطح دسترسی
ناظر، خروجی فایل و پیام همگانی.

## امنیت و ملاحظات انتشار `<a id="امنیت-و-ملاحظات-انتشار">`{=html}`</a>`{=html}

-   توکن ربات و سایر اطلاعات محرمانه را در مخزن عمومی یا خصوصی Git ثبت
    نکنید.
-   دسترسی مدیر و ناظر را در تمام handlerها و عملیات حساس بررسی کنید.
-   خروجی Excel و CSV ممکن است حاوی اطلاعات شخصی باشد؛ دسترسی و نگهداری
    آن را محدود کنید.
-   خنثی‌سازی مقادیر آغازشونده با `=` و `+` برای کاهش خطر تزریق فرمول در
    خروجی در نظر گرفته شده است.
-   پیام همگانی را ابتدا در گروه یا حساب آزمایشی بررسی کنید و سپس برای
    اعضا ارسال کنید.
-   قبل از انتشار نسخه جدید، آزمون‌ها و یک بررسی دستی کامل انجام دهید.
-   دکمه‌های پنل قدیمی که پیش از به‌روزرسانی ارسال شده‌اند ممکن است دیگر
    معتبر نباشند. در این حالت مدیر باید پنل را دوباره باز کند.

## ساختار پروژه `<a id="ساختار-پروژه">`{=html}`</a>`{=html}

ساختار زیر نمایی کلی و پیشنهادی است؛ نام و محل فایل‌ها را با ساختار واقعی
مخزن هماهنگ کنید.

``` text
.
├── htn_bot/
│   ├── __main__.py
│   └── ...
├── tests/
│   └── ...
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## تغییرات اخیر `<a id="تغییرات-اخیر">`{=html}`</a>`{=html}

-   افزودن فیلتر سکونت با گزینه‌های ساکن، خوابگاهی و شهر دیگر.
-   افزودن نقش ناظر با استفاده از `VIEWER_IDS`.
-   افزودن دستور `/stats` همراه با فیلتر و روند هفتگی یا ماهانه.
-   افزودن خروجی Excel و CSV همراه با محافظت در برابر تزریق فرمول.
-   افزودن دستور `/broadcast` با امکان فیلتر مخاطبان و پیش‌نمایش تعداد
    گیرندگان.
-   افزودن امکان ویرایش پروفایل برای اعضای تأییدشده.
-   یکپارچه‌سازی عنوان فیلتر سکونت در پنل مدیریت.

------------------------------------------------------------------------

`<a id="english">`{=html}`</a>`{=html}

## English

**HTN Bot** is the Telegram membership management bot for **Hamadan Tech
Network**. It streamlines membership applications, application reviews,
member suggestions, reporting, data exports, and community
announcements. It provides an administration panel and a restricted
read-only viewer role.

## Table of Contents

-   [Features](#features)
-   [Prerequisites](#prerequisites)
-   [Installation](#installation)
-   [Configuration](#configuration)
-   [Run](#run)
-   [Commands and Workflows](#commands-and-workflows)
-   [Tests](#tests)
-   [Security and Release Notes](#security-and-release-notes)
-   [Project Structure](#project-structure)
-   [Recent Changes](#recent-changes)

## Features `<a id="features">`{=html}`</a>`{=html}

### Membership and Applicant Management

-   A guided membership application form.
-   Collects university, degree, level, skills, links, phone number, and
    residency information.
-   Supports three residency options: **Hamadan resident, dormitory
    resident, and another city**.
-   Automatically notifies applicants when their applications are
    approved or rejected.
-   Generates single-use invitation links with `member_limit=1` and a
    seven-day expiry.
-   Allows approved members to edit or remove their skills and links
    through the main menu.

### Roles and Permissions

  -----------------------------------------------------------------------
  Role                    Configuration           Access
  ----------------------- ----------------------- -----------------------
  Admin                   `ADMIN_IDS` in `.env`   Full administrative
                                                  access

  Viewer                  `VIEWER_IDS` in `.env`  Read-only access to the
                                                  panel, suggestions, and
                                                  statistics
  -----------------------------------------------------------------------

**Viewer restrictions:** Viewers cannot approve or reject applications,
reply to applicants, send broadcasts, or export data. They also cannot
view members' phone numbers.

### Admin Panel

-   Review membership applications.
-   Filter applications and members by residency.
-   Supports resident, dormitory, and other-city options.
-   Export data to Excel or CSV using the currently active filters.

### Statistics and Reports

The `/stats` command provides:

-   Distribution by university, degree, level, and residency.
-   Filtering by application or membership status.
-   Weekly or monthly trends.
-   Access for both admins and viewers.

### Excel and CSV Export

-   Export from the main menu or the admin panel.
-   Applies active filters to exported data.
-   Includes the phone-number column in admin exports.
-   Neutralizes text values beginning with `=` or `+` to mitigate
    spreadsheet formula injection.

> Exported files may contain personal information. Share them only with
> authorized people.

### Broadcast Messages

The `/broadcast` command allows admins to target approved members by
university, degree, level, and residency.

-   Displays the recipient count before sending.
-   Requires confirmation before the broadcast starts.
-   Sends messages only to approved members.
-   Supports text, photos, and files.
-   Reports successful and failed deliveries when finished.

## Prerequisites `<a id="prerequisites">`{=html}`</a>`{=html}

-   A Python version compatible with the dependencies in
    `requirements.txt`.
-   A Telegram bot token created through BotFather.
-   Telegram numeric user IDs for admins and, optionally, viewers.
-   Network access to the Telegram Bot API.

## Installation `<a id="installation">`{=html}`</a>`{=html}

1.  Clone the repository:

``` bash
git clone <REPOSITORY_URL>
cd <PROJECT_DIRECTORY>
```

2.  Create and activate a virtual environment:

``` bash
python -m venv .venv

# Linux / macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

3.  Install dependencies:

``` bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

The `openpyxl` package must be installed for Excel export. Keep it
listed in `requirements.txt` so that all environments install the same
dependencies.

## Configuration `<a id="configuration">`{=html}`</a>`{=html}

Copy `.env.example` to `.env` if the example file is available:

``` bash
cp .env.example .env
```

Set the required values in `.env`:

``` env
BOT_TOKEN=YOUR_TELEGRAM_BOT_TOKEN
ADMIN_IDS=111111111,222222222
VIEWER_IDS=333333333,444444444
```

  Variable       Required   Description
  -------------- ---------- -------------------------------------------------
  `BOT_TOKEN`    Yes        Telegram bot token
  `ADMIN_IDS`    Yes        Comma-separated numeric Telegram IDs of admins
  `VIEWER_IDS`   No         Comma-separated numeric Telegram IDs of viewers

**Configuration notes:**

-   Replace all example values with your own values.
-   Never commit `.env` to Git.
-   `.env.example` should contain placeholders only. Do not put real
    tokens or private IDs in it.
-   If viewer access is not needed, leave `VIEWER_IDS` empty or omit it
    if supported by the implementation.

## Run `<a id="run">`{=html}`</a>`{=html}

From the project root, run:

``` bash
python -m htn_bot
```

Press `Ctrl+C` in the terminal to stop the bot.

## Commands and Workflows `<a id="commands-and-workflows">`{=html}`</a>`{=html}

  -----------------------------------------------------------------------
  Command / Feature                   Description
  ----------------------------------- -----------------------------------
  `/start`                            Starts the bot and displays the
                                      main menu

  `/stats`                            Displays statistics and reports for
                                      authorized roles

  `/broadcast`                        Starts the broadcast workflow for
                                      authorized admins

  Admin panel                         Application review, filtering, and
                                      administrative actions

  Profile editing                     Lets approved members edit or
                                      remove their skills and links
  -----------------------------------------------------------------------

Permissions should be enforced in the application handlers and business
logic. Hiding a button in the Telegram interface is not, by itself, an
authorization check.

## Tests `<a id="tests">`{=html}`</a>`{=html}

Run the automated test suite with:

``` bash
pytest
```

The current automated tests use a mocked Telegram interface. Passing
these tests does not, by itself, guarantee that every workflow works
correctly against the live Telegram API.

**Before release, perform a manual smoke test using a real test bot**,
covering application submission, approval and rejection, invitation
links, profile editing, viewer permissions, file exports, and
broadcasts.

## Security and Release Notes `<a id="security-and-release-notes">`{=html}`</a>`{=html}

-   Never commit the bot token or other secrets to Git repositories.
-   Enforce admin and viewer permissions in every sensitive handler and
    operation.
-   Exported Excel and CSV files may contain personal data; restrict
    their access and retention.
-   Spreadsheet values beginning with `=` or `+` are neutralized to
    mitigate formula injection.
-   Test broadcasts with a test account or controlled audience before
    messaging members.
-   Run automated tests and complete a manual review before each
    release.
-   Previously sent admin-panel buttons may become invalid after an
    update. If that happens, admins should reopen the panel to get fresh
    buttons.

## Project Structure `<a id="project-structure">`{=html}`</a>`{=html}

The following is an illustrative structure. Adjust file names and paths
to match the actual repository.

``` text
.
├── htn_bot/
│   ├── __main__.py
│   └── ...
├── tests/
│   └── ...
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Recent Changes `<a id="recent-changes">`{=html}`</a>`{=html}

-   Added residency filters for residents, dormitory residents, and
    applicants from other cities.
-   Added the viewer role through `VIEWER_IDS`.
-   Added `/stats` with filters and weekly or monthly trends.
-   Added Excel and CSV exports with formula-injection mitigation.
-   Added `/broadcast` with audience filtering and recipient-count
    preview.
-   Added profile editing for approved members.
-   Updated the residency label in the admin panel for consistency.

------------------------------------------------------------------------

## License

No license has been specified yet. Unless a license is added to this
repository, all rights remain with the copyright holder and reuse or
redistribution is not automatically granted.

## Support and Contributions

For bug reports, feature requests, or contributions, open an issue or
submit a pull request in this repository.
