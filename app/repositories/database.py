"""
Подключение к SQLite и схема базы.

Защита от двойного бронирования на уровне базы — триггеры no_overlap_*:
SQLite откажет в записи брони, если на этот номер уже есть активная
(не отменённая, не завершённая и не истёкшая) бронь с пересекающимися датами.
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
    payment_provider  TEXT,                          -- kaspi / globalpay: через кого возвращать деньги
    refund_reference  TEXT,                          -- заполнено, если деньги возвращены
    client_ip         TEXT,                          -- для лимита неоплаченных броней
    status            TEXT    NOT NULL DEFAULT 'pending',
    created_at        TEXT    NOT NULL DEFAULT '1970-01-01T00:00:00+00:00',  -- ISO, UTC
    access_code_hash  TEXT    NOT NULL DEFAULT '',  -- SHA-256 кода брони, сам код не храним
    CHECK (check_out > check_in)
);

CREATE INDEX IF NOT EXISTS idx_bookings_room_dates ON bookings (room_id, check_in, check_out);
CREATE INDEX IF NOT EXISTS idx_bookings_status ON bookings (status);

-- Новая активная бронь не должна пересекаться с другими активными бронями этого номера.
CREATE TRIGGER IF NOT EXISTS no_overlap_insert
BEFORE INSERT ON bookings
WHEN NEW.status NOT IN ('cancelled', 'completed', 'expired')
BEGIN
    SELECT RAISE(ABORT, 'ROOM_ALREADY_BOOKED')
    WHERE EXISTS (
        SELECT 1 FROM bookings b
        WHERE b.room_id = NEW.room_id
          AND b.status NOT IN ('cancelled', 'completed', 'expired')
          AND b.check_in < NEW.check_out
          AND NEW.check_in < b.check_out
    );
END;

-- То же при изменении дат или номера существующей брони.
CREATE TRIGGER IF NOT EXISTS no_overlap_update
BEFORE UPDATE OF room_id, check_in, check_out, status ON bookings
WHEN NEW.status NOT IN ('cancelled', 'completed', 'expired')
BEGIN
    SELECT RAISE(ABORT, 'ROOM_ALREADY_BOOKED')
    WHERE EXISTS (
        SELECT 1 FROM bookings b
        WHERE b.id <> NEW.id
          AND b.room_id = NEW.room_id
          AND b.status NOT IN ('cancelled', 'completed', 'expired')
          AND b.check_in < NEW.check_out
          AND NEW.check_in < b.check_out
    );
END;
"""

OVERLAP_ERROR = "ROOM_ALREADY_BOOKED"

# Версия схемы.
#   v1 → другие категории номеров: таблицы пересоздаются (несовместимые данные).
#   v2 → v3: добавлены created_at и access_code_hash, триггеры учитывают статус expired.
#            Данные сохраняются.
#   v3 → v4: payment_provider, refund_reference (возврат денег) и client_ip (лимит). Данные сохраняются.
SCHEMA_VERSION = 4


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
        if not has_tables or version == SCHEMA_VERSION:
            return
        if version > SCHEMA_VERSION:
            # База от более новой версии проекта: удалять чужие данные нельзя
            raise RuntimeError(
                f"Database schema v{version} is newer than supported v{SCHEMA_VERSION}. "
                "Update the project or set another DATABASE_PATH"
            )
        if version == 2:
            conn.executescript(
                """
                BEGIN IMMEDIATE;
                ALTER TABLE bookings ADD COLUMN created_at TEXT NOT NULL DEFAULT '1970-01-01T00:00:00+00:00';
                ALTER TABLE bookings ADD COLUMN access_code_hash TEXT NOT NULL DEFAULT '';
                DROP TRIGGER IF EXISTS no_overlap_insert;
                DROP TRIGGER IF EXISTS no_overlap_update;
                PRAGMA user_version = 3;
                COMMIT;
                """
            )
            version = 3
        if version == 3:
            # Провайдера старых оплат узнаём по виду ссылки на платёж
            conn.executescript(
                """
                BEGIN IMMEDIATE;
                ALTER TABLE bookings ADD COLUMN payment_provider TEXT;
                ALTER TABLE bookings ADD COLUMN refund_reference TEXT;
                ALTER TABLE bookings ADD COLUMN client_ip TEXT;
                UPDATE bookings SET payment_provider = 'kaspi' WHERE payment_reference LIKE 'KASPI-%';
                UPDATE bookings SET payment_provider = 'globalpay'
                WHERE substr(payment_reference, 1, 3) = 'gp_';
                PRAGMA user_version = 4;
                COMMIT;
                """
            )
            return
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
        try:
            conn.execute("BEGIN IMMEDIATE")
            self._local.conn = conn
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:  # BEGIN мог не выполниться, если база занята
                conn.execute("ROLLBACK")
            raise
        finally:
            self._local.conn = None
            conn.close()
