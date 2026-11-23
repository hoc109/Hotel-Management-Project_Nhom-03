"""Lưu trữ dữ liệu bằng SQLite (WAL mode + khóa ngoại) và migrate từ JSON.

Mỗi thao tác mở kết nối ngắn hạn trong ``contextlib.closing`` để:
* Bật đầy đủ ``PRAGMA foreign_keys = ON`` và ``PRAGMA journal_mode = WAL``;
* Chia sẻ file DB an toàn giữa bản Console CLI (``main.py``) và Web NiceGUI;
* Không giữ file handle khóa thư mục trên Windows.
"""

import contextlib
import sqlite3
import threading
from pathlib import Path
from typing import Any

from hotel.storage.base_storage import StorageBackend
from hotel.storage.json_storage import JsonStorage
from hotel.utils.exceptions import StorageError

_DATASETS = ("rooms", "guests", "services", "bookings", "users")

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS meta (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS rooms (
        room_id           TEXT PRIMARY KEY,
        type              TEXT NOT NULL CHECK (type IN ('standard', 'deluxe', 'suite')),
        room_number       TEXT NOT NULL UNIQUE,
        price_per_night   REAL NOT NULL CHECK (price_per_night > 0),
        status            TEXT NOT NULL CHECK (
                              status IN ('available', 'occupied', 'cleaning', 'maintenance')
                          ),
        basic_service     TEXT,
        extra_service_fee REAL,
        butler_fee        REAL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS guests (
        guest_id  TEXT PRIMARY KEY,
        full_name TEXT NOT NULL,
        phone     TEXT NOT NULL,
        id_card   TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS services (
        service_id TEXT PRIMARY KEY,
        name       TEXT NOT NULL,
        price      REAL NOT NULL CHECK (price > 0),
        unit       TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bookings (
        booking_id     TEXT PRIMARY KEY,
        guest_id       TEXT NOT NULL,
        room_id        TEXT NOT NULL,
        check_in       TEXT NOT NULL,
        check_out      TEXT NOT NULL,
        status         TEXT NOT NULL CHECK (
                           status IN ('booked', 'checked_in', 'checked_out', 'cancelled')
                       ),
        created_on     TEXT NOT NULL,
        room_number    TEXT NOT NULL DEFAULT '',
        room_type      TEXT NOT NULL DEFAULT '',
        room_cost      REAL NOT NULL DEFAULT 0,
        discount_rate  REAL NOT NULL DEFAULT 0,
        checked_in_on  TEXT,
        checked_out_on TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS booking_services (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        booking_id   TEXT NOT NULL,
        service_id   TEXT NOT NULL,
        service_name TEXT NOT NULL,
        unit_price   REAL NOT NULL CHECK (unit_price > 0),
        quantity     INTEGER NOT NULL CHECK (quantity >= 1),
        used_on      TEXT NOT NULL,
        FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS users (
        username      TEXT PRIMARY KEY,
        full_name     TEXT NOT NULL,
        role          TEXT NOT NULL CHECK (role IN ('admin', 'receptionist')),
        password_hash TEXT NOT NULL,
        salt          TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_bookings_room_status ON bookings(room_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_bookings_guest ON bookings(guest_id)",
    "CREATE INDEX IF NOT EXISTS idx_bookings_dates ON bookings(check_in, check_out)",
    "CREATE INDEX IF NOT EXISTS idx_booking_services_booking ON booking_services(booking_id)",
)


class SqliteStorage(StorageBackend):
    """Lưu trữ dữ liệu bằng SQLite trong file ``data/hotel.db``."""

    def __init__(self, db_path: str | Path, json_dir: str | Path | None = None) -> None:
        self.__db_path = Path(db_path)
        self.__json_dir = Path(json_dir) if json_dir is not None else self.__db_path.parent
        self.__warnings: list[str] = []
        self.__lock = threading.RLock()

    @property
    def db_path(self) -> Path:
        return self.__db_path

    @property
    def json_dir(self) -> Path:
        return self.__json_dir

    @property
    def warnings(self) -> list[str]:
        with self.__lock:
            return list(self.__warnings)

    def clear_warnings(self) -> None:
        with self.__lock:
            self.__warnings.clear()

    # ------------------------------------------------------------ kết nối DB
    @contextlib.contextmanager
    def _connect(self):
        self.__db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.__db_path, timeout=10.0)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            for stmt in _SCHEMA_STATEMENTS:
                conn.execute(stmt)
            conn.commit()
            yield conn
        finally:
            conn.close()

    def pragma_info(self) -> dict[str, Any]:
        """Kiểm tra cấu hình PRAGMA đang hiệu lực trên kết nối SQLite."""
        with self.__lock, self._connect() as conn:
            fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
            jm = conn.execute("PRAGMA journal_mode").fetchone()[0]
            return {"foreign_keys": int(fk), "journal_mode": str(jm).lower()}

    @staticmethod
    def _meta_key(name: str) -> str:
        return f"dataset:{name}"

    def _is_dataset_initialized(self, conn: sqlite3.Connection, name: str) -> bool:
        row = conn.execute("SELECT 1 FROM meta WHERE key = ?",
                           (self._meta_key(name),)).fetchone()
        if row is not None:
            return True
        if name in _DATASETS:
            count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]  # noqa: S608
            return count > 0
        return False

    def has_any_data(self) -> bool:
        """Kiểm tra DB đã có dữ liệu ở bất kỳ bảng nghiệp vụ/tài khoản nào chưa."""
        with self.__lock:
            if not self.__db_path.is_file():
                return False
            try:
                with self._connect() as conn:
                    for name in _DATASETS:
                        if conn.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone() is not None:  # noqa: S608
                            return True
                    return False
            except sqlite3.Error as exc:
                raise StorageError(f"Không kiểm tra được SQLite {self.__db_path}: {exc}") from exc

    def exists(self, name: str) -> bool:
        with self.__lock:
            if name not in _DATASETS or not self.__db_path.is_file():
                return False
            try:
                with self._connect() as conn:
                    return self._is_dataset_initialized(conn, name)
            except sqlite3.Error as exc:
                raise StorageError(f"Lỗi truy vấn SQLite: {exc}") from exc

    # ------------------------------------------------------------ nạp dữ liệu
    def load(self, name: str) -> list[dict] | None:
        if name not in _DATASETS:
            raise StorageError(f"Tập dữ liệu '{name}' không được hỗ trợ.")
        with self.__lock:
            if not self.__db_path.is_file():
                return None
            try:
                with self._connect() as conn:
                    if not self._is_dataset_initialized(conn, name):
                        return None
                    return getattr(self, f"_load_{name}")(conn)
            except sqlite3.Error as exc:
                raise StorageError(f"Không đọc được bảng '{name}' từ SQLite: {exc}") from exc

    @staticmethod
    def _load_rooms(conn: sqlite3.Connection) -> list[dict]:
        rows = conn.execute(
            "SELECT room_id, type, room_number, price_per_night, status, "
            "basic_service, extra_service_fee, butler_fee FROM rooms ORDER BY rowid"
        ).fetchall()
        result = []
        for row in rows:
            item = {
                "type": row["type"],
                "room_id": row["room_id"],
                "room_number": row["room_number"],
                "price_per_night": row["price_per_night"],
                "status": row["status"],
            }
            if row["basic_service"] is not None:
                item["basic_service"] = row["basic_service"]
            if row["extra_service_fee"] is not None:
                item["extra_service_fee"] = row["extra_service_fee"]
            if row["butler_fee"] is not None:
                item["butler_fee"] = row["butler_fee"]
            result.append(item)
        return result

    @staticmethod
    def _load_guests(conn: sqlite3.Connection) -> list[dict]:
        rows = conn.execute(
            "SELECT guest_id, full_name, phone, id_card FROM guests ORDER BY rowid"
        ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _load_services(conn: sqlite3.Connection) -> list[dict]:
        rows = conn.execute(
            "SELECT service_id, name, price, unit FROM services ORDER BY rowid"
        ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _load_bookings(conn: sqlite3.Connection) -> list[dict]:
        booking_rows = conn.execute(
            "SELECT booking_id, guest_id, room_id, check_in, check_out, status, created_on, "
            "room_number, room_type, room_cost, discount_rate, checked_in_on, checked_out_on "
            "FROM bookings ORDER BY rowid"
        ).fetchall()
        service_rows = conn.execute(
            "SELECT booking_id, service_id, service_name, unit_price, quantity, used_on "
            "FROM booking_services ORDER BY id"
        ).fetchall()
        services_by_booking: dict[str, list[dict]] = {}
        for row in service_rows:
            services_by_booking.setdefault(row["booking_id"], []).append({
                "service_id": row["service_id"],
                "service_name": row["service_name"],
                "unit_price": row["unit_price"],
                "quantity": row["quantity"],
                "used_on": row["used_on"],
            })
        result = []
        for row in booking_rows:
            item = dict(row)
            item["services"] = services_by_booking.get(row["booking_id"], [])
            result.append(item)
        return result

    @staticmethod
    def _load_users(conn: sqlite3.Connection) -> list[dict]:
        rows = conn.execute(
            "SELECT username, full_name, role, password_hash, salt FROM users ORDER BY rowid"
        ).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------ lưu dữ liệu
    def save(self, name: str, records: list[dict]) -> None:
        self.save_many({name: records})

    def save_many(self, datasets: dict[str, list[dict]]) -> None:
        if not datasets:
            return
        unknown = set(datasets) - set(_DATASETS)
        if unknown:
            raise StorageError(f"Tập dữ liệu không hợp lệ: {', '.join(sorted(unknown))}.")
        with self.__lock:
            try:
                with self._connect() as conn:
                    with conn:
                        for name, records in datasets.items():
                            getattr(self, f"_save_{name}")(conn, records)
                            conn.execute(
                                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, '1')",
                                (self._meta_key(name),),
                            )
            except sqlite3.Error as exc:
                raise StorageError(f"Không ghi được dữ liệu vào SQLite: {exc}") from exc

    @staticmethod
    def _save_rooms(conn: sqlite3.Connection, records: list[dict]) -> None:
        conn.execute("DELETE FROM rooms")
        conn.executemany(
            "INSERT INTO rooms (room_id, type, room_number, price_per_night, status, "
            "basic_service, extra_service_fee, butler_fee) "
            "VALUES (:room_id, :type, :room_number, :price_per_night, :status, "
            ":basic_service, :extra_service_fee, :butler_fee)",
            [{
                "room_id": r["room_id"],
                "type": r["type"],
                "room_number": r["room_number"],
                "price_per_night": r["price_per_night"],
                "status": r["status"],
                "basic_service": r.get("basic_service"),
                "extra_service_fee": r.get("extra_service_fee"),
                "butler_fee": r.get("butler_fee"),
            } for r in records],
        )

    @staticmethod
    def _save_guests(conn: sqlite3.Connection, records: list[dict]) -> None:
        conn.execute("DELETE FROM guests")
        conn.executemany(
            "INSERT INTO guests (guest_id, full_name, phone, id_card) "
            "VALUES (:guest_id, :full_name, :phone, :id_card)",
            [{
                "guest_id": g["guest_id"],
                "full_name": g["full_name"],
                "phone": g["phone"],
                "id_card": g.get("id_card", ""),
            } for g in records],
        )

    @staticmethod
    def _save_services(conn: sqlite3.Connection, records: list[dict]) -> None:
        conn.execute("DELETE FROM services")
        conn.executemany(
            "INSERT INTO services (service_id, name, price, unit) "
            "VALUES (:service_id, :name, :price, :unit)",
            [{
                "service_id": s["service_id"],
                "name": s["name"],
                "price": s["price"],
                "unit": s.get("unit", "lần"),
            } for s in records],
        )

    @staticmethod
    def _save_bookings(conn: sqlite3.Connection, records: list[dict]) -> None:
        # DELETE FROM bookings sẽ tự động cascade xóa booking_services
        conn.execute("DELETE FROM bookings")
        conn.executemany(
            "INSERT INTO bookings (booking_id, guest_id, room_id, check_in, check_out, status, "
            "created_on, room_number, room_type, room_cost, discount_rate, checked_in_on, "
            "checked_out_on) VALUES (:booking_id, :guest_id, :room_id, :check_in, :check_out, "
            ":status, :created_on, :room_number, :room_type, :room_cost, :discount_rate, "
            ":checked_in_on, :checked_out_on)",
            [{
                "booking_id": b["booking_id"],
                "guest_id": b["guest_id"],
                "room_id": b["room_id"],
                "check_in": b["check_in"],
                "check_out": b["check_out"],
                "status": b["status"],
                "created_on": b["created_on"],
                "room_number": b.get("room_number", ""),
                "room_type": b.get("room_type", ""),
                "room_cost": b.get("room_cost", 0.0),
                "discount_rate": b.get("discount_rate", 0.0),
                "checked_in_on": b.get("checked_in_on"),
                "checked_out_on": b.get("checked_out_on"),
            } for b in records],
        )
        service_rows = [
            {
                "booking_id": b["booking_id"],
                "service_id": s["service_id"],
                "service_name": s["service_name"],
                "unit_price": s["unit_price"],
                "quantity": s["quantity"],
                "used_on": s["used_on"],
            }
            for b in records
            for s in b.get("services", [])
        ]
        if service_rows:
            conn.executemany(
                "INSERT INTO booking_services (booking_id, service_id, service_name, unit_price, "
                "quantity, used_on) VALUES (:booking_id, :service_id, :service_name, :unit_price, "
                ":quantity, :used_on)",
                service_rows,
            )

    @staticmethod
    def _save_users(conn: sqlite3.Connection, records: list[dict]) -> None:
        conn.execute("DELETE FROM users")
        conn.executemany(
            "INSERT INTO users (username, full_name, role, password_hash, salt) "
            "VALUES (:username, :full_name, :role, :password_hash, :salt)",
            [{
                "username": u["username"],
                "full_name": u["full_name"],
                "role": u["role"],
                "password_hash": u["password_hash"],
                "salt": u["salt"],
            } for u in records],
        )

    # ------------------------------------------------------------ migrate JSON
    def migrate_from_json(self, json_dir: str | Path | None = None, *,
                          force: bool = False) -> list[str]:
        """Tự động chuyển dữ liệu từ ``data/*.json`` sang SQLite nếu DB còn trống."""
        with self.__lock:
            if not force and self.has_any_data():
                return []
            source_dir = Path(json_dir) if json_dir is not None else self.__json_dir
            json_store = JsonStorage(source_dir)
            if not any(json_store.exists(name) for name in _DATASETS):
                return []

            datasets: dict[str, list[dict]] = {}
            for name in _DATASETS:
                if json_store.exists(name):
                    records = json_store.load(name)
                    if records is not None:
                        datasets[name] = records

            notices = list(json_store.warnings)
            self.__warnings.extend(notices)
            if datasets:
                self.save_many(datasets)
                msg = (f"Đã chuyển dữ liệu từ JSON ({source_dir}) sang SQLite "
                       f"({self.__db_path.name}).")
                notices.append(msg)
            return notices


def migrate_json_to_sqlite(data_dir: str | Path = "data", db_path: str | Path | None = None,
                           *, force: bool = False) -> list[str]:
    """Chuyển dữ liệu từ các file JSON trong ``data_dir`` sang SQLite."""
    source_dir = Path(data_dir)
    target_db = Path(db_path) if db_path is not None else source_dir / "hotel.db"
    storage = SqliteStorage(target_db, json_dir=source_dir)
    return storage.migrate_from_json(source_dir, force=force)
