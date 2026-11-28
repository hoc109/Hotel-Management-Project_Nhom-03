"""Ứng dụng Console: đăng nhập -> menu chính -> thoát an toàn.

Họ và tên : Đỗ Năng Hiệu
Chức năng  : F1 – Khung Menu Console
Mô tả     : Lớp ``HotelApp`` điều khiển luồng chính của chương trình Console:
             1. Hiển thị banner chào mừng.
             2. Nạp dữ liệu từ ổ đĩa (``hotel.load()``).
             3. Vòng lặp đăng nhập (tối đa 3 lần sai → thoát).
             4. Xây dựng Menu chính 7 mục, mỗi mục mở một ``BaseScreen`` con.
             5. Xử lý tín hiệu ``MenuSignal`` (BACK / LOGOUT / EXIT).
             6. Lưu dữ liệu an toàn trước khi thoát (``_shutdown``).
"""

import colorama

from hotel.managers.hotel_manager import HotelManager
from hotel.ui.account_screen import AccountScreen, ask_password
from hotel.ui.booking_screen import BookingScreen
from hotel.ui.guest_screen import GuestScreen
from hotel.ui.menu import Menu, MenuItem, MenuSignal          # F1: Khung Menu
from hotel.ui.report_screen import ReportScreen
from hotel.ui.room_screen import RoomScreen                   # F1+F2: Quản lý phòng
from hotel.ui.service_screen import ServiceScreen
from hotel.utils.exceptions import AuthenticationError, HotelError, InputCancelled
from hotel.utils.formatter import (color_title, format_date, print_error, print_info,
                                   print_success, print_warning)
from hotel.utils.input_helper import confirm

# Số lần đăng nhập sai tối đa trước khi chương trình tự thoát
MAX_LOGIN_ATTEMPTS = 3

# Banner ASCII hiển thị khi khởi động chương trình
BANNER = r"""
╔══════════════════════════════════════════════════════════╗
║          HỆ THỐNG QUẢN LÝ KHÁCH SẠN - PYTHON HOTEL       ║
║                 Hotel Management System                  ║
╚══════════════════════════════════════════════════════════╝"""


