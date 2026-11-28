"""Điểm khởi chạy chương trình Quản lý Khách sạn.

Họ và tên : Đỗ Năng Hiệu
Chức năng  : F1 – Khung Menu Console & F2 – Lớp thực thể OOP
Mô tả     : File entry-point của toàn bộ ứng dụng.
             - Cấu hình encoding UTF-8 cho console Windows (hỗ trợ tiếng Việt).
             - Khởi tạo đối tượng ``HotelManager`` (tầng nghiệp vụ trung tâm).
             - Khởi tạo ``HotelApp`` (tầng giao diện Console – F1) rồi gọi ``run()``
               để bắt đầu vòng lặp đăng nhập → menu chính → menu con.

Cách chạy:
    python main.py
"""

import os
import sys
from pathlib import Path

from hotel.managers.hotel_manager import HotelManager  # Tầng nghiệp vụ
from hotel.ui.app import HotelApp                      # Tầng giao diện Console (F1)

# Thư mục gốc của dự án (nơi chứa main.py)
BASE_DIR = Path(__file__).resolve().parent


def main() -> None:
    """Hàm chính: cấu hình môi trường → tạo HotelManager → chạy HotelApp."""

    # --- Bước 1: Cấu hình encoding UTF-8 để hiển thị đúng tiếng Việt ---
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")

    # --- Bước 2: Đặt thư mục làm việc về thư mục gốc dự án ---
    os.chdir(BASE_DIR)

    # --- Bước 3: Khởi tạo HotelManager với các thư mục dữ liệu ---
    hotel = HotelManager(
        data_dir=BASE_DIR / "data",        # Thư mục lưu trữ JSON / SQLite
        invoice_dir=BASE_DIR / "invoices",  # Thư mục xuất hóa đơn .txt
        export_dir=BASE_DIR / "exports",    # Thư mục xuất báo cáo CSV
    )

    # --- Bước 4: Chạy ứng dụng Console (F1 – vòng lặp menu chính) ---
    HotelApp(hotel).run()


if __name__ == "__main__":
    main()
