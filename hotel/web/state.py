"""Quản lý trạng thái ứng dụng Web, EventBus làm mới giao diện và thực thi an toàn."""

import secrets
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from nicegui import app, ui

from hotel.managers.hotel_manager import HotelManager
from hotel.models.user import User
from hotel.utils.exceptions import HotelError

T = TypeVar("T")


class EventBus:
    """Bộ phát sự kiện nhẹ để đồng bộ và tự làm mới dữ liệu trên UI."""

    def __init__(self) -> None:
        self._listeners: dict[str, list[Callable[[], Any]]] = {}
        self._lock = threading.RLock()

    def subscribe(self, topic: str, callback: Callable[[], Any]) -> Callable[[], None]:
        """Đăng ký hàm ``callback`` cho ``topic``; trả về hàm hủy đăng ký."""
        with self._lock:
            bucket = self._listeners.setdefault(topic, [])
            bucket.append(callback)

            def unsubscribe() -> None:
                with self._lock:
                    if callback in bucket:
                        bucket.remove(callback)

            return unsubscribe

    def emit(self, *topics: str) -> None:
        """Phát sự kiện cho các ``topics`` (và ``'all'``), tự gỡ listener đã ngắt kết nối."""
        targets: list[str] = []
        for topic in (*topics, "all"):
            if topic and topic not in targets:
                targets.append(topic)
        with self._lock:
            snapshot = {t: list(self._listeners.get(t, [])) for t in targets}

        dead_by_topic: dict[str, list[Callable[[], Any]]] = {}
        for topic, callbacks in snapshot.items():
            for cb in callbacks:
                try:
                    cb()
                except Exception:  # noqa: BLE001 - client đã đóng tab hoặc hết hạn
                    dead_by_topic.setdefault(topic, []).append(cb)

        if dead_by_topic:
            with self._lock:
                for topic, dead in dead_by_topic.items():
                    bucket = self._listeners.get(topic, [])
                    for cb in dead:
                        if cb in bucket:
                            bucket.remove(cb)


def get_storage_secret(data_dir: str | Path) -> str:
    """Đọc hoặc tự sinh khóa bí mật ký cookie phiên tại ``data/.web_secret``."""
    secret_path = Path(data_dir) / ".web_secret"
    if secret_path.is_file():
        existing = secret_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_hex(32)
    secret_path.write_text(secret, encoding="utf-8")
    return secret


class HotelWebState:
    """Lưu ``HotelManager`` dùng chung và ``EventBus`` cho ứng dụng Web."""

    def __init__(self, hotel: HotelManager, load_warnings: list[str] | None = None) -> None:
        self.hotel = hotel
        self.events = EventBus()
        self.load_warnings = list(load_warnings or [])


_state_lock = threading.Lock()
_state: HotelWebState | None = None


def init_state(base_dir: str | Path | None = None, *,
               force_reload: bool = False) -> HotelWebState:
    """Khởi tạo (một lần duy nhất) ``HotelManager`` dùng SQLite và nạp dữ liệu."""
    global _state
    with _state_lock:
        if _state is not None and not force_reload:
            return _state
        root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parents[2]
        hotel = HotelManager(
            data_dir=root / "data",
            invoice_dir=root / "invoices",
            export_dir=root / "exports",
            backend="sqlite",
        )
        warnings = hotel.load(seed_if_empty=True)
        _state = HotelWebState(hotel, warnings)
        return _state


def get_state() -> HotelWebState:
    """Lấy trạng thái ứng dụng Web hiện tại (tự khởi tạo nếu chưa gọi ``init_state``)."""
    if _state is None:
        return init_state()
    return _state


def set_state(state: HotelWebState | None) -> None:
    """Ghi đè hoặc xóa trạng thái (phục vụ kiểm thử tự động)."""
    global _state
    with _state_lock:
        _state = state


def _current_actor() -> str | None:
    try:
        return app.storage.user.get("username")
    except RuntimeError:
        return None


def run_action(action: Callable[[], T], *, user: User | str | None = None,
               notify_success: str | None = None,
               topic: str | tuple[str, ...] | None = None) -> tuple[bool, T | None]:
    """Thực thi thao tác nghiệp vụ dưới quyền người dùng phiên hiện tại.

    Bắt mọi ``HotelError`` để hiển thị thông báo thân thiện qua ``ui.notify``,
    đồng thời phát sự kiện làm mới giao diện nếu thành công.
    """
    state = get_state()
    actor = user if user is not None else _current_actor()
    try:
        with state.hotel.as_user(actor):
            result = action()
    except HotelError as exc:
        ui.notify(str(exc), type="negative", position="top-right")
        return False, None

    if notify_success:
        ui.notify(notify_success, type="positive", position="top-right")
    if topic:
        topics = (topic,) if isinstance(topic, str) else topic
        state.events.emit(*topics)
    return True, result
