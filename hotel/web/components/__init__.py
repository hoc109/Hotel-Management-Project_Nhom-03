"""Các thành phần giao diện NiceGUI tái sử dụng."""

from hotel.web.components.booking_dialog import (
    create_date_input,
    open_add_service_dialog,
    open_booking_detail_dialog,
    open_booking_dialog,
)
from hotel.web.components.confirm_dialog import open_confirm_dialog
from hotel.web.components.invoice_dialog import open_invoice_dialog
from hotel.web.components.kpi_card import ACCENT_STYLES, render_kpi_card
from hotel.web.components.room_card import ROOM_STATUS_META, render_room_card

__all__ = [
    "ACCENT_STYLES",
    "ROOM_STATUS_META",
    "create_date_input",
    "open_add_service_dialog",
    "open_booking_detail_dialog",
    "open_booking_dialog",
    "open_confirm_dialog",
    "open_invoice_dialog",
    "render_kpi_card",
    "render_room_card",
]
