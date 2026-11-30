"""Lớp cơ sở cho các màn hình (nhóm chức năng) của giao diện Console.

Họ và tên : Đỗ Năng Hiệu
Chức năng  : F1 – Khung Menu Console
Mô tả     : Lớp trừu tượng ``BaseScreen(ABC)`` làm lớp cha cho mọi menu con
             (RoomScreen, GuestScreen, BookingScreen...).
             - Mỗi lớp con khai báo ``menu_items()`` → danh sách ``MenuItem``.
             - ``run()`` tạo đối tượng ``Menu`` rồi chạy vòng lặp; khi quay lại
               trả ``None`` để menu cha tiếp tục.
             - Cung cấp tiện ích nhập liệu dùng chung: ``ask_existing()``,
               ``ask_new_id()`` (kiểm tra trùng mã, gợi ý mã kế tiếp).
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from hotel.ui.menu import Menu, MenuItem, MenuSignal
from hotel.utils.exceptions import ValidationError
from hotel.utils.input_helper import ask

if TYPE_CHECKING:
    from hotel.managers.base_manager import BaseManager
    from hotel.managers.hotel_manager import HotelManager


class BaseScreen(ABC):
    """Mỗi màn hình con kế thừa lớp này và khai báo danh sách chức năng."""

    TITLE = ""

    def __init__(self, hotel: "HotelManager") -> None:
        self._hotel = hotel

    @abstractmethod
    def menu_items(self) -> list[MenuItem]:
        """Danh sách chức năng của màn hình."""

    def header(self) -> str:
        user = self._hotel.current_user
        return f"Người dùng: {user}" if user else ""

    def run(self) -> MenuSignal | None:
        """Mở menu con; khi quay lại thì trả ``None`` để menu cha tiếp tục."""
        signal = Menu(self.TITLE, self.menu_items(), self._hotel.can, header=self.header).run()
        return signal if signal != MenuSignal.BACK else None

    # ------------------------------------------------------ tiện ích nhập
    # PHẦN CỦA ĐỖ PHÚ ĐẠT - hỗ trợ F5 (nhập mã và tìm chính xác đối tượng trước khi xóa)
    # [F5] Nhập mã và tìm CHÍNH XÁC đối tượng đang tồn tại; không thấy thì báo lỗi và cho nhập lại.
    @staticmethod
    def ask_existing(manager: "BaseManager", prompt: str,
                     condition: Callable[[Any], str | None] | None = None) -> Any:
        """Nhập mã và trả về đối tượng đang tồn tại (nhập lại nếu không thấy).

        ``condition(obj)`` trả về chuỗi lỗi nếu đối tượng không phù hợp.
        """
        def validator(raw: str) -> Any:
            obj = manager.find(raw)
            if obj is None:
                raise ValidationError(f"Không tìm thấy {manager.entity_name} có mã '{raw}'.")
            if condition:
                error = condition(obj)
                if error:
                    raise ValidationError(error)
            return obj
        return ask(prompt, validator=validator)

    @staticmethod
    def ask_new_id(manager: "BaseManager", prompt: str, prefix: str,
                   id_validator: Callable[[str], str]) -> str:
        """Nhập mã mới (gợi ý mã kế tiếp), báo lỗi ngay nếu trùng."""
        suggestion = manager.next_id(prefix)

        def validator(raw: str) -> str:
            new_id = id_validator(raw)
            if manager.exists(new_id):
                raise ValidationError(f"Mã {manager.entity_name} '{new_id}' đã tồn tại.")
            return new_id
        return ask(prompt, validator=validator, default=suggestion)
