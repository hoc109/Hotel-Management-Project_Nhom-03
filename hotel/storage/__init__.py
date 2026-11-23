"""Tầng lưu trữ dữ liệu: SQLite, JSON, migration và dữ liệu mẫu."""

from hotel.storage.base_storage import StorageBackend
from hotel.storage.json_storage import JsonStorage
from hotel.storage.sqlite_storage import SqliteStorage, migrate_json_to_sqlite

__all__ = ["StorageBackend", "JsonStorage", "SqliteStorage", "migrate_json_to_sqlite"]
