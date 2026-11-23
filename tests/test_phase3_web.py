"""Kiểm thử Phase 3: exclude_booking_id, lọc Sơ đồ phòng, lọc Đặt phòng & route thật."""

import unittest
from unittest.mock import patch

from nicegui import app
from nicegui.client import Client
from nicegui.page import page as PageRoute

from tests.helpers import HotelTestCase

from hotel.models import RoomFactory
from hotel.web.components import (
    open_add_service_dialog,
    open_booking_detail_dialog,
    open_booking_dialog,
    open_invoice_dialog,
)
from hotel.web.pages import register_pages
from hotel.web.pages.bookings_page import bookings_page, filter_bookings
from hotel.web.pages.room_grid_page import filter_room_board, room_grid_page
from hotel.web.state import HotelWebState, set_state


class _FakeStorage:
    def __init__(self, username: str) -> None:
        self.user: dict = {"username": username}


class Phase3WebTests(HotelTestCase):

    def setUp(self) -> None:
        super().setUp()
        self.add_basic_data()

    def test_available_rooms_exclude_booking_id(self):
        """Mở rộng: available_rooms giữ phòng của chính đơn đang sửa khi đổi ngày."""
        h = self.hotel
        h.create_booking("B001", "G001", "R001", self.d(1), self.d(4))
        h.create_booking("B002", "G002", "R002", self.d(1), self.d(4))

        without_exclude = {r.room_id for r in h.bookings.available_rooms(self.d(2), self.d(5))}
        self.assertEqual(without_exclude, {"R003"})

        with_exclude = {
            r.room_id for r in h.bookings.available_rooms(
                self.d(2), self.d(5), exclude_booking_id="B001"
            )
        }
        self.assertEqual(with_exclude, {"R001", "R003"})

        with_type_and_exclude = {
            r.room_id for r in h.bookings.available_rooms(
                self.d(2), self.d(5), room_type="standard", exclude_booking_id="B001"
            )
        }
        self.assertEqual(with_type_and_exclude, {"R001"})

    def test_filter_room_board_all_five_states_and_date_ids(self):
        """Lọc Sơ đồ phòng trên đủ 5 trạng thái, loại phòng, từ khóa và tập phòng trống."""
        h = self.hotel
        h.add_room(RoomFactory.create("standard", "R005", "105", 520_000))
        # R001: Đang ở (occupied)
        h.create_booking("B001", "G001", "R001", self.d(0), self.d(2))
        h.check_in("B001")
        # R002: Đã đặt trước hôm nay (reserved)
        h.create_booking("B002", "G002", "R002", self.d(0), self.d(3))
        # R003: Trả hôm nay -> Đang dọn dẹp (cleaning)
        h.create_booking("B003", "G001", "R003", self.d(0), self.d(1))
        h.check_in("B003")
        h.check_out("B003")
        # R004: Bảo trì (maintenance); R005: Trống (available)

        board = h.bookings.room_board_snapshot()
        self.assertEqual(
            {item["room"].room_id: item["display_status"] for item in board},
            {"R001": "occupied", "R002": "reserved", "R003": "cleaning",
             "R004": "maintenance", "R005": "available"},
        )

        self.assertEqual(
            [i["room"].room_id for i in filter_room_board(board, status_filter="reserved")],
            ["R002"],
        )
        self.assertEqual(
            [i["room"].room_id for i in filter_room_board(board, type_filter="deluxe")],
            ["R002"],
        )
        # Tìm gần đúng không dấu theo tên khách trên thẻ
        self.assertEqual(
            [i["room"].room_id for i in filter_room_board(board, search_text="binh")],
            ["R002"],
        )
        # Lọc theo tập phòng trống từ ngày 1..2 (R001 & R002 bận, R004 bảo trì -> còn R003, R005)
        free_ids = {r.room_id for r in h.bookings.available_rooms(self.d(1), self.d(2))}
        self.assertEqual(
            [i["room"].room_id for i in filter_room_board(board, available_ids=free_ids)],
            ["R005", "R003"],  # R005 là phòng 105, R003 là phòng 301 (sắp theo số phòng)
        )

    def test_filter_bookings_by_keyword_status_and_day(self):
        """Lọc danh sách đặt phòng theo từ khóa không dấu, trạng thái và ngày."""
        h = self.hotel
        h.create_booking("B001", "G001", "R001", self.d(0), self.d(2))
        h.check_in("B001")
        h.create_booking("B002", "G002", "R002", self.d(2), self.d(4))
        h.create_booking("B003", "G001", "R003", self.d(3), self.d(5))
        h.cancel_booking("B003")

        self.assertEqual(
            [b.booking_id for b in filter_bookings(h, keyword="binh")],
            ["B002"],
        )
        self.assertEqual(
            [b.booking_id for b in filter_bookings(h, status_filter="checked_in")],
            ["B001"],
        )
        self.assertEqual(
            [b.booking_id for b in filter_bookings(h, status_filter="cancelled")],
            ["B003"],
        )
        self.assertEqual(
            [b.booking_id for b in filter_bookings(h, day_filter=self.d(2), day_mode="check_in")],
            ["B002"],
        )
        self.assertEqual(
            [b.booking_id for b in filter_bookings(h, day_filter=self.d(2), day_mode="check_out")],
            ["B001"],
        )

    def test_phase3_routes_are_real_pages(self):
        """Đảm bảo /rooms-grid và /bookings đã chuyển sang module trang thật (không còn placeholder)."""
        set_state(HotelWebState(self.hotel))
        self.addCleanup(set_state, None)
        register_pages()

        endpoints = {
            getattr(route, "path", None): getattr(route, "endpoint", None)
            for route in app.routes
        }
        self.assertEqual(endpoints["/rooms-grid"].__module__, "hotel.web.pages.room_grid_page")
        self.assertEqual(endpoints["/bookings"].__module__, "hotel.web.pages.bookings_page")

    def test_pages_and_dialogs_render_in_nicegui_client(self):
        """Render thực tế /rooms-grid, /bookings và các dialog với quyền Admin & Lễ tân."""
        h = self.hotel
        h.create_booking("B001", "G001", "R001", self.d(0), self.d(2))
        h.check_in("B001")
        h.create_booking("B002", "G002", "R002", self.d(1), self.d(3))
        set_state(HotelWebState(h))
        self.addCleanup(set_state, None)
        register_pages()

        for username in ("admin", "letan"):
            storage = _FakeStorage(username)
            actor = h.auth.find(username)
            with patch("hotel.web.auth_guard.app.storage", storage), \
                    patch("hotel.web.layout.app.storage", storage), \
                    patch("hotel.web.state.app.storage", storage):
                for path, page_fn in [("/rooms-grid", room_grid_page),
                                      ("/bookings", bookings_page)]:
                    client = Client(PageRoute(path))
                    try:
                        with client:
                            self.assertIsNone(page_fn())
                    finally:
                        client.delete()

                dlg_client = Client(PageRoute("/rooms-grid"))
                try:
                    with dlg_client:
                        open_booking_dialog(actor)
                        open_booking_dialog(actor, booking=h.bookings.get("B002"))
                        open_add_service_dialog(actor, h.bookings.get("B001"))
                        open_booking_detail_dialog(actor, "B001")
                        open_invoice_dialog(actor, "B001")
                finally:
                    dlg_client.delete()


if __name__ == "__main__":
    unittest.main()
