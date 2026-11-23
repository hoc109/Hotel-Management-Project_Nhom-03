"""Hộp thoại xác nhận dùng chung cho các thao tác quan trọng (xóa, hủy, trả phòng...)."""

from collections.abc import Callable

from nicegui import ui


def open_confirm_dialog(
    title: str,
    message: str,
    on_confirm: Callable[[], None],
    *,
    confirm_label: str = "Xác nhận",
    cancel_label: str = "Hủy",
    confirm_color: str = "negative",
) -> ui.dialog:
    """Mở hộp thoại xác nhận; đóng tự động sau khi người dùng chọn."""
    with ui.dialog() as dialog, ui.card().classes("min-w-[340px] max-w-md"):
        with ui.row().classes("items-center gap-2"):
            ui.icon("warning_amber").classes(
                "text-2xl text-amber-500" if confirm_color == "negative" else "text-2xl text-primary"
            )
            ui.label(title).classes("text-lg font-bold")
        ui.label(message).classes("text-sm text-slate-600 dark:text-slate-300 mt-1")
        with ui.row().classes("w-full justify-end gap-2 mt-4"):
            ui.button(cancel_label, on_click=dialog.close).props("flat color=grey")

            def _accept() -> None:
                dialog.close()
                on_confirm()

            ui.button(confirm_label, on_click=_accept).props(f"color={confirm_color} unelevated")
    dialog.open()
    return dialog
