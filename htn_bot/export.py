"""ساخت فایل خروجی (CSV و Excel) از درخواست‌ها؛ بدون وابستگی به تلگرام."""
from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping, Sequence

from .dates import format_datetime
from .models import Application, Field, Status

STATUS_TITLES = {Status.PENDING: "در انتظار", Status.APPROVED: "تأییدشده", Status.REJECTED: "ردشده"}

HEADERS = (
    "شماره", "تاریخ ثبت", "وضعیت", "نام", "یوزرنیم", "آیدی عددی", "مقطع", "رشته",
    "محل", "سکونت", "سطح", "مهارت‌ها", "لینک‌ها", "زمینه‌ی همکاری", "شماره‌ی تماس",
)
_PHONE_COLUMN = HEADERS.index("شماره‌ی تماس")
_LONG_COLUMNS = {HEADERS.index(name) for name in ("مهارت‌ها", "لینک‌ها", "زمینه‌ی همکاری")}
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
_PHONE_RE = re.compile(r"^\+?\d{5,16}$")


def safe_cell(value: str) -> str:
    """متنِ آزادِ کاربران نباید در Excel به‌صورت فرمول اجرا شود (CSV/Formula Injection)."""
    return f"'{value}" if value.startswith(_FORMULA_STARTS) else value


def _safe_row(row: Sequence[str]) -> list[str]:
    """همه‌ی سلول‌ها ضدفرمول می‌شوند، جز شماره‌ی تماسِ معتبر (که فقط رقم است و با + شروع می‌شود)."""
    cells = [safe_cell(cell) for cell in row]
    if _PHONE_RE.match(row[_PHONE_COLUMN]):
        cells[_PHONE_COLUMN] = row[_PHONE_COLUMN]
    return cells


def build_rows(applications: Sequence[Application], phones: Mapping[int, str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for app in applications:
        answers = app.answers
        rows.append([
            str(app.id),
            format_datetime(app.created_at) if app.created_at else "",
            STATUS_TITLES[app.status],
            answers.get(Field.NAME) or app.full_name,
            f"@{app.username}" if app.username else "",
            str(app.user_id),
            answers.get(Field.DEGREE, ""),
            answers.get(Field.FIELD, ""),
            answers.get(Field.PLACE, ""),
            answers.get(Field.RESIDENT, ""),
            answers.get(Field.EXPERIENCE, ""),
            answers.get(Field.SKILLS, ""),
            answers.get(Field.LINKS, ""),
            answers.get(Field.BENEFIT, ""),
            phones.get(app.user_id, ""),
        ])
    return rows


def to_csv(rows: Sequence[Sequence[str]]) -> bytes:
    """UTF-8 همراه BOM تا Excel فارسی را درست باز کند."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(HEADERS)
    for row in rows:
        cells = _safe_row(row)
        phone = cells[_PHONE_COLUMN]
        if _PHONE_RE.match(phone):  # با این قالب Excel شماره را عدد علمی نمی‌کند
            cells[_PHONE_COLUMN] = f'="{phone}"'
        writer.writerow(cells)
    return buffer.getvalue().encode("utf-8-sig")


def to_xlsx(rows: Sequence[Sequence[str]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "HTN"
    sheet.sheet_view.rightToLeft = True
    sheet.append(list(HEADERS))
    for row in rows:
        sheet.append(_safe_row(row))

    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for index, header in enumerate(HEADERS):
        longest = max([len(header), *(len(row[index]) for row in rows)], default=len(header))
        sheet.column_dimensions[get_column_letter(index + 1)].width = min(max(longest + 2, 10), 45)
    wrap = Alignment(wrap_text=True, vertical="top")
    for row_cells in sheet.iter_rows(min_row=2):
        for index in _LONG_COLUMNS:
            row_cells[index].alignment = wrap
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
