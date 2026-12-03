"""لایه‌ی دسترسی به SQLite.

sqlite3 همزمان (blocking) است؛ برای اینکه event loop ربات قفل نشود، هر عملیات
در یک thread جدا اجرا می‌شود و هر بار اتصال کوتاه‌مدت و امن باز و بسته می‌شود.
"""
from __future__ import annotations

import asyncio
import dataclasses
import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from .models import AppFilter, Application, Feedback, FeedbackKind, FeedbackStatus, Status

_SCHEMA = """
CREATE TABLE IF NOT EXISTS applications(
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    username   TEXT,
    full_name  TEXT,
    answers    TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pending',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_applications_user_status
    ON applications(user_id, status);

CREATE TABLE IF NOT EXISTS feedback(
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    username   TEXT,
    full_name  TEXT,
    kind       TEXT NOT NULL,
    body       TEXT NOT NULL,
    anonymous  INTEGER NOT NULL DEFAULT 0,
    status     TEXT NOT NULL DEFAULT 'new',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_user_created
    ON feedback(user_id, created_at);

CREATE TABLE IF NOT EXISTS member_contacts(
    user_id    INTEGER PRIMARY KEY,
    phone      TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
"""


class Database:
    def __init__(self, path: str) -> None:
        self._path = path

    # ---------- زیرساخت ----------
    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _execute_sync(self, sql: str, params: tuple[Any, ...]) -> tuple[int, int | None]:
        with self._connect() as conn:
            cursor = conn.execute(sql, params)
            return cursor.rowcount, cursor.lastrowid

    def _fetch_one_sync(self, sql: str, params: tuple[Any, ...]) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute(sql, params).fetchone()

    def _fetch_all_sync(self, sql: str, params: tuple[Any, ...]) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(sql, params).fetchall()

    def _search_sync(self, table: str, where: str, params: list[Any], limit: int,
                     offset: int) -> tuple[list[sqlite3.Row], int]:
        # `table` و `where` فقط از رشته‌های ثابتِ همین فایل ساخته می‌شوند؛ مقدارها همیشه با ? پارامتری‌اند.
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM {table}{where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return rows, total

    async def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> tuple[int, int | None]:
        return await asyncio.to_thread(self._execute_sync, sql, params)

    async def _fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        return await asyncio.to_thread(self._fetch_one_sync, sql, params)

    async def init(self) -> None:
        def _init() -> None:
            with self._connect() as conn:
                conn.executescript(_SCHEMA)

        await asyncio.to_thread(_init)

    # ---------- درخواست‌ها ----------
    async def create_application(
        self, user_id: int, username: str | None, full_name: str, answers: dict[str, str]
    ) -> Application:
        now = int(time.time())
        _, app_id = await self._execute(
            "INSERT INTO applications(user_id, username, full_name, answers, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, username, full_name, json.dumps(answers, ensure_ascii=False), now),
        )
        assert app_id is not None
        return Application(app_id, user_id, username, full_name, answers, Status.PENDING, now)

    async def get_application(self, app_id: int) -> Application | None:
        row = await self._fetch_one("SELECT * FROM applications WHERE id = ?", (app_id,))
        return _to_application(row) if row else None

    async def search_applications(
        self, flt: AppFilter, *, limit: int, offset: int = 0,
    ) -> tuple[list[Application], int]:
        """جدیدترین‌ها اول. خروجی: (درخواست‌های این صفحه، تعداد کل نتایج فیلتر)."""
        where, params = _filter_sql(flt)
        rows, total = await asyncio.to_thread(self._search_sync, "applications", where, params, limit, offset)
        return [_to_application(row) for row in rows], total

    async def list_applications(self, flt: AppFilter = AppFilter()) -> list[Application]:
        """همه‌ی نتایج فیلتر (بدون صفحه‌بندی)؛ برای خروجی و آمار. جدیدترین‌ها اول."""
        where, params = _filter_sql(flt)
        rows = await asyncio.to_thread(
            self._fetch_all_sync,
            f"SELECT * FROM applications{where} ORDER BY created_at DESC, id DESC",
            tuple(params),
        )
        return [_to_application(row) for row in rows]

    async def member_user_ids(self, flt: AppFilter = AppFilter()) -> list[int]:
        """آیدی اعضای تأییدشده‌ی منطبق با فیلتر (بدون تکرار)؛ مخاطبان پیام همگانی."""
        where, params = _filter_sql(dataclasses.replace(flt, status=Status.APPROVED))
        rows = await asyncio.to_thread(
            self._fetch_all_sync,
            f"SELECT DISTINCT user_id FROM applications{where} ORDER BY user_id",
            tuple(params),
        )
        return [row["user_id"] for row in rows]

    async def latest_approved(self, user_id: int) -> Application | None:
        row = await self._fetch_one(
            "SELECT * FROM applications WHERE user_id = ? AND status = ? ORDER BY id DESC LIMIT 1",
            (user_id, Status.APPROVED.value),
        )
        return _to_application(row) if row else None

    async def update_answer(self, app_id: int, key: str, value: str) -> bool:
        """یک پاسخ پرسش‌نامه را به‌روز می‌کند (ویرایش پروفایل توسط عضو)."""
        rowcount, _ = await self._execute(
            "UPDATE applications SET answers = json_set(answers, ?, ?) WHERE id = ?",
            (f"$.{key}", value, app_id),
        )
        return rowcount == 1

    async def count_by_status(self) -> dict[Status, int]:
        rows = await asyncio.to_thread(
            self._fetch_all_sync, "SELECT status, COUNT(*) AS n FROM applications GROUP BY status", ()
        )
        return {Status(row["status"]): row["n"] for row in rows}

    async def latest_application(self, user_id: int) -> Application | None:
        row = await self._fetch_one(
            "SELECT * FROM applications WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)
        )
        return _to_application(row) if row else None

    async def has_active_application(self, user_id: int) -> bool:
        row = await self._fetch_one(
            "SELECT 1 FROM applications WHERE user_id = ? AND status IN (?, ?) LIMIT 1",
            (user_id, Status.PENDING.value, Status.APPROVED.value),
        )
        return row is not None

    async def is_approved(self, user_id: int) -> bool:
        row = await self._fetch_one(
            "SELECT 1 FROM applications WHERE user_id = ? AND status = ? LIMIT 1",
            (user_id, Status.APPROVED.value),
        )
        return row is not None

    async def transition(self, app_id: int, expected: Status, new: Status) -> bool:
        """تغییر وضعیت به‌صورت اتمیک؛ فقط اگر وضعیت فعلی همان `expected` باشد موفق می‌شود.

        این کار از تأیید/رد دوباره‌ی یک درخواست (کلیک همزمان دو ادمین) جلوگیری می‌کند.
        """
        rowcount, _ = await self._execute(
            "UPDATE applications SET status = ? WHERE id = ? AND status = ?",
            (new.value, app_id, expected.value),
        )
        return rowcount == 1

    # ---------- پیشنهاد و انتقاد ----------
    async def create_feedback(
        self, user_id: int, username: str | None, full_name: str,
        kind: FeedbackKind, body: str, anonymous: bool = False,
    ) -> Feedback:
        now = int(time.time())
        _, feedback_id = await self._execute(
            "INSERT INTO feedback(user_id, username, full_name, kind, body, anonymous, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, username, full_name, kind.value, body, int(anonymous), now),
        )
        assert feedback_id is not None
        return Feedback(feedback_id, user_id, username, full_name, kind, body, anonymous,
                        FeedbackStatus.NEW, now)

    async def get_feedback(self, feedback_id: int) -> Feedback | None:
        row = await self._fetch_one("SELECT * FROM feedback WHERE id = ?", (feedback_id,))
        return _to_feedback(row) if row else None

    async def count_recent_feedback(self, user_id: int, since: int) -> int:
        row = await self._fetch_one(
            "SELECT COUNT(*) AS n FROM feedback WHERE user_id = ? AND created_at >= ?",
            (user_id, since),
        )
        return row["n"] if row else 0

    async def search_feedback(
        self, *, kind: FeedbackKind | None = None, status: FeedbackStatus | None = None,
        limit: int, offset: int = 0,
    ) -> tuple[list[Feedback], int]:
        clauses: list[str] = []
        params: list[Any] = []
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind.value)
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows, total = await asyncio.to_thread(self._search_sync, "feedback", where, params, limit, offset)
        return [_to_feedback(row) for row in rows], total

    async def count_feedback_by_status(self) -> dict[FeedbackStatus, int]:
        rows = await asyncio.to_thread(
            self._fetch_all_sync, "SELECT status, COUNT(*) AS n FROM feedback GROUP BY status", ()
        )
        return {FeedbackStatus(row["status"]): row["n"] for row in rows}

    async def transition_feedback(self, feedback_id: int, expected: FeedbackStatus,
                                  new: FeedbackStatus) -> bool:
        rowcount, _ = await self._execute(
            "UPDATE feedback SET status = ? WHERE id = ? AND status = ?",
            (new.value, feedback_id, expected.value),
        )
        return rowcount == 1

    # ---------- شماره تماس ----------
    async def save_contact(self, user_id: int, phone: str) -> None:
        await self._execute(
            "INSERT OR REPLACE INTO member_contacts(user_id, phone, created_at) VALUES (?, ?, ?)",
            (user_id, phone, int(time.time())),
        )

    async def all_contacts(self) -> dict[int, str]:
        rows = await asyncio.to_thread(self._fetch_all_sync, "SELECT user_id, phone FROM member_contacts", ())
        return {row["user_id"]: row["phone"] for row in rows}

    async def get_contact(self, user_id: int) -> str | None:
        row = await self._fetch_one("SELECT phone FROM member_contacts WHERE user_id = ?", (user_id,))
        return row["phone"] if row else None


