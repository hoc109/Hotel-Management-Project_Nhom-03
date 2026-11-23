"""Điểm khởi chạy giao diện hiện đại 100% Python (NiceGUI) cho Python Hotel.

Cách chạy:
    python web_app.py                  # Mở giao diện Web tại http://127.0.0.1:8080
    python web_app.py --native         # Mở dưới dạng cửa sổ Desktop độc lập
    python web_app.py --port 9000      # Đổi cổng lắng nghe
"""

import argparse
import importlib.util
import sys
from pathlib import Path

from nicegui import ui

from hotel.web.pages import register_pages
from hotel.web.state import HotelWebState, get_storage_secret, init_state

BASE_DIR = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Phân tích tham số dòng lệnh cho giao diện Web / Desktop."""
    parser = argparse.ArgumentParser(description="Khởi chạy giao diện Quản lý Khách sạn (NiceGUI).")
    parser.add_argument("--host", default="127.0.0.1", help="Địa chỉ lắng nghe (mặc định: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Cổng dịch vụ (mặc định: 8080)")
    parser.add_argument("--native", action="store_true",
                        help="Mở dạng cửa sổ Desktop độc lập (yêu cầu pywebview)")
    parser.add_argument("--no-browser", action="store_true",
                        help="Không tự mở trình duyệt khi chạy chế độ Web")
    return parser.parse_args(argv)


def create_app(base_dir: str | Path | None = None) -> HotelWebState:
    """Khởi tạo trạng thái SQLite dùng chung và đăng ký toàn bộ trang NiceGUI."""
    root = Path(base_dir) if base_dir is not None else BASE_DIR
    state = init_state(root)
    register_pages()
    return state


def main(argv: list[str] | None = None) -> None:
    """Khởi chạy máy chủ NiceGUI (Web hoặc Native Desktop)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    args = parse_args(argv)
    if args.native and importlib.util.find_spec("webview") is None:
        print(
            "Chế độ --native yêu cầu thư viện 'pywebview'. "
            "Hãy cài đặt bằng: pip install pywebview",
            file=sys.stderr,
        )
        sys.exit(1)

    state = create_app(BASE_DIR)
    for warning in state.load_warnings:
        print(f"[Cảnh báo] {warning}")

    ui.run(
        host=args.host,
        port=args.port,
        native=args.native,
        window_size=(1280, 820) if args.native else None,
        show=not args.no_browser and not args.native,
        reload=False,
        language="vi",
        title="Python Hotel - Quản lý Khách sạn",
        favicon="🏨",
        storage_secret=get_storage_secret(BASE_DIR / "data"),
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
