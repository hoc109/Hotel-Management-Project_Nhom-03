"""Kiểm thử Phase 4: lọc phòng/khách/dịch vụ/hóa đơn, route thật & render NiceGUI."""

import unittest
from unittest.mock import patch

from nicegui import app
from nicegui.client import Client
from nicegui.page import page as PageRoute

from tests.helpers import HotelTestCase

from hotel.models import Service
from hotel.web.pages import register_pages
from hotel.web.pages.guests_page import filter_guests, guests_page
from hotel.web.pages.invoices_page import filter_invoices, invoices_page
from hotel.web.pages.rooms_page import filter_rooms, rooms_page
from hotel.web.pages.services_page import filter_services, services_page
from hotel.web.state import HotelWebState, set_state


class _FakeStorage:
    def __init__(self, username: str) -> None:
        self.user: dict = {"username": username}


class Phase4WebTests(HotelTestCase):

    def setUp(self) -> None:
        super().setUp()
        self.add_basic_data()
        self.hotel.add_service(Service("S002", "Giặt ủi", 30_000, "kg"))

    def test_filter_rooms_by_type_status_price_and_keyword(self):
        h = self.hotel
        # Lọc loại và trạng thái
        self.assertEqual([r.room_id for r in filter_rooms(h, type_filter="deluxe")], ["R002"])
        self.assertEqual([r.room_id for r in filter_rooms(h, status_filter="maintenance")], ["R004"])
        # Khoảng giá (tự hoán đổi min > max)
        self.assertEqual(
            [r.room_id for r in filter_rooms(h, min_price=1_500_000, max_price=480_000)],
            ["R001", "R002"],
        )
        # Tìm không dấu theo mô tả tiện ích
        self.assertEqual([r.room_id for r in filter_rooms(h, keyword="quan gia")], ["R003"])

    def test_filter_guests_fuzzy_and_loyalty(self):
        h = self.hotel
        for i in range(3):
            self.today = self.d(i * 2)
            h.create_booking(f"B00{i + 1}", "G001", "R001", self.today, self.today)
            h.check_in(f"B00{i + 1}")
            h.check_out(f"B00{i + 1}")
            h.mark_room_cleaned("R001")
        self.today = self.TODAY

        # Tìm không dấu theo họ tên và SĐT
        self.assertEqual([x["guest"].guest_id for x in filter_guests(h, keyword="nguyen")], ["G001"])
        self.assertEqual([x["guest"].guest_id for x in filter_guests(h, keyword="0912")], ["G002"])

        # Lọc chỉ khách thân thiết (>= 3 lượt trả phòng)
        loyal = filter_guests(h, loyal_only=True)
        self.assertEqual([x["guest"].guest_id for x in loyal], ["G001"])
        self.assertTrue(loyal[0]["summary"]["is_loyal"])

    def test_filter_services_fuzzy(self):
        h = self.hotel
        self.assertEqual([s.service_id for s in filter_services(h, keyword="giat ui")], ["S002"])
        self.assertEqual([s.service_id for s in filter_services(h, keyword="minibar")], ["S001"])
        self.assertEqual(len(filter_services(h)), 2)

    def test_filter_invoices_excludes_cancelled_and_matches_inv_id(self):
        h = self.hotel
        h.create_booking("B001", "G001", "R002", self.d(0), self.d(1))
        h.check_in("B001")
        h.check_out("B001")
        h.create_booking("B002", "G002", "R003", self.d(0), self.d(2))
        h.check_in("B002")
        h.create_booking("B003", "G002", "R001", self.d(2), self.d(3))
        h.cancel_booking("B003")

        all_inv = filter_invoices(h)
        self.assertEqual([b.booking_id for b in all_inv], ["B002", "B001"])
        self.assertEqual([b.booking_id for b in filter_invoices(h, keyword="INV-B001")], ["B001"])
        self.assertEqual([b.booking_id for b in filter_invoices(h, keyword="binh")], ["B002"])
        self.assertEqual(
            [b.booking_id for b in filter_invoices(h, status_filter="checked_out")],
            ["B001"],
        )

    def test_phase4_routes_are_real_pages_and_render(self):
        """Các route /rooms, /guests, /services, /invoices dùng module thật và render không lỗi."""
        h = self.hotel
        h.create_booking("B001", "G001", "R002", self.d(0), self.d(1))
        h.check_in("B001")
        set_state(HotelWebState(h))
        self.addCleanup(set_state, None)
        register_pages()

        endpoints = {
            getattr(route, "path", None): getattr(route, "endpoint", None)
            for route in app.routes
        }
        self.assertEqual(endpoints["/rooms"].__module__, "hotel.web.pages.rooms_page")
        self.assertEqual(endpoints["/guests"].__module__, "hotel.web.pages.guests_page")
        self.assertEqual(endpoints["/services"].__module__, "hotel.web.pages.services_page")
        self.assertEqual(endpoints["/invoices"].__module__, "hotel.web.pages.invoices_page")

        pages = [
            ("/rooms", rooms_page),
            ("/guests", guests_page),
            ("/services", services_page),
            ("/invoices", invoices_page),
        ]
        for username in ("admin", "letan"):
            storage = _FakeStorage(username)
            with patch("hotel.web.auth_guard.app.storage", storage), \
                    patch("hotel.web.layout.app.storage", storage), \
                    patch("hotel.web.state.app.storage", storage):
                for path, page_fn in pages:
                    client = Client(PageRoute(path))
                    try:
                        with client:
                            self.assertIsNone(page_fn())
                    finally:
                        client.delete()


if __name__ == "__main__":
    unittest.main()
