"""Kiểm thử Phase 2: cấu hình web_app, EventBus, storage_secret, route, Auth Guard & run_action."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tests.helpers  # noqa: F401 - thiết lập sys.path
from nicegui import app

import web_app
from hotel.managers.hotel_manager import HotelManager
from hotel.models.enums import Permission
from hotel.models.room import RoomFactory
from hotel.web.auth_guard import (clear_session_user, get_session_user, is_safe_redirect,
                                  require_login, set_session_user, user_can)
from hotel.web.pages import register_pages
from hotel.web.state import (EventBus, HotelWebState, get_storage_secret, run_action,
                             set_state)


class _FakeStorage:
    """Giả lập ``app.storage`` trong unit test ngoài vòng đời server NiceGUI."""

    def __init__(self) -> None:
        self.user: dict = {}


class Phase2WebTests(unittest.TestCase):

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def _setup_state(self) -> HotelManager:
        hotel = HotelManager(
            data_dir=self.base / "data",
            invoice_dir=self.base / "inv",
            export_dir=self.base / "exp",
            backend="sqlite",
        )
        hotel.load(seed_if_empty=True)
        set_state(HotelWebState(hotel))
        self.addCleanup(set_state, None)
        return hotel

    def test_parse_args_defaults_and_flags(self):
        default_args = web_app.parse_args([])
        self.assertEqual(default_args.host, "127.0.0.1")
        self.assertEqual(default_args.port, 8080)
        self.assertFalse(default_args.native)
        self.assertFalse(default_args.no_browser)

        custom = web_app.parse_args(["--native", "--port", "9000", "--no-browser"])
        self.assertTrue(custom.native)
        self.assertEqual(custom.port, 9000)
        self.assertTrue(custom.no_browser)

    def test_event_bus_subscribe_emit_and_dead_listener(self):
        bus = EventBus()
        seen: list[str] = []
        unsub_rooms = bus.subscribe("rooms", lambda: seen.append("rooms"))
        bus.subscribe("all", lambda: seen.append("all"))

        def broken_listener() -> None:
            raise RuntimeError("client disconnected")

        bus.subscribe("rooms", broken_listener)

        bus.emit("rooms")
        self.assertEqual(seen, ["rooms", "all"])
        # Listener lỗi đã được tự gỡ ở lần emit tiếp theo
        seen.clear()
        bus.emit("rooms")
        self.assertEqual(seen, ["rooms", "all"])

        unsub_rooms()
        seen.clear()
        bus.emit("rooms")
        self.assertEqual(seen, ["all"])

    def test_get_storage_secret_persists(self):
        data_dir = self.base / "data"
        first = get_storage_secret(data_dir)
        second = get_storage_secret(data_dir)
        self.assertEqual(first, second)
        self.assertGreaterEqual(len(first), 32)
        self.assertTrue((data_dir / ".web_secret").is_file())

    def test_safe_redirect_blocks_open_redirect(self):
        self.assertEqual(is_safe_redirect("/accounts"), "/accounts")
        self.assertEqual(is_safe_redirect("/rooms-grid"), "/rooms-grid")
        self.assertEqual(is_safe_redirect("//evil.com"), "/")
        self.assertEqual(is_safe_redirect("https://evil.com"), "/")
        self.assertEqual(is_safe_redirect(""), "/")
        self.assertEqual(is_safe_redirect(None), "/")

    def test_routes_registered(self):
        self._setup_state()
        register_pages()

        route_paths = {getattr(route, "path", None) for route in app.routes}
        expected = {"/login", "/", "/rooms-grid", "/bookings", "/rooms",
                    "/guests", "/services", "/invoices", "/accounts"}
        self.assertTrue(expected.issubset(route_paths),
                        f"Thiếu route: {expected - route_paths}")

    def test_auth_guard_and_run_action_isolation(self):
        hotel = self._setup_state()
        fake_storage = _FakeStorage()

        with patch("hotel.web.auth_guard.app.storage", fake_storage), \
                patch("hotel.web.state.app.storage", fake_storage), \
                patch("hotel.web.state.ui.notify") as mock_notify:
            # 1. Chưa đăng nhập -> chuyển hướng về /login kèm redirect_to
            user, redirect = require_login("/accounts")
            self.assertIsNone(user)
            self.assertIsNotNone(redirect)
            self.assertEqual(redirect.status_code, 307)
            self.assertEqual(redirect.headers["location"], "/login?redirect_to=%2Faccounts")

            # 2. Đăng nhập Lễ tân -> bị chặn MANAGE_ROOMS khi gọi run_action
            staff = hotel.authenticate("letan", "letan123")
            set_session_user(staff)
            self.assertEqual(get_session_user().username, "letan")
            self.assertFalse(user_can(Permission.MANAGE_ROOMS))
            self.assertTrue(user_can(Permission.MANAGE_BOOKINGS))

            ok, res = run_action(
                lambda: hotel.add_room(RoomFactory.create("standard", "R901", "901", 500_000)),
            )
            self.assertFalse(ok)
            self.assertIsNone(res)
            self.assertEqual(mock_notify.call_args.kwargs["type"], "negative")

            # 3. Chuyển sang Admin -> thao tác thành công và phát sự kiện
            seen_topics: list[str] = []
            from hotel.web.state import get_state
            get_state().events.subscribe("rooms", lambda: seen_topics.append("rooms"))

            admin = hotel.authenticate("admin", "admin123")
            set_session_user(admin)
            self.assertTrue(user_can(Permission.MANAGE_ROOMS))

            ok, created = run_action(
                lambda: hotel.add_room(RoomFactory.create("standard", "R901", "901", 500_000)),
                notify_success="Đã thêm phòng 901",
                topic="rooms",
            )
            self.assertTrue(ok)
            self.assertEqual(created.room_id, "R901")
            self.assertEqual(seen_topics, ["rooms"])

            # 4. Đăng xuất giữ nguyên tùy chọn dark_mode
            fake_storage.user["dark_mode"] = True
            clear_session_user()
            self.assertIsNone(get_session_user())
            self.assertTrue(fake_storage.user["dark_mode"])


if __name__ == "__main__":
    unittest.main()
