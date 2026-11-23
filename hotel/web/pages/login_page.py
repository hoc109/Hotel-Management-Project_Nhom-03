"""Trang đăng nhập hệ thống (``/login``)."""

from fastapi.responses import RedirectResponse
from nicegui import app, ui

from hotel.utils.exceptions import AuthenticationError
from hotel.web.auth_guard import get_session_user, is_safe_redirect, set_session_user
from hotel.web.layout import apply_brand_theme
from hotel.web.state import get_state


@ui.page("/login")
def login_page(redirect_to: str = "/") -> RedirectResponse | None:
    """Hiển thị form đăng nhập hoặc chuyển hướng nếu trình duyệt đã có phiên."""
    target = is_safe_redirect(redirect_to)
    if get_session_user() is not None:
        return RedirectResponse(target)

    ui.page_title("Đăng nhập · Python Hotel")
    dark = apply_brand_theme()

    with ui.column().classes(
        "min-h-screen w-full items-center justify-center "
        "bg-gradient-to-br from-slate-100 via-blue-50 to-slate-200 "
        "dark:from-slate-950 dark:via-slate-900 dark:to-slate-950 p-4"
    ):
        theme_btn = ui.button(
            icon="light_mode" if dark.value else "dark_mode",
        ).props("flat round").classes("fixed top-4 right-4").tooltip("Chuyển chế độ Sáng / Tối")

        def _toggle_theme() -> None:
            dark.toggle()
            app.storage.user["dark_mode"] = bool(dark.value)
            theme_btn.props(f"icon={'light_mode' if dark.value else 'dark_mode'}")

        theme_btn.on_click(_toggle_theme)

        with ui.card().classes("w-full max-w-md p-6 md:p-8 shadow-xl rounded-2xl"):
            with ui.column().classes("w-full items-center gap-1 mb-4"):
                with ui.row().classes(
                    "w-14 h-14 rounded-2xl bg-blue-600 text-white items-center justify-center mb-2 shadow"
                ):
                    ui.icon("hotel", size="32px")
                ui.label("Python Hotel").classes("text-2xl font-bold tracking-tight")
                ui.label("Đăng nhập Hệ thống Quản lý Khách sạn").classes(
                    "text-sm text-slate-500 dark:text-slate-400"
                )

            username_input = (
                ui.input("Tên đăng nhập", placeholder="Nhập tên đăng nhập")
                .props("autofocus outlined clearable")
                .classes("w-full")
            )
            password_input = (
                ui.input(
                    "Mật khẩu",
                    placeholder="Nhập mật khẩu",
                    password=True,
                    password_toggle_button=True,
                )
                .props("outlined")
                .classes("w-full mt-2")
            )

            def _submit() -> None:
                username = (username_input.value or "").strip()
                password = password_input.value or ""
                if not username or not password:
                    ui.notify("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.",
                              type="warning", position="top-right")
                    return
                try:
                    user = get_state().hotel.authenticate(username, password)
                except AuthenticationError as exc:
                    ui.notify(str(exc), type="negative", position="top-right")
                    return
                set_session_user(user)
                ui.notify(f"Xin chào {user.full_name} ({user.role.label})!",
                          type="positive", position="top-right")
                ui.navigate.to(target)

            username_input.on("keydown.enter", _submit)
            password_input.on("keydown.enter", _submit)

            ui.button("Đăng nhập", icon="login", on_click=_submit).props(
                "color=primary unelevated size=lg"
            ).classes("w-full mt-4 rounded-xl font-semibold")

            ui.separator().classes("my-4")
            with ui.column().classes("w-full gap-1 text-xs text-slate-500 dark:text-slate-400"):
                ui.label("Tài khoản demo mặc định:").classes("font-semibold")
                ui.label("• Quản trị viên: admin / admin123")
                ui.label("• Lễ tân: letan / letan123")
    return None