def _filter_sql(flt: AppFilter) -> tuple[str, list[Any]]:
    """WHERE بر اساس فیلتر؛ فقط رشته‌های ثابت در SQL می‌آیند و مقدارها همیشه با ? پارامتری‌اند."""
    clauses: list[str] = []
    params: list[Any] = []
    if flt.status is not None:
        clauses.append("status = ?")
        params.append(flt.status.value)
    if flt.place is not None:
        clauses.append("json_extract(answers, '$.place') = ?")
        params.append(flt.place)
    if flt.place_not_in:
        marks = ", ".join("?" * len(flt.place_not_in))
        clauses.append(f"COALESCE(json_extract(answers, '$.place'), '') NOT IN ({marks})")
        params.extend(flt.place_not_in)
    if flt.degree is not None:
        clauses.append("json_extract(answers, '$.degree') = ?")
        params.append(flt.degree)
    if flt.experience is not None:
        clauses.append("json_extract(answers, '$.experience') = ?")
        params.append(flt.experience)
    if flt.resident is not None:
        clauses.append("json_extract(answers, '$.resident') = ?")
        params.append(flt.resident)
    return (f" WHERE {' AND '.join(clauses)}" if clauses else ""), params


def _to_feedback(row: sqlite3.Row) -> Feedback:
    return Feedback(
        id=row["id"],
        user_id=row["user_id"],
        username=row["username"],
        full_name=row["full_name"] or "",
        kind=FeedbackKind(row["kind"]),
        body=row["body"],
        anonymous=bool(row["anonymous"]),
        status=FeedbackStatus(row["status"]),
        created_at=row["created_at"],
    )


def _to_application(row: sqlite3.Row) -> Application:
    return Application(
        id=row["id"],
        user_id=row["user_id"],
        username=row["username"],
        full_name=row["full_name"] or "",
        answers=json.loads(row["answers"]),
        status=Status(row["status"]),
        created_at=row["created_at"],
    )
