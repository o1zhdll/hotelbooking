"""
Подключение к SQLite и схема базы.

Защита от двойного бронирования на уровне базы — триггеры no_overlap_*:
SQLite откажет в записи брони, если на этот номер уже есть активная
(не отменённая и не завершённая) бронь с пересекающимися датами.
Это последняя линия обороны, даже если кто-то обойдёт проверки в коде.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    number      TEXT    NOT NULL UNIQUE,
    type        TEXT    NOT NULL CHECK (type IN ('comfort', 'superior', 'deluxe', 'presidential')),
    base_rate   TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS bookings (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id           INTEGER NOT NULL REFERENCES rooms(id),  -- подобран системой, гостю виден после оплаты
    room_type         TEXT    NOT NULL,
    stay_type         TEXT    NOT NULL DEFAULT 'night' CHECK (stay_type IN ('night', 'day')),
    guest_name        TEXT    NOT NULL,
    guest_email       TEXT    NOT NULL,
    guest_phone       TEXT    NOT NULL,
    check_in          TEXT    NOT NULL,              -- ISO-дата YYYY-MM-DD
    check_out         TEXT    NOT NULL,
    guests_count      INTEGER NOT NULL CHECK (guests_count > 0),
    extras            TEXT    NOT NULL DEFAULT '[]', -- JSON-список
    pricing_strategy  TEXT    NOT NULL,
    total_price       TEXT    NOT NULL,              -- Decimal строкой, без потерь точности
    price_breakdown   TEXT    NOT NULL DEFAULT '[]',
    payment_reference TEXT,
    status            TEXT    NOT NULL DEFAULT 'pending',
    CHECK (check_out > check_in)
);

CREATE INDEX IF NOT EXISTS idx_bookings_room_dates ON bookings (room_id, check_in, check_out);

-- Новая активная бронь не должна пересекаться с другими активными бронями этого номера.
CREATE TRIGGER IF NOT EXISTS no_overlap_insert
BEFORE INSERT ON bookings
WHEN NEW.status NOT IN ('cancelled', 'completed')
BEGIN
    SELECT RAISE(ABORT, 'ROOM_ALREADY_BOOKED')
    WHERE EXISTS (
        SELECT 1 FROM bookings b
        WHERE b.room_id = NEW.room_id
          AND b.status NOT IN ('cancelled', 'completed')
          AND b.check_in < NEW.check_out
          AND NEW.check_in < b.check_out
    );
END;

-- То же при изменении дат или номера существующей брони.
CREATE TRIGGER IF NOT EXISTS no_overlap_update
BEFORE UPDATE OF room_id, check_in, check_out, status ON bookings
WHEN NEW.status NOT IN ('cancelled', 'completed')
BEGIN
    SELECT RAISE(ABORT, 'ROOM_ALREADY_BOOKED')
    WHERE EXISTS (
        SELECT 1 FROM bookings b
        WHERE b.id <> NEW.id
          AND b.room_id = NEW.room_id
          AND b.status NOT IN ('cancelled', 'completed')
          AND b.check_in < NEW.check_out
          AND NEW.check_in < b.check_out
    );
END;
"""

OVERLAP_ERROR = "ROOM_ALREADY_BOOKED"

# Версия схемы. Если файл базы создан старой версией проекта (другие категории номеров),
# таблицы пересоздаются: проект учебный, ценных данных в старой базе нет.
SCHEMA_VERSION = 2


class Database:
    """
    Выдаёт соединения с SQLite. Внутри transaction() все запросы одного потока
    идут через одно соединение, а BEGIN IMMEDIATE сразу берёт блокировку на запись:
    другой запрос, пытающийся писать, подождёт, пока первый не закончит.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._local = threading.local()
        with self.connection() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            self._migrate(conn)
            conn.executescript(SCHEMA)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        has_tables = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'rooms'").fetchone()
        if has_tables and version != SCHEMA_VERSION:
            conn.executescript("DROP TABLE IF EXISTS bookings; DROP TABLE IF EXISTS rooms;")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=15, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        active = getattr(self._local, "conn", None)
        if active is not None:  # уже внутри транзакции этого потока
            yield active
            return
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        active = getattr(self._local, "conn", None)
        if active is not None:  # вложенный вызов: используем внешнюю транзакцию
            yield active
            return
        conn = self._connect()
        conn.execute("BEGIN IMMEDIATE")
        self._local.conn = conn
        try:
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        finally:
            self._local.conn = None
            conn.close()
