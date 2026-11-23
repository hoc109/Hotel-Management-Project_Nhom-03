"""Thẻ phòng (Room Card) hiển thị trực quan trên Sơ đồ phòng."""

from collections.abc import Callable

from nicegui import ui

from hotel.utils.format_utils import format_date, format_money

ROOM_STATUS_META: dict[str, dict[str, str]] = {
    "available": {
        "label": "Trống",
        "icon": "check_circle",
        "border": "border-l-4 border-emerald-500",
        "badge": "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300",
    },
    "occupied": {
        "label": "Đang ở",
        "icon": "person",
        "border": "border-l-4 border-rose-500",
        "badge": "bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300",
    },
    "reserved": {
        "label": "Đã đặt trước",
        "icon": "bookmark_added",
        "border": "border-l-4 border-sky-500",
        "badge": "bg-sky-100 text-sky-800 dark:bg-sky-950/70 dark:text-sky-300",
    },
    "cleaning": {
        "label": "Đang dọn dẹp",
        "icon": "cleaning_services",
        "border": "border-l-4 border-amber-500",
        "badge": "bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300",
    },
    "maintenance": {
        "label": "Bảo trì",
        "icon": "build",
        "border": "border-l-4 border-slate-400",
        "badge": "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
    },
}


def render_room_card(
    item: dict,
    on_click: Callable[[dict], None],
    *,
    estimate_nights: int | None = None,
) -> None:
    """Vẽ một thẻ phòng trong Sơ đồ phòng; bấm vào để mở thao tác nhanh."""
    room = item["room"]
    d_status = item["display_status"]
    meta = ROOM_STATUS_META.get(d_status, ROOM_STATUS_META["available"])
    booking = item.get("active_booking") or item.get("next_booking")
    guest_name = item.get("guest_name", "")
    service_total = float(item.get("service_total", 0.0) or 0.0)

    with ui.card().classes(
        f"w-full p-4 rounded-xl cursor-pointer transition-all hover:shadow-md hover:-translate-y-0.5 "
        f"{meta['border']}"
    ).on("click", lambda _, data=item: on_click(data)):
        with ui.row().classes("w-full items-start justify-between gap-2"):
            with ui.column().classes("gap-0"):
                ui.label(f"Phòng {room.room_number}").classes("text-xl font-extrabold tracking-tight")
                ui.label(f"{room.room_id} · {room.get_room_type()}").classes(
                    "text-xs text-slate-500 dark:text-slate-400"
                )
            with ui.row().classes(
                f"items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold {meta['badge']}"
            ):
                ui.icon(meta["icon"], size="14px")
                ui.label(item["display_label"])

        ui.label(f"{format_money(room.price_per_night)} / đêm").classes(
            "text-sm font-bold text-slate-700 dark:text-slate-200 mt-2"
        )
        ui.label(room.get_extra_info()).classes(
            "text-xs text-slate-500 dark:text-slate-400 truncate w-full"
        )

        ui.separator().classes("my-2.5")

        if item.get("active_booking") is not None and booking is not None:
            with ui.column().classes("w-full gap-0.5 text-xs"):
                ui.label(f"Khách: {guest_name}").classes("font-semibold truncate w-full")
                ui.label(
                    f"{format_date(booking.check_in)} → {format_date(booking.check_out)} "
                    f"({booking.nights} đêm) · {booking.booking_id}"
                ).classes("text-slate-500 dark:text-slate-400")
                if d_status == "occupied" and service_total > 0:
                    ui.label(f"Dịch vụ phát sinh: {format_money(service_total)}").classes(
                        "text-rose-600 dark:text-rose-400 font-medium"
                    )
        elif booking is not None:
            ui.label(
                f"Lịch kế tiếp: {format_date(booking.check_in)} ({guest_name})"
            ).classes("text-xs text-sky-700 dark:text-sky-300 truncate w-full")
        else:
            ui.label("Sẵn sàng nhận khách" if d_status == "available" else "Không có khách lưu trú").classes(
                "text-xs text-slate-400 italic"
            )

        if estimate_nights is not None:
            est_cost = room.calculate_cost(estimate_nights)
            with ui.row().classes(
                "w-full items-center justify-between mt-2 px-2.5 py-1.5 rounded-lg "
                "bg-emerald-50 dark:bg-emerald-950/50 text-emerald-800 dark:text-emerald-300 text-xs font-bold"
            ):
                ui.label(f"Dự tính ({estimate_nights} đêm)")
                ui.label(format_money(est_cost))
