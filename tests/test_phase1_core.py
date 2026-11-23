"""Kiểm thử Phase 1: SQLite + auto-migrate, đa phiên ContextVar, CLEANING, helpers & PDF."""

import contextlib
import sqlite3
import sys
import unittest

from tests.helpers import HotelTestCase

from hotel.managers.hotel_manager import HotelManager
from hotel.models import RoomFactory, RoomStatus
from hotel.storage import JsonStorage, SqliteStorage, migrate_json_to_sqlite
from hotel.utils.exceptions import (AuthenticationError, BusinessRuleError,
                                    PermissionDeniedError, ValidationError)


class Phase1CoreTests(HotelTestCase):

    def test_sqlite_pragmas_and_cascade(self):
        """SQLite bật foreign_keys = ON, journal_mode = WAL và cascade xóa booking_services."""
        self.add_basic_data()
        h = self.hotel
        h.create_booking("B001", "G001", "R002", self.d(0), self.d(2))
        h.check_in("B001")
        h.add_service_to_booking("B001", "S001", 2)

        storage = h.storage
        self.assertIsInstance(storage, SqliteStorage)
        pragmas = storage.pragma_info()
        self.assertEqual(pragmas["foreign_keys"], 1)
        self.assertEqual(pragmas["journal_mode"], "wal")

        # Xác nhận khóa ngoại ON DELETE CASCADE trong booking_services hoạt động
        with contextlib.closing(sqlite3.connect(storage.db_path)) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM booking_services WHERE booking_id='B001'").fetchone()[0],
                1,
            )
            conn.execute("DELETE FROM bookings WHERE booking_id='B001'")
            conn.commit()
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM booking_services WHERE booking_id='B001'").fetchone()[0],
                0,
            )

    def test_auto_migrate_from_json_and_idempotent(self):
        """Tự động chuyển dữ liệu từ data/*.json sang hotel.db khi DB chưa tồn tại."""
        json_dir = self.base / "legacy_json"
        legacy = HotelManager(
            data_dir=json_dir,
            invoice_dir=self.base / "inv",
            export_dir=self.base / "exp",
            today_provider=lambda: self.today,
            backend="json",
        )
        legacy.load(seed_if_empty=True)
        self.assertTrue((json_dir / "rooms.json").is_file())
        self.assertIsInstance(legacy.storage, JsonStorage)

        # Mở cùng thư mục bằng SqliteStorage mặc định -> tự động migrate
        migrated = HotelManager(
            data_dir=json_dir,
            invoice_dir=self.base / "inv",
            export_dir=self.base / "exp",
            today_provider=lambda: self.today,
        )
        warnings = migrated.load(seed_if_empty=False)
        self.assertTrue(any("SQLite" in w for w in warnings))
        self.assertTrue((json_dir / "hotel.db").is_file())
        self.assertEqual(len(migrated.rooms), len(legacy.rooms))
        self.assertEqual(len(migrated.guests), len(legacy.guests))
        self.assertEqual(len(migrated.services), len(legacy.services))
        self.assertEqual(len(migrated.bookings), len(legacy.bookings))
        self.assertEqual(len(migrated.auth), len(legacy.auth))

        # Chạy migrate lần 2 khi DB đã có dữ liệu -> không chạy lại
        second_msgs = migrate_json_to_sqlite(json_dir)
        self.assertEqual(second_msgs, [])

    def test_multi_session_context_isolation(self):
        """ContextVar phân tách quyền giữa các phiên đồng thời (Admin / Lễ tân / Chưa login)."""
        h = self.hotel
        h.logout()
        self.assertIsNone(h.current_user)

        admin = h.authenticate("admin", "admin123")
        staff = h.authenticate("letan", "letan123")
        with self.assertRaises(AuthenticationError):
            h.authenticate("admin", "sai")
        # authenticate() không làm thay đổi phiên toàn cục
        self.assertIsNone(h.current_user)

        with h.as_user(staff):
            self.assertEqual(h.current_user.username, "letan")
            with self.assertRaises(PermissionDeniedError):
                h.add_room(RoomFactory.create("standard", "R099", "999", 500_000))
            with h.as_user(admin):
                self.assertEqual(h.current_user.username, "admin")
                h.add_room(RoomFactory.create("standard", "R099", "999", 500_000))
            # Thoát khối lồng nhau tự phục hồi về Lễ tân
            self.assertEqual(h.current_user.username, "letan")
            with self.assertRaises(PermissionDeniedError):
                h.export_csv("rooms")

        # Thoát as_user trả lại trạng thái chưa đăng nhập
        self.assertIsNone(h.current_user)
        with h.as_user(None):
            with self.assertRaises(PermissionDeniedError):
                h.delete_room("R099")

    def test_cleaning_workflow_and_permissions(self):
        """Check-out -> CLEANING -> chặn check-in -> Lễ tân xác nhận dọn -> AVAILABLE."""
        self.add_basic_data()
        h = self.hotel
        h.create_booking("B001", "G001", "R001", self.d(0), self.d(1))
        h.check_in("B001")
        h.check_out("B001")
        self.assertEqual(h.rooms.get("R001").status, RoomStatus.CLEANING)

        # Đặt lượt kế tiếp đúng ngày trả phòng (vẫn đặt trước được dù đang dọn)
        h.create_booking("B002", "G002", "R001", self.d(1), self.d(2))
        self.today = self.d(1)
        with self.assertRaises(BusinessRuleError):
            h.check_in("B002")  # Chặn nhận phòng khi đang dọn dẹp

        # Lễ tân có quyền xác nhận đã dọn xong
        with h.as_user("letan"):
            room = h.mark_room_cleaned("R001")
            self.assertEqual(room.status, RoomStatus.AVAILABLE)
            h.check_in("B002")
            self.assertEqual(h.rooms.get("R001").status, RoomStatus.OCCUPIED)

        # Gọi mark_room_cleaned cho phòng không ở trạng thái Đang dọn dẹp -> lỗi
        with self.assertRaises(BusinessRuleError):
            h.mark_room_cleaned("R001")

    def test_room_factory_create_and_ui_helpers(self):
        """Kiểm tra RoomFactory.create, quote_breakdown, room_board_snapshot, guest & dashboard."""
        std = RoomFactory.create("Standard", "R101", "501", 600_000, basic_service="Wifi, Trà")
        dlx = RoomFactory.create("deluxe", "R102", "502", 1_200_000, extra_service_fee=200_000)
        suite = RoomFactory.create("SUITE", "R103", "503", 2_500_000,
                                   extra_service_fee=300_000, butler_fee=500_000)
        self.assertEqual((std.ROOM_TYPE, dlx.ROOM_TYPE, suite.ROOM_TYPE),
                         ("standard", "deluxe", "suite"))
        with self.assertRaises(ValidationError):
            RoomFactory.create("penthouse", "R104", "504", 5_000_000)

        self.add_basic_data()
        h = self.hotel
        # R001: đã nhận (occupied), R002: đặt trước hôm nay (reserved),
        # R003: trả hôm nay -> cleaning, R004: bảo trì (maintenance)
        h.add_room(std)  # R101: available
        h.create_booking("B001", "G001", "R001", self.d(0), self.d(2))
        h.check_in("B001")
        h.create_booking("B002", "G002", "R002", self.d(0), self.d(3))
        h.create_booking("B003", "G001", "R003", self.d(0), self.d(1))
        h.check_in("B003")
        h.check_out("B003")

        board = {item["room"].room_id: item for item in h.bookings.room_board_snapshot()}
        self.assertEqual(board["R001"]["display_status"], "occupied")
        self.assertEqual(board["R002"]["display_status"], "reserved")
        self.assertEqual(board["R003"]["display_status"], "cleaning")
        self.assertEqual(board["R004"]["display_status"], "maintenance")
        self.assertEqual(board["R101"]["display_status"], "available")

        quote = h.bookings.quote_breakdown(suite, "G001", self.d(1), self.d(4))
        self.assertEqual(quote["nights"], 3)
        self.assertEqual(quote["room_cost"], 8_900_000)
        self.assertEqual(quote["discount_rate"], 0.05)

        summary = h.bookings.guest_summary("G001")
        self.assertEqual(summary["completed_stays"], 1)
        self.assertFalse(summary["is_loyal"])
        self.assertGreater(summary["total_spent"], 0)

        dash = h.reports.dashboard_summary(days=7)
        self.assertEqual(len(dash["revenue_daily"]), 7)
        self.assertEqual(dash["occupancy"]["cleaning"], 1)
        self.assertEqual([b.booking_id for b in dash["check_ins_today"]], ["B002"])

    def test_export_invoice_pdf_unicode(self):
        """Xuất hóa đơn PDF hỗ trợ font Unicode tiếng Việt và đầy đủ phụ phí."""
        self.add_basic_data()
        h = self.hotel
        h.create_booking("B001", "G001", "R002", self.d(0), self.d(2))
        h.check_in("B001")
        h.add_service_to_booking("B001", "S001", 2)
        self.today = self.d(2)
        h.check_out("B001")

        _, pdf_path = h.export_invoice_pdf("B001")
        self.assertTrue(pdf_path.is_file())
        self.assertEqual(pdf_path.suffix, ".pdf")
        raw = pdf_path.read_bytes()
        self.assertTrue(raw.startswith(b"%PDF-"))
        self.assertGreater(len(raw), 1000)

        h.create_booking("B002", "G002", "R001", self.d(3), self.d(4))
        h.cancel_booking("B002")
        with self.assertRaises(BusinessRuleError):
            h.export_invoice_pdf("B002")

    def test_format_utils_decoupled_from_cli(self):
        """hotel.utils.format_utils không kéo theo colorama hay tabulate."""
        import importlib
        for mod in ("hotel.utils.format_utils", "colorama", "tabulate"):
            sys.modules.pop(mod, None)
        importlib.import_module("hotel.utils.format_utils")
        self.assertNotIn("colorama", sys.modules)
        self.assertNotIn("tabulate", sys.modules)


if __name__ == "__main__":
    unittest.main()
