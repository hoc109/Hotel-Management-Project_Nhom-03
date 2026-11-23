"""Kiểm thử Phase 5: KPI, tùy chọn biểu đồ ECharts, trang Dashboard, xóa placeholders & xuất CSV."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from nicegui import app
from nicegui.client import Client
from nicegui.page import page as PageRoute

from tests.helpers import HotelTestCase

from hotel.models import RoomStatus, StandardRoom
from hotel.web.pages import register_pages
from hotel.web.pages.dashboard_page import (
    available_revenue_years,
    build_revenue_chart_options,
    build_room_type_chart_options,
    dashboard_page,
)
from hotel.web.state import HotelWebState, run_action, set_state


class _FakeStorage:
    def __init__(self, username: str) -> None:
        self.user: dict = {"username": username}


class Phase5WebTests(HotelTestCase):

    def _setup_populated_hotel(self) -> None:
        self.add_basic_data()
        h = self.hotel
        # R005 để tạo đa dạng trạng thái (BOOKED chờ nhận, CHECKED_IN đang ở, CHECKED_OUT + CLEANING)
        h.add_room(StandardRoom("R005", "103", 550_000))

        # 1. Đã trả phòng ở năm 2025 (R002 -> CLEANING)
        self.today = self.d(-35)
        h.create_booking("B001", "G001", "R002", self.d(-35), self.d(-34))
        h.check_in("B001")
        h.check_out("B001")
        h.mark_room_cleaned("R002")

        # 2. Đã trả phòng hôm nay ở năm 2026 (R003 -> giữ trạng thái CLEANING)
        self.today = self.TODAY
        h.create_booking("B002", "G002", "R003", self.TODAY, self.d(1))
        h.check_in("B002")
        h.add_service_to_booking("B002", "S001", 2)
        h.check_out("B002")

        # 3. Đang lưu trú hôm nay (R001)
        h.create_booking("B003", "G001", "R001", self.TODAY, self.d(2))
        h.check_in("B003")

        # 4. Đặt trước chờ nhận hôm nay (R005)
        h.create_booking("B004", "G002", "R005", self.TODAY, self.d(1))

    def test_chart_option_builders_populated_and_empty(self):
        # 1. Khách sạn rỗng hoàn toàn -> vẫn sinh JSON hợp lệ, không chia cho 0
        empty_summary = self.hotel.reports.dashboard_summary(days=14)
        self.assertEqual(available_revenue_years(empty_summary), [])

        empty_monthly = build_revenue_chart_options(empty_summary, mode="monthly")
        empty_daily = build_revenue_chart_options(empty_summary, mode="daily")
        empty_type_rev = build_room_type_chart_options(empty_summary, mode="revenue")
        empty_type_occ = build_room_type_chart_options(empty_summary, mode="occupancy")

        self.assertEqual(empty_monthly["xAxis"]["data"], [])
        self.assertEqual(empty_monthly["title"]["text"], "Chưa có dữ liệu doanh thu")
        self.assertEqual(len(empty_daily["xAxis"]["data"]), 14)
        self.assertTrue(all(v == 0 for v in empty_daily["series"][0]["data"]))
        self.assertEqual(empty_type_rev["series"][0]["data"], [])
        self.assertEqual(empty_type_occ["title"]["text"], "Chưa có dữ liệu phòng")
        for opts in (empty_monthly, empty_daily, empty_type_rev, empty_type_occ):
            json.dumps(opts, ensure_ascii=False)

        # 2. Khách sạn có dữ liệu 2 năm + đa loại phòng
        self._setup_populated_hotel()
        summary = self.hotel.reports.dashboard_summary(days=14)
        self.assertEqual(available_revenue_years(summary), [2025, 2026])

        monthly_all = build_revenue_chart_options(summary, mode="monthly")
        self.assertEqual(monthly_all["series"][0]["type"], "bar")
        self.assertEqual(monthly_all["xAxis"]["data"], ["12/2025", "01/2026"])

        monthly_2026 = build_revenue_chart_options(summary, mode="monthly", year=2026)
        self.assertEqual(monthly_2026["xAxis"]["data"], ["01/2026"])
        self.assertEqual(len(monthly_2026["series"][0]["data"]), 1)
        self.assertGreater(monthly_2026["series"][0]["data"][0], 0)

        daily_opts = build_revenue_chart_options(summary, mode="daily")
        self.assertEqual(daily_opts["series"][0]["type"], "line")
        self.assertEqual(len(daily_opts["xAxis"]["data"]), 14)
        self.assertEqual(daily_opts["xAxis"]["data"][-1], self.TODAY.strftime("%d/%m"))
        self.assertGreater(daily_opts["series"][0]["data"][-1], 0)

        type_rev = build_room_type_chart_options(summary, mode="revenue")
        self.assertEqual(type_rev["series"][0]["type"], "pie")
        names = {item["name"] for item in type_rev["series"][0]["data"]}
        self.assertEqual(names, {"Cao cấp", "Suite"})

        type_occ = build_room_type_chart_options(summary, mode="occupancy")
        self.assertEqual(len(type_occ["series"]), 2)
        self.assertEqual(type_occ["series"][0]["name"], "Đang ở")
        self.assertIn("Tiêu chuẩn", type_occ["xAxis"]["data"])
        for opts in (monthly_all, monthly_2026, daily_opts, type_rev, type_occ):
            json.dumps(opts, ensure_ascii=False)

    def test_placeholders_removed_and_root_route_uses_dashboard(self):
        placeholders_path = Path(__file__).resolve().parents[1] / "hotel" / "web" / "pages" / "placeholders.py"
        self.assertFalse(placeholders_path.exists())

        set_state(HotelWebState(self.hotel))
        self.addCleanup(set_state, None)
        register_pages()

        endpoints = {
            getattr(route, "path", None): getattr(route, "endpoint", None)
            for route in app.routes
        }
        self.assertEqual(endpoints["/"].__module__, "hotel.web.pages.dashboard_page")

    def test_dashboard_renders_populated_and_empty_for_both_roles(self):
        # 1. Dữ liệu rỗng (Admin)
        set_state(HotelWebState(self.hotel))
        self.addCleanup(set_state, None)
        register_pages()

        admin_storage = _FakeStorage("admin")
        with patch("hotel.web.auth_guard.app.storage", admin_storage), \
                patch("hotel.web.layout.app.storage", admin_storage), \
                patch("hotel.web.state.app.storage", admin_storage):
            client = Client(PageRoute("/"))
            try:
                with client:
                    self.assertIsNone(dashboard_page())
            finally:
                client.delete()

        # 2. Dữ liệu đầy đủ (có chờ nhận, đang ở, đang dọn dẹp, doanh thu) cho cả Admin & Lễ tân
        self._setup_populated_hotel()
        self.assertEqual(self.hotel.rooms.get("R003").status, RoomStatus.CLEANING)

        for username in ("admin", "letan"):
            storage = _FakeStorage(username)
            with patch("hotel.web.auth_guard.app.storage", storage), \
                    patch("hotel.web.layout.app.storage", storage), \
                    patch("hotel.web.state.app.storage", storage):
                client = Client(PageRoute("/"))
                try:
                    with client:
                        self.assertIsNone(dashboard_page())
                finally:
                    client.delete()

    def test_csv_export_rbac_via_run_action(self):
        self._setup_populated_hotel()
        set_state(HotelWebState(self.hotel))
        self.addCleanup(set_state, None)

        letan = self.hotel.authenticate("letan", "letan123")
        admin = self.hotel.authenticate("admin", "admin123")

        with patch("hotel.web.state.ui.notify") as mock_notify:
            ok_staff, path_staff = run_action(
                lambda: self.hotel.export_csv("revenue"),
                user=letan,
            )
            self.assertFalse(ok_staff)
            self.assertIsNone(path_staff)
            self.assertEqual(mock_notify.call_args.kwargs["type"], "negative")

            for kind in ("rooms", "bookings", "revenue"):
                ok_admin, csv_path = run_action(
                    lambda k=kind: self.hotel.export_csv(k),
                    user=admin,
                    notify_success=f"OK {kind}",
                )
                self.assertTrue(ok_admin)
                self.assertIsNotNone(csv_path)
                self.assertTrue(csv_path.is_file())
                raw_bytes = csv_path.read_bytes()
                self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"))


if __name__ == "__main__":
    unittest.main()
