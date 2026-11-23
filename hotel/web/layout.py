"""Khung giao diện tổng thể (App Shell): Topbar, Sidebar phân quyền và Theme Sáng/Tối."""

import contextlib
from dataclasses import dataclass

from nicegui import app, ui

from hotel.models.enums import Permission, Role
from hotel.models.user import User
from hotel.utils.format_utils import format_date
from hotel.web.auth_guard import clear_session_user
from hotel.web.state import get_state


@dataclass(frozen=True)
class _NavItem:
    path: str
    label: str
    icon: str
    badge: str | None = None


def apply_brand_theme() -> ui.dark_mode:
    """Áp dụng bảng màu thống nhất và khôi phục chế độ Sáng/Tối của trình duyệt."""
    ui.colors(
        primary="#2563EB",
        secondary="#0F172A",
        accent="#0EA5E9",
        positive="#10B981",
        negative="#F43F5E",
        warning="#F59E0B",
        info="#0EA5E9",
    )
    return ui.dark_mode(bool(app.storage.user.get("dark_mode", False)))


def _nav_groups(user: User) -> list[tuple[str, list[_NavItem]]]:
    room_badge = None if user.has_permission(Permission.MANAGE_ROOMS) else "Chỉ xem"
    service_badge = None if user.has_permission(Permission.MANAGE_SERVICES) else "Chỉ xem"
    account_badge = "Admin" if user.has_permission(Permission.MANAGE_USERS) else None
    return [
        ("Tổng quan", [
            _NavItem("/", "Dashboard", "dashboard"),
            _NavItem("/rooms-grid", "Sơ đồ phòng", "grid_view"),
        ]),
        ("Vận hành", [
            _NavItem("/bookings", "Đặt phòng & Lưu trú", "calendar_month"),
            _NavItem("/invoices", "Hóa đơn & Thanh toán", "receipt_long"),
        ]),
        ("Danh mục", [
            _NavItem("/rooms", "Phòng", "meeting_room", badge=room_badge),
            _NavItem("/guests", "Khách hàng", "groups"),
            _NavItem("/services", "Dịch vụ", "room_service", badge=service_badge),
        ]),
        ("Hệ thống", [
            _NavItem("/accounts", "Tài khoản", "manage_accounts", badge=account_badge),
        ]),
    ]


@contextlib.contextmanager
def render_layout(title: str, active_path: str, user: User, *, subtitle: str | None = None):
    """Dựng Topbar + Sidebar theo quyền người dùng và mở vùng nội dung trang."""
    state = get_state()
    ui.page_title(f"{title} · Python Hotel")
    dark = apply_brand_theme()

    def _logout() -> None:
        clear_session_user()
        ui.notify("Đã đăng xuất khỏi hệ thống.", type="info", position="top-right")
        ui.navigate.to("/login")

    with ui.left_drawer(value=True).classes(
        "bg-slate-50 dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 px-3 py-4"
    ).props("width=260") as drawer:
        with ui.column().classes("w-full gap-1"):
            for group_name, items in _nav_groups(user):
                ui.label(group_name).classes(
                    "text-[11px] font-semibold uppercase tracking-wider "
                    "text-slate-400 dark:text-slate-500 px-3 pt-3 pb-1"
                )
                for item in items:
                    is_active = active_path == item.path
                    row_cls = (
                        "w-full items-center justify-between px-3 py-2.5 rounded-lg cursor-pointer "
                        "transition-colors "
                        + (
                            "bg-blue-600 text-white shadow-sm font-semibold"
                            if is_active
                            else "text-slate-700 dark:text-slate-200 hover:bg-slate-200/70 "
                                 "dark:hover:bg-slate-800"
                        )
                    )
                    with ui.row().classes(row_cls).on(
                        "click", lambda p=item.path: ui.navigate.to(p)
                    ):
                        with ui.row().classes("items-center gap-3"):
                            ui.icon(item.icon, size="20px")
                            ui.label(item.label).classes("text-sm")
                        if item.badge:
                            badge_color = (
                                "bg-white/20 text-white"
                                if is_active
                                else "bg-slate-200 text-slate-600 dark:bg-slate-700 dark:text-slate-300"
                            )
                            ui.label(item.badge).classes(
                                f"text-[10px] font-medium px-2 py-0.5 rounded-full {badge_color}"
                            )

    with ui.header(elevated=False).classes(
        "bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 "
        "border-b border-slate-200 dark:border-slate-800 px-4 h-16 items-center justify-between"
    ):
        with ui.row().classes("items-center gap-3"):
            ui.button(icon="menu", on_click=drawer.toggle).props("flat round dense")
            with ui.row().classes("items-center gap-2 cursor-pointer").on(
                "click", lambda: ui.navigate.to("/")
            ):
                ui.icon("hotel", size="26px").classes("text-blue-600")
                ui.label("Python Hotel").classes("text-lg font-bold tracking-tight")
            with ui.row().classes(
                "hidden sm:flex items-center gap-1.5 ml-3 px-2.5 py-1 rounded-full "
                "bg-slate-100 dark:bg-slate-800 text-xs text-slate-600 dark:text-slate-300"
            ):
                ui.icon("event", size="15px").classes("text-blue-500")
                ui.label(f"Hôm nay: {format_date(state.hotel.today())}")

        with ui.row().classes("items-center gap-2"):
            theme_btn = ui.button(
                icon="light_mode" if dark.value else "dark_mode",
            ).props("flat round dense").tooltip("Chuyển chế độ Sáng / Tối")

            def _toggle_theme() -> None:
                dark.toggle()
                app.storage.user["dark_mode"] = bool(dark.value)
                theme_btn.props(f"icon={'light_mode' if dark.value else 'dark_mode'}")

            theme_btn.on_click(_toggle_theme)

            role_cls = (
                "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/60 dark:text-indigo-200"
                if user.role == Role.ADMIN
                else "bg-teal-100 text-teal-700 dark:bg-teal-900/60 dark:text-teal-200"
            )
            with ui.button().props("flat no-caps dense").classes(
                "px-2.5 py-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
            ):
                with ui.row().classes("items-center gap-2"):
                    ui.icon("account_circle", size="22px").classes("text-blue-600")
                    ui.label(user.full_name).classes("text-sm font-medium hidden md:block")
                    ui.label(user.role.label).classes(
                        f"text-xs font-semibold px-2 py-0.5 rounded-full {role_cls}"
                    )
                    ui.icon("arrow_drop_down", size="18px")
                with ui.menu().props("auto-close"):
                    ui.menu_item(
                        "Tài khoản & Đổi mật khẩu",
                        on_click=lambda: ui.navigate.to("/accounts"),
                    )
                    ui.separator()
                    ui.menu_item("Đăng xuất", on_click=_logout).classes("text-rose-600")

    with ui.column().classes("w-full max-w-[1400px] mx-auto p-4 md:p-6 gap-5"):
        with ui.column().classes("w-full gap-0.5"):
            ui.label(title).classes("text-2xl font-bold tracking-tight")
            if subtitle:
                ui.label(subtitle).classes("text-sm text-slate-500 dark:text-slate-400")
        yield
