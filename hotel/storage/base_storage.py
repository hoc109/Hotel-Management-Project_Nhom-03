"""Giao diện trừu tượng cho tầng lưu trữ dữ liệu."""

from abc import ABC, abstractmethod


class StorageBackend(ABC):
    """Lớp cơ sở cho các backend lưu trữ (SQLite, JSON...)."""

    @property
    @abstractmethod
    def warnings(self) -> list[str]:
        """Danh sách cảnh báo phát sinh khi đọc/khởi tạo dữ liệu."""

    @abstractmethod
    def clear_warnings(self) -> None:
        """Xóa các cảnh báo đã ghi nhận."""

    @abstractmethod
    def exists(self, name: str) -> bool:
        """Kiểm tra tập dữ liệu ``name`` đã được khởi tạo/lưu hay chưa."""

    @abstractmethod
    def load(self, name: str) -> list[dict] | None:
        """Nạp danh sách bản ghi của tập dữ liệu ``name``; trả ``None`` nếu chưa có."""

    @abstractmethod
    def save(self, name: str, records: list[dict]) -> None:
        """Lưu danh sách bản ghi của một tập dữ liệu."""

    def save_many(self, datasets: dict[str, list[dict]]) -> None:
        """Lưu nhiều tập dữ liệu cùng lúc (mặc định ghi tuần tự từng tập)."""
        for name, records in datasets.items():
            self.save(name, records)