class HotelApp:
    """Điều khiển luồng chính của chương trình Console (F1).

    Luồng: Banner → load() → [đăng nhập → menu chính → menu con]* → shutdown.
    Thuộc tính ``__hotel`` (private) giữ tham chiếu đến tầng nghiệp vụ duy nhất.
    """

    def __init__(self, hotel: HotelManager) -> None:
        self.__hotel = hotel  # Đóng gói: chỉ HotelApp truy cập trực tiếp

    # ------------------------------------------------------------------ luồng chính
    def run(self) -> None:
        """Vòng lặp chính: đăng nhập → menu → đăng xuất/thoát.

        Bắt ``KeyboardInterrupt`` (Ctrl+C) và ``EOFError`` để không crash,
        luôn gọi ``_shutdown()`` nhờ khối ``finally``.
        """
        colorama.just_fix_windows_console()       # Sửa màu ANSI trên Windows
        print(color_title(BANNER))
        try:
            # Nạp dữ liệu từ JSON/SQLite; thu thập cảnh báo (file hỏng…)
            for warning in self.__hotel.load():
                print_warning(warning)
            print_info(f"Hôm nay: {format_date(self.__hotel.today())}. "
                       f"Gõ 'q' ở ô nhập liệu bất kỳ để hủy thao tác.")

            # Vòng lặp: đăng nhập → menu chính → xử lý tín hiệu
            while True:
                if not self._login():             # Đăng nhập thất bại → thoát
                    break
                signal = self._main_menu().run()  # F1: chạy vòng lặp Menu chính
                if signal == MenuSignal.EXIT:     # Tín hiệu thoát toàn bộ
                    break
                # Nếu LOGOUT → đăng xuất rồi quay lại vòng đăng nhập
                self.__hotel.logout()
                print_info("Đã đăng xuất.")
        except (KeyboardInterrupt, EOFError):
            print()
            print_warning("Nhận tín hiệu dừng chương trình (Ctrl+C / hết dữ liệu nhập).")
        finally:
            self._shutdown()                      # Luôn lưu dữ liệu trước khi thoát

    # ------------------------------------------------------------------ đăng nhập
    def _login(self) -> bool:
        """Đăng nhập, tối đa ``MAX_LOGIN_ATTEMPTS`` lần.

        Trả về ``True`` nếu thành công, ``False`` nếu:
        - Người dùng gõ 'q' (hủy).
        - Sai quá số lần cho phép.
        """
        print("\n" + color_title("ĐĂNG NHẬP") + "  (gõ 'q' ở tên đăng nhập để thoát)")
        for attempt in range(1, MAX_LOGIN_ATTEMPTS + 1):
            username = input("Tên đăng nhập: ").strip()
            if username.lower() == "q":
                return False                      # Người dùng chủ động hủy
            try:
                password = ask_password("Mật khẩu")
                user = self.__hotel.login(username, password)
            except InputCancelled:
                return False                      # Gõ 'q' ở ô mật khẩu
            except AuthenticationError as exc:
                left = MAX_LOGIN_ATTEMPTS - attempt
                print_error(f"{exc} Còn {left} lần thử." if left else str(exc))
                continue
            print_success(f"Xin chào {user.full_name} – vai trò: {user.role.label}.")
            return True
        print_error("Đăng nhập sai quá 3 lần. Chương trình sẽ thoát.")
        return False

    # ------------------------------------------------------------------ xác nhận thoát
    def _confirm_exit(self) -> MenuSignal | None:
        """Hỏi xác nhận trước khi thoát; trả ``None`` nếu từ chối (menu tiếp tục)."""
        return MenuSignal.EXIT if confirm("Bạn có chắc muốn thoát chương trình?") else None

    # ------------------------------------------------------------------ menu chính (F1)
    def _main_menu(self) -> Menu:
        """Xây dựng Menu chính gồm 7 mục, mỗi mục liên kết đến một BaseScreen con.

        - Mục 1–6: mở menu con (``pause_after=False`` vì menu con tự dừng).
        - Mục 7: trả ``MenuSignal.LOGOUT`` để quay về vòng đăng nhập.
        - Phím 0: hỏi xác nhận rồi thoát chương trình.
        - ``hotel.can``: hàm kiểm tra quyền RBAC truyền cho Menu engine.
        """
        hotel = self.__hotel
        items = [
            # Mỗi MenuItem: (phím, nhãn, action callback, [quyền], pause_after)
            MenuItem("1", "Quản lý phòng", RoomScreen(hotel).run, pause_after=False),
            MenuItem("2", "Quản lý khách hàng", GuestScreen(hotel).run, pause_after=False),
            MenuItem("3", "Đặt phòng & lưu trú", BookingScreen(hotel).run, pause_after=False),
            MenuItem("4", "Danh mục dịch vụ", ServiceScreen(hotel).run, pause_after=False),
            MenuItem("5", "Thống kê & báo cáo", ReportScreen(hotel).run, pause_after=False),
            MenuItem("6", "Tài khoản", AccountScreen(hotel).run, pause_after=False),
            MenuItem("7", "Đăng xuất", lambda: MenuSignal.LOGOUT, pause_after=False),
        ]
        user = hotel.current_user
        return Menu("Menu chính", items, hotel.can,
                    header=lambda: f"Người dùng: {user}",
                    zero_label="Thoát chương trình", on_zero=self._confirm_exit)

    # ------------------------------------------------------------------ thoát an toàn
    def _shutdown(self) -> None:
        """Lưu toàn bộ dữ liệu ra ổ đĩa trước khi thoát chương trình."""
        try:
            self.__hotel.save()
            print_success("Đã lưu dữ liệu.")
        except HotelError as exc:
            print_error(f"Lưu dữ liệu thất bại: {exc}")
        print(color_title("Cảm ơn bạn đã sử dụng chương trình. Tạm biệt!"))
