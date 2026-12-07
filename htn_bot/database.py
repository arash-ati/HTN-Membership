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
import unicodedata
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from .models import (
    AdminNote, AppFilter, Application, AuditAction, AuditEntry, BotUser, BroadcastStatus, Feedback,
    FeedbackKind, FeedbackStatus, NoteTarget, ScheduledBroadcast, Status,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS applications(
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    username   TEXT,
    full_name  TEXT,
    answers    TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pending',
    created_at INTEGER NOT NULL,
    rejection_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_applications_user_status
    ON applications(user_id, status);
CREATE INDEX IF NOT EXISTS idx_applications_user_latest
    ON applications(user_id, id DESC);

CREATE TABLE IF NOT EXISTS bot_users(
    user_id    INTEGER PRIMARY KEY,
    username   TEXT,
    full_name  TEXT NOT NULL
);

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

CREATE TABLE IF NOT EXISTS application_reminders(
    app_id       INTEGER PRIMARY KEY,
    last_sent_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS scheduled_broadcasts(
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    created_by        INTEGER NOT NULL,
    source_chat_id    INTEGER NOT NULL,
    source_message_id INTEGER NOT NULL,
    filters           TEXT NOT NULL,
    send_at           INTEGER NOT NULL,
    status            TEXT NOT NULL DEFAULT 'pending',
    sent_count        INTEGER NOT NULL DEFAULT 0,
    failed_count      INTEGER NOT NULL DEFAULT 0,
    created_at        INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_broadcasts_status_time
    ON scheduled_broadcasts(status, send_at);

CREATE TABLE IF NOT EXISTS member_contacts(
    user_id    INTEGER PRIMARY KEY,
    phone      TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_notes(
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    target     TEXT NOT NULL CHECK (target IN ('application', 'user')),
    target_id  INTEGER NOT NULL,
    author_id  INTEGER NOT NULL,
    body       TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_admin_notes_target
    ON admin_notes(target, target_id, id DESC);

CREATE TABLE IF NOT EXISTS admin_audit(
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id   INTEGER NOT NULL,
    action     TEXT NOT NULL,
    target_id  INTEGER,
    created_at INTEGER NOT NULL
);
"""

# برای کاربران قدیمی که هنوز برنگشته‌اند، مشخصات آخرین درخواست نمایش داده می‌شود.
_USER_DIRECTORY = """(
    SELECT tracked.user_id, tracked.username, tracked.full_name, app.status, app.answers
      FROM bot_users AS tracked
      LEFT JOIN applications AS app ON app.id = (
          SELECT MAX(id) FROM applications WHERE user_id = tracked.user_id
      )
    UNION ALL
    SELECT app.user_id, app.username, app.full_name, app.status, app.answers FROM applications AS app
    WHERE NOT EXISTS (SELECT 1 FROM bot_users WHERE user_id = app.user_id)
      AND app.id = (SELECT MAX(id) FROM applications WHERE user_id = app.user_id)
)"""

_SEARCH_TRANSLATION = str.maketrans("كي۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "کی01234567890123456789")
_AUDIT_INSERT = "INSERT INTO admin_audit(actor_id, action, target_id, created_at) VALUES (?, ?, ?, ?)"
_AuditWrite = tuple[int, AuditAction, int | None]

_REVIEW_ACTIONS = {
    Status.APPROVED: AuditAction.APPLICATION_APPROVED,
    Status.REJECTED: AuditAction.APPLICATION_REJECTED,
    Status.PENDING: AuditAction.APPROVAL_REVERTED,
}
_BROADCAST_OUTCOMES = {
    BroadcastStatus.SENT: AuditAction.BROADCAST_SENT,
    BroadcastStatus.MISSED: AuditAction.BROADCAST_MISSED,
    BroadcastStatus.FAILED: AuditAction.BROADCAST_INTERRUPTED,
}


def _search_key(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKC", str(value) if value is not None else "")
    return " ".join(normalized.casefold().translate(_SEARCH_TRANSLATION).split())


class Database:
    def __init__(self, path: str) -> None:
        self._path = path

    # ---------- زیرساخت ----------
    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        conn.create_function("search_key", 1, _search_key, deterministic=True)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _execute_sync(self, sql: str, params: tuple[Any, ...],
                      audit: _AuditWrite | None = None) -> tuple[int, int | None]:
        with self._connect() as conn:
            cursor = conn.execute(sql, params)
            if audit is not None and cursor.rowcount == 1:
                actor, action, target_id = audit
                # ساخت یک پیام زمان‌بندی‌شده هنوز شناسه ندارد؛ آن را از INSERT می‌گیریم.
                target = cursor.lastrowid if target_id is None else target_id
                conn.execute(_AUDIT_INSERT, (actor, action.value, target, int(time.time())))
            return cursor.rowcount, cursor.lastrowid

    def _fetch_one_sync(self, sql: str, params: tuple[Any, ...]) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute(sql, params).fetchone()

    def _fetch_all_sync(self, sql: str, params: tuple[Any, ...]) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(sql, params).fetchall()

    def _search_sync(
        self, table: str, where: str, params: list[Any], limit: int, offset: int,
        *, order_by: str = "created_at DESC, id DESC",
    ) -> tuple[list[sqlite3.Row], int]:
        # اجزای SQL از رشته‌های ثابت این فایل می‌آیند؛ مقدارها با ? پارامتری‌اند.
        with self._connect() as conn:
            conn.execute("BEGIN")  # شمارش و صفحه از یک وضعیت دیتابیس خوانده می‌شوند.
            total = conn.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM {table}{where} ORDER BY {order_by} LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return rows, total

    async def _execute(self, sql: str, params: tuple[Any, ...] = (), *,
                       audit: _AuditWrite | None = None) -> tuple[int, int | None]:
        return await asyncio.to_thread(self._execute_sync, sql, params, audit)

    async def _fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        return await asyncio.to_thread(self._fetch_one_sync, sql, params)

    async def init(self) -> None:
        def _init() -> None:
            with self._connect() as conn:
                conn.executescript(_SCHEMA)
                conn.execute("BEGIN IMMEDIATE")
                columns = {row["name"] for row in conn.execute("PRAGMA table_info(applications)")}
                if "rejection_reason" not in columns:
                    conn.execute("ALTER TABLE applications ADD COLUMN rejection_reason TEXT")

        await asyncio.to_thread(_init)

    # ---------- کاربران ربات ----------
    async def save_bot_user(self, user_id: int, username: str | None, full_name: str) -> None:
        await self._execute(
            "INSERT INTO bot_users(user_id, username, full_name) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET username = excluded.username, full_name = excluded.full_name "
            "WHERE bot_users.username IS NOT excluded.username OR bot_users.full_name IS NOT excluded.full_name",
            (user_id, username, full_name),
        )

    async def search_bot_users(
        self, *, limit: int, offset: int = 0, status: Status | None = None,
        without_application: bool = False, query: str = "",
    ) -> tuple[list[BotUser], int]:
        clauses: list[str] = []
        params: list[Any] = []
        if without_application:
            clauses.append("status IS NULL")
        elif status is not None:
            clauses.append("status = ?")
            params.append(status.value)

        if key := _search_key(query):
            if key.isdecimal():
                clauses.append("user_id = ?")
                number = key.lstrip("0") or "0"
                params.append(int(number) if len(number) <= 16 else None)  # آیدی تلگرام حداکثر ۵۲ بیت
            elif key.startswith("@"):
                clauses.append("instr(search_key(username), ?) > 0 AND ? <> ''")
                handle = key[1:].strip()
                params.extend((handle, handle))
            else:
                clauses.append(
                    "(instr(search_key(full_name), ?) > 0 OR instr(search_key(username), ?) > 0 "
                    "OR instr(search_key(json_extract(answers, '$.name')), ?) > 0)"
                )
                params.extend((key, key, key))

        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows, total = await asyncio.to_thread(
            self._search_sync, _USER_DIRECTORY, where, params, limit, offset,
            order_by="full_name COLLATE NOCASE, user_id",
        )
        return [_to_bot_user(row) for row in rows], total

    async def get_bot_user(self, user_id: int) -> BotUser | None:
        row = await self._fetch_one(f"SELECT * FROM {_USER_DIRECTORY} WHERE user_id = ?", (user_id,))
        return _to_bot_user(row) if row else None

    # ---------- یادداشت داخلی و رویدادهای مدیریت ----------
    async def add_admin_note(self, target: NoteTarget, target_id: int, author_id: int, body: str) -> None:
        action = AuditAction.APPLICATION_NOTE_ADDED if target is NoteTarget.APPLICATION else AuditAction.USER_NOTE_ADDED
        await self._execute(
            "INSERT INTO admin_notes(target, target_id, author_id, body, created_at) VALUES (?, ?, ?, ?, ?)",
            (target.value, target_id, author_id, body, int(time.time())),
            audit=(author_id, action, target_id),
        )

    async def search_admin_notes(
        self, target: NoteTarget, target_id: int, *, limit: int, offset: int = 0,
    ) -> tuple[list[AdminNote], int]:
        rows, total = await asyncio.to_thread(
            self._search_sync, "admin_notes", " WHERE target = ? AND target_id = ?",
            [target.value, target_id], limit, offset, order_by="id DESC",
        )
        return [AdminNote(row["author_id"], row["body"], row["created_at"]) for row in rows], total

    async def record_admin_action(self, actor_id: int, action: AuditAction, target_id: int | None = None) -> None:
        await self._execute(_AUDIT_INSERT, (actor_id, action.value, target_id, int(time.time())))

    async def search_admin_audit(self, *, limit: int, offset: int = 0) -> tuple[list[AuditEntry], int]:
        rows, total = await asyncio.to_thread(
            self._search_sync, "admin_audit", "", [], limit, offset, order_by="id DESC",
        )
        entries = [
            AuditEntry(row["actor_id"], AuditAction(row["action"]), row["target_id"], row["created_at"])
            for row in rows
        ]
        return entries, total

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
        self, flt: AppFilter | None = None, *, limit: int, offset: int = 0, **filters: Any,
    ) -> tuple[list[Application], int]:
        """جدیدترین‌ها اول. خروجی: (درخواست‌های این صفحه، تعداد کل نتایج فیلتر).

        فیلتر را می‌شود به‌صورت AppFilter داد یا مستقیم با نام فیلدها (status=، place=، ...).
        """
        where, params = _filter_sql(flt if flt is not None else AppFilter(**filters))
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

    async def transition(self, app_id: int, expected: Status, new: Status, *,
                         actor_id: int | None = None, rejection_reason: str | None = None) -> bool:
        """تغییر وضعیت به‌صورت اتمیک؛ فقط اگر وضعیت فعلی همان `expected` باشد موفق می‌شود.

        این کار از تأیید/رد دوباره‌ی یک درخواست (کلیک همزمان دو ادمین) جلوگیری می‌کند.
        """
        rowcount, _ = await self._execute(
            "UPDATE applications SET status = ?, rejection_reason = ? WHERE id = ? AND status = ?",
            (new.value, rejection_reason if new is Status.REJECTED else None, app_id, expected.value),
            audit=None if actor_id is None else (actor_id, _REVIEW_ACTIONS[new], app_id),
        )
        return rowcount == 1

    # ---------- یادآوری درخواست‌های معطل ----------
    async def due_for_reminder(self, *, created_before: int, repeat_before: int | None) -> list[Application]:
        """درخواست‌های در انتظارِ قدیمی‌تر از created_before که نوبت یادآوری‌شان رسیده است.

        repeat_before=None: هر درخواست فقط یک بار یادآوری می‌شود؛
        در غیر این صورت درخواستی که آخرین یادآوری‌اش قدیمی‌تر از این زمان است دوباره می‌آید.
        """
        rows = await asyncio.to_thread(
            self._fetch_all_sync,
            "SELECT a.* FROM applications a "
            "LEFT JOIN application_reminders r ON r.app_id = a.id "
            "WHERE a.status = ? AND a.created_at <= ? "
            "AND (r.app_id IS NULL OR (? IS NOT NULL AND r.last_sent_at <= ?)) "
            "ORDER BY a.created_at ASC, a.id ASC",
            (Status.PENDING.value, created_before, repeat_before, repeat_before),
        )
        return [_to_application(row) for row in rows]

    async def mark_reminded(self, app_ids: Sequence[int], when: int) -> None:
        def _mark() -> None:
            with self._connect() as conn:
                conn.executemany(
                    "INSERT OR REPLACE INTO application_reminders(app_id, last_sent_at) VALUES (?, ?)",
                    [(app_id, when) for app_id in app_ids],
                )

        await asyncio.to_thread(_mark)

    # ---------- پیام همگانی زمان‌بندی‌شده ----------
    async def create_scheduled_broadcast(
        self, created_by: int, source_chat_id: int, source_message_id: int,
        filters: dict[str, int], send_at: int,
    ) -> int:
        _, broadcast_id = await self._execute(
            "INSERT INTO scheduled_broadcasts"
            "(created_by, source_chat_id, source_message_id, filters, send_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (created_by, source_chat_id, source_message_id, json.dumps(filters), send_at, int(time.time())),
            audit=(created_by, AuditAction.BROADCAST_SCHEDULED, None),
        )
        assert broadcast_id is not None
        return broadcast_id

    async def get_scheduled_broadcast(self, broadcast_id: int) -> ScheduledBroadcast | None:
        row = await self._fetch_one("SELECT * FROM scheduled_broadcasts WHERE id = ?", (broadcast_id,))
        return _to_broadcast(row) if row else None

    async def list_scheduled_broadcasts(
        self, status: BroadcastStatus = BroadcastStatus.PENDING
    ) -> list[ScheduledBroadcast]:
        rows = await asyncio.to_thread(
            self._fetch_all_sync,
            "SELECT * FROM scheduled_broadcasts WHERE status = ? ORDER BY send_at ASC, id ASC",
            (status.value,),
        )
        return [_to_broadcast(row) for row in rows]

    async def transition_broadcast(self, broadcast_id: int, expected: BroadcastStatus,
                                    new: BroadcastStatus, *, actor_id: int | None = None) -> bool:
        """تغییر اتمیک وضعیت؛ از ارسال دوباره یا لغوِ همزمان با ارسال جلوگیری می‌کند."""
        audit = (actor_id, AuditAction.BROADCAST_CANCELLED, broadcast_id) if (
            actor_id is not None and new is BroadcastStatus.CANCELLED
        ) else None
        rowcount, _ = await self._execute(
            "UPDATE scheduled_broadcasts SET status = ? WHERE id = ? AND status = ?",
            (new.value, broadcast_id, expected.value),
            audit=audit,
        )
        return rowcount == 1

    async def due_broadcasts(self, now: int) -> list[ScheduledBroadcast]:
        rows = await asyncio.to_thread(
            self._fetch_all_sync,
            "SELECT * FROM scheduled_broadcasts WHERE status = ? AND send_at <= ? ORDER BY send_at ASC, id ASC",
            (BroadcastStatus.PENDING.value, now),
        )
        return [_to_broadcast(row) for row in rows]

    async def finish_broadcast(self, broadcast_id: int, status: BroadcastStatus,
                                sent: int = 0, failed: int = 0, *, actor_id: int | None = None) -> bool:
        rowcount, _ = await self._execute(
            "UPDATE scheduled_broadcasts SET status = ?, sent_count = ?, failed_count = ? "
            "WHERE id = ? AND status = ?",
            (status.value, sent, failed, broadcast_id, BroadcastStatus.SENDING.value),
            audit=None if actor_id is None else (actor_id, _BROADCAST_OUTCOMES[status], broadcast_id),
        )
        return rowcount == 1

    async def fail_interrupted_broadcasts(self) -> list[ScheduledBroadcast]:
        """ارسال‌هایی که با خاموش‌شدن ربات نیمه‌کاره ماندند؛ برای جلوگیری از ارسال تکراری «ناموفق» می‌شوند."""
        rows = await asyncio.to_thread(
            self._fetch_all_sync,
            "SELECT * FROM scheduled_broadcasts WHERE status = ?", (BroadcastStatus.SENDING.value,),
        )
        interrupted = []
        for row in rows:
            item = _to_broadcast(row)
            if await self.finish_broadcast(item.id, BroadcastStatus.FAILED, actor_id=item.created_by):
                interrupted.append(item)
        return interrupted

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
                                   new: FeedbackStatus, *, actor_id: int | None = None) -> bool:
        rowcount, _ = await self._execute(
            "UPDATE feedback SET status = ? WHERE id = ? AND status = ?",
            (new.value, feedback_id, expected.value),
            audit=None if actor_id is None else (actor_id, AuditAction.FEEDBACK_REVIEWED, feedback_id),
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


def _to_broadcast(row: sqlite3.Row) -> ScheduledBroadcast:
    return ScheduledBroadcast(
        id=row["id"],
        created_by=row["created_by"],
        source_chat_id=row["source_chat_id"],
        source_message_id=row["source_message_id"],
        filters=json.loads(row["filters"]),
        send_at=row["send_at"],
        status=BroadcastStatus(row["status"]),
        sent_count=row["sent_count"],
        failed_count=row["failed_count"],
        created_at=row["created_at"],
    )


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
        rejection_reason=row["rejection_reason"],
    )


def _to_bot_user(row: sqlite3.Row) -> BotUser:
    return BotUser(row["user_id"], row["username"], row["full_name"] or "")
