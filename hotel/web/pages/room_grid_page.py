"""Màn hình Sơ đồ phòng trực quan + Lọc phòng trống theo khoảng ngày (``/rooms-grid``)."""

from datetime import date, timedelta

from fastapi.responses import RedirectResponse
from nicegui import ui

from hotel.models.booking import Booking
from hotel.models.enums import Permission
from hotel.models.room import RoomFactory
from hotel.models.user import User
from hotel.utils.exceptions import ValidationError
from hotel.utils.format_utils import format_date, format_money
from hotel.utils.text_utils import fuzzy_contains
from hotel.utils.validators import parse_date
from hotel.web.auth_guard import require_login
from hotel.web.components import (
    ROOM_STATUS_META,
    create_date_input,
    open_add_service_dialog,
    open_booking_dialog,
    open_confirm_dialog,
    open_invoice_dialog,
    render_room_card,
)
from hotel.web.layout import render_layout
from hotel.web.state import get_state, run_action


def filter_room_board(
    board: list[dict],
    *,
    status_filter: str = "all",
    type_filter: str = "all",
    search_text: str = "",
    available_ids: set[str] | None = None,
) -> list[dict]:
    """Lọc danh sách thẻ phòng theo trạng thái, loại phòng, từ khóa và tập phòng trống."""
    keyword = search_text.strip()
    result = []
    for item in board:
        room = item["room"]
        if status_filter != "all" and item["display_status"] != status_filter:
            continue
        if type_filter != "all" and room.ROOM_TYPE != type_filter:
            continue
        if available_ids is not None and room.room_id not in available_ids:
            continue
        if keyword and not (
            fuzzy_contains(room.room_number, keyword)
            or fuzzy_contains(room.room_id, keyword)
            or fuzzy_contains(item.get("guest_name", ""), keyword)
        ):
            continue
        result.append(item)
    return result


@ui.page("/rooms-grid")
def room_grid_page() -> RedirectResponse | None:
    """Sơ đồ phòng dạng lưới thẻ đổi màu theo trạng thái, bấm để thao tác nhanh."""
    user, redirect = require_login("/rooms-grid")
    if redirect is not None or user is None:
        return redirect

    state = get_state()
    hotel = state.hotel
    today = hotel.today()

    filters: dict = {
        "status": "all",
        "type": "all",
        "search": "",
        "date_active": False,
        "check_in": today,
        "check_out": today + timedelta(days=1),
    }

    def _open_room_actions(item: dict) -> None:
        """Mở Dialog thao tác nhanh phù hợp trạng thái phòng và quyền hạn."""
        room_id = item["room"].room_id
        latest = next((x for x in hotel.bookings.room_board_snapshot() if x["room"].room_id == room_id), item)
        room = latest["room"]
        d_status = latest["display_status"]
        active_booking = latest.get("active_booking")
        next_booking = latest.get("next_booking")
        meta = ROOM_STATUS_META.get(d_status, ROOM_STATUS_META["available"])
        now_today = hotel.today()

        def _default_dates() -> tuple[date | None, date | None]:
            if filters["date_active"]:
                return filters["check_in"], filters["check_out"]
            return None, None

        with ui.dialog() as dlg, ui.card().classes("w-full max-w-md p-5"):
            with ui.row().classes("w-full items-start justify-between gap-2"):
                with ui.column().classes("gap-0.5"):
                    ui.label(f"Phòng {room.room_number} ({room.room_id})").classes("text-xl font-bold")
                    ui.label(
                        f"{room.get_room_type()} · {format_money(room.price_per_night)}/đêm"
                    ).classes("text-sm text-slate-500 dark:text-slate-400")
                with ui.row().classes(
                    f"items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold {meta['badge']}"
                ):
                    ui.icon(meta["icon"], size="14px")
                    ui.label(latest["display_label"])

            ui.label(room.get_extra_info()).classes("text-xs text-slate-500 mt-1")
            ui.separator().classes("my-3")

            shown_booking = active_booking or next_booking
            if shown_booking is not None:
                guest = hotel.guests.find(shown_booking.guest_id)
                title_line = (
                    "Lưu trú hiện tại" if d_status == "occupied"
                    else ("Đặt phòng hôm nay" if d_status == "reserved" else "Lịch đặt sắp tới")
                )
                with ui.column().classes(
                    "w-full gap-1 p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70 text-sm mb-3"
                ):
                    ui.label(f"{title_line} · {shown_booking.booking_id}").classes(
                        "text-xs font-bold uppercase text-blue-600 dark:text-blue-400"
                    )
                    ui.label(
                        f"Khách: {guest.full_name if guest else shown_booking.guest_id} "
                        f"({guest.phone if guest else '-'})"
                    ).classes("font-medium")
                    ui.label(
                        f"Thời gian: {format_date(shown_booking.check_in)} → "
                        f"{format_date(shown_booking.check_out)} ({shown_booking.nights} đêm)"
                    ).classes("text-xs text-slate-600 dark:text-slate-300")
                    if d_status == "occupied":
                        ui.label(
                            f"Tạm tính hiện tại: {format_money(shown_booking.amount_due)}"
                        ).classes("text-xs font-bold text-rose-600 dark:text-rose-400")
            else:
                ui.label("Hiện không có lượt lưu trú nào gắn với phòng này.").classes(
                    "text-sm text-slate-500 italic mb-3"
                )

            def _toggle_maintenance(target_status: str, label: str) -> None:
                upcoming = hotel.bookings.active_for_room(room.room_id)
                warn = (
                    f" Lưu ý: phòng vẫn còn {len(upcoming)} đặt phòng sắp tới."
                    if target_status == "maintenance" and upcoming
                    else ""
                )
                open_confirm_dialog(
                    label,
                    f"Chuyển Phòng {room.room_number} sang trạng thái '{'Bảo trì' if target_status == 'maintenance' else 'Trống'}'?{warn}",
                    lambda: _apply_status(target_status),
                    confirm_label=label,
                    confirm_color="warning" if target_status == "maintenance" else "positive",
                )

            def _apply_status(target_status: str) -> None:
                ok, res = run_action(
                    lambda: hotel.update_room(room.room_id, status=target_status),
                    user=user,
                    notify_success=f"Đã cập nhật trạng thái Phòng {room.room_number}.",
                    topic=("rooms", "bookings"),
                )
                if ok and res is not None:
                    _, warnings = res
                    for w in warnings:
                        ui.notify(w, type="warning", position="top-right")
                    dlg.close()

            with ui.column().classes("w-full gap-2"):
                if d_status == "available":
                    ci_def, co_def = _default_dates()
                    ui.button(
                        "Đặt phòng nhanh",
                        icon="event_available",
                        on_click=lambda: (
                            dlg.close(),
                            open_booking_dialog(
                                user,
                                default_room_id=room.room_id,
                                default_check_in=ci_def,
                                default_check_out=co_def,
                            ),
                        ),
                    ).props("color=primary unelevated").classes("w-full")
                    if user.has_permission(Permission.MANAGE_ROOMS):
                        ui.button(
                            "Chuyển sang Bảo trì",
                            icon="build",
                            on_click=lambda: _toggle_maintenance("maintenance", "Chuyển bảo trì"),
                        ).props("outline color=warning").classes("w-full")

                elif d_status == "reserved" and active_booking is not None:
                    def _do_checkin() -> None:
                        ok, _ = run_action(
                            lambda: hotel.check_in(active_booking.booking_id),
                            user=user,
                            notify_success=f"Nhận phòng {room.room_number} thành công.",
                            topic=("bookings", "rooms"),
                        )
                        if ok:
                            dlg.close()

                    ui.button(
                        "Nhận phòng (Check-in)",
                        icon="login",
                        on_click=_do_checkin,
                    ).props("color=positive unelevated").classes("w-full")
                    ui.button(
                        "Sửa đặt phòng",
                        icon="edit_calendar",
                        on_click=lambda: (dlg.close(), open_booking_dialog(user, booking=active_booking)),
                    ).props("outline color=primary").classes("w-full")

                    def _confirm_cancel() -> None:
                        open_confirm_dialog(
                            "Hủy đặt phòng",
                            f"Bạn chắc chắn muốn hủy đặt phòng {active_booking.booking_id}?",
                            lambda: _do_cancel(),
                            confirm_label="Hủy đặt phòng",
                        )

                    def _do_cancel() -> None:
                        ok, _ = run_action(
                            lambda: hotel.cancel_booking(active_booking.booking_id),
                            user=user,
                            notify_success=f"Đã hủy đặt phòng {active_booking.booking_id}.",
                            topic=("bookings", "rooms"),
                        )
                        if ok:
                            dlg.close()

                    ui.button("Hủy đặt phòng", icon="cancel", on_click=_confirm_cancel).props(
                        "outline color=negative"
                    ).classes("w-full")

                elif d_status == "occupied" and active_booking is not None:
                    ui.button(
                        "Thêm dịch vụ phát sinh",
                        icon="room_service",
                        on_click=lambda: (dlg.close(), open_add_service_dialog(user, active_booking)),
                    ).props("color=primary unelevated").classes("w-full")
                    ui.button(
                        "Xem hóa đơn tạm tính",
                        icon="receipt_long",
                        on_click=lambda: (dlg.close(), open_invoice_dialog(user, active_booking.booking_id)),
                    ).props("outline color=secondary").classes("w-full")

                    def _confirm_checkout() -> None:
                        early = (
                            " Lưu ý: khách trả phòng sớm vẫn tính đủ số đêm đã đặt."
                            if now_today < active_booking.check_out
                            else ""
                        )
                        open_confirm_dialog(
                            "Xác nhận trả phòng",
                            f"Trả phòng {room.room_number} cho đặt phòng {active_booking.booking_id}?{early}",
                            lambda: _do_checkout(),
                            confirm_label="Trả phòng",
                            confirm_color="negative",
                        )

                    def _do_checkout() -> None:
                        ok, res = run_action(
                            lambda: hotel.check_out(active_booking.booking_id),
                            user=user,
                            notify_success=f"Đã trả phòng {room.room_number}. Phòng chuyển sang 'Đang dọn dẹp'.",
                            topic=("bookings", "rooms"),
                        )
                        if ok and res is not None:
                            dlg.close()
                            open_invoice_dialog(user, active_booking.booking_id)

                    ui.button(
                        "Trả phòng (Check-out)",
                        icon="logout",
                        on_click=_confirm_checkout,
                    ).props("color=negative unelevated").classes("w-full")

                elif d_status == "cleaning":
                    def _mark_cleaned() -> None:
                        ok, _ = run_action(
                            lambda: hotel.mark_room_cleaned(room.room_id),
                            user=user,
                            notify_success=f"Phòng {room.room_number} đã dọn xong → Trống.",
                            topic=("rooms", "bookings"),
                        )
                        if ok:
                            dlg.close()

                    ui.button(
                        "Xác nhận đã dọn xong → Trống",
                        icon="cleaning_services",
                        on_click=_mark_cleaned,
                    ).props("color=positive unelevated").classes("w-full")
                    ui.button(
                        "Đặt trước cho ngày khác",
                        icon="event_available",
                        on_click=lambda: (dlg.close(), open_booking_dialog(user, default_room_id=room.room_id)),
                    ).props("outline color=primary").classes("w-full")
                    if user.has_permission(Permission.MANAGE_ROOMS):
                        ui.button(
                            "Chuyển sang Bảo trì",
                            icon="build",
                            on_click=lambda: _toggle_maintenance("maintenance", "Chuyển bảo trì"),
                        ).props("outline color=warning").classes("w-full")

                elif d_status == "maintenance":
                    if user.has_permission(Permission.MANAGE_ROOMS):
                        ui.button(
                            "Mở lại kinh doanh → Trống",
                            icon="check_circle",
                            on_click=lambda: _toggle_maintenance("available", "Mở lại phòng"),
                        ).props("color=positive unelevated").classes("w-full")
                    else:
                        ui.label("Chỉ Quản trị viên mới có quyền mở lại phòng bảo trì.").classes(
                            "text-xs text-slate-500 italic"
                        )

                ui.button("Đóng", on_click=dlg.close).props("flat color=grey").classes("w-full mt-1")

        dlg.open()

    with render_layout(
        "Sơ đồ phòng",
        "/rooms-grid",
        user,
        subtitle="Theo dõi trạng thái trực tiếp, lọc phòng trống theo khoảng ngày và thao tác nhanh",
    ):
        # --- Hàng bộ lọc trạng thái (Chips có đếm)
        @ui.refreshable
        def _status_chips() -> None:
            board = hotel.bookings.room_board_snapshot()
            counts = {"all": len(board), "available": 0, "occupied": 0,
                      "reserved": 0, "cleaning": 0, "maintenance": 0}
            for item in board:
                counts[item["display_status"]] = counts.get(item["display_status"], 0) + 1

            chip_defs = [
                ("all", "Tất cả", "apps", "primary"),
                ("available", "Trống", "check_circle", "positive"),
                ("occupied", "Đang ở", "person", "negative"),
                ("reserved", "Đã đặt trước", "bookmark_added", "info"),
                ("cleaning", "Đang dọn dẹp", "cleaning_services", "warning"),
                ("maintenance", "Bảo trì", "build", "grey-7"),
            ]
            with ui.row().classes("w-full items-center justify-between flex-wrap gap-2"):
                with ui.row().classes("items-center flex-wrap gap-2"):
                    for key, label, icon, color in chip_defs:
                        selected = filters["status"] == key

                        def _pick(k: str = key) -> None:
                            filters["status"] = k
                            _status_chips.refresh()
                            _room_grid.refresh()

                        btn_props = (
                            f"color={color} unelevated rounded"
                            if selected
                            else f"color={color} outline rounded"
                        )
                        ui.button(
                            f"{label} ({counts.get(key, 0)})",
                            icon=icon,
                            on_click=_pick,
                        ).props(f"{btn_props} dense size=sm").classes("px-3")

                ui.button(
                    "Tạo đặt phòng",
                    icon="add",
                    on_click=lambda: open_booking_dialog(user),
                ).props("color=primary unelevated")

        _status_chips()

        # --- Thanh tìm kiếm + Lọc loại phòng + Mở rộng 1: Lọc phòng trống theo khoảng ngày
        with ui.card().classes("w-full p-4 rounded-xl"):
            with ui.element("div").classes(
                "grid grid-cols-1 md:grid-cols-12 gap-3 w-full items-end"
            ):
                search_in = ui.input(
                    "Tìm nhanh",
                    placeholder="Số phòng, mã phòng hoặc tên khách...",
                    on_change=lambda e: _set_search(e.value or ""),
                ).props("outlined dense clearable").classes("md:col-span-3")
                search_in.add_slot("prepend", '<q-icon name="search" />')

                type_opts = {"all": "Tất cả loại phòng",
                             **{k: RoomFactory.type_label(k) for k in RoomFactory.room_types()}}
                ui.select(
                    type_opts,
                    label="Loại phòng",
                    value="all",
                    on_change=lambda e: _set_type(e.value or "all"),
                ).props("outlined dense").classes("md:col-span-2")

                ci_in = create_date_input("Lọc trống từ (Check-in)", filters["check_in"])
                ci_in.classes("md:col-span-2")
                co_in = create_date_input("Đến ngày (Check-out)", filters["check_out"])
                co_in.classes("md:col-span-2")

                def _apply_date_filter() -> None:
                    try:
                        ci = parse_date(ci_in.value or "", "Ngày nhận phòng")
                        co = parse_date(co_in.value or "", "Ngày trả phòng")
                    except ValidationError as exc:
                        ui.notify(str(exc), type="negative", position="top-right")
                        return
                    if co < ci:
                        ui.notify("Ngày trả phòng không được trước ngày nhận phòng.",
                                  type="negative", position="top-right")
                        return
                    if ci < hotel.today():
                        ui.notify(
                            f"Lưu ý: ngày nhận đang trước hôm nay ({format_date(hotel.today())}).",
                            type="warning",
                            position="top-right",
                        )
                    filters["check_in"] = ci
                    filters["check_out"] = co
                    filters["date_active"] = True
                    _room_grid.refresh()

                def _clear_date_filter() -> None:
                    filters["date_active"] = False
                    _room_grid.refresh()

                with ui.row().classes("md:col-span-3 gap-2 justify-end"):
                    ui.button(
                        "Lọc phòng trống",
                        icon="event_available",
                        on_click=_apply_date_filter,
                    ).props("color=primary unelevated dense").classes("px-3 h-10")
                    ui.button(
                        "Bỏ lọc ngày",
                        icon="filter_alt_off",
                        on_click=_clear_date_filter,
                    ).props("outline color=grey dense").classes("px-3 h-10")

        def _set_search(val: str) -> None:
            filters["search"] = val
            _room_grid.refresh()

        def _set_type(val: str) -> None:
            filters["type"] = val
            _room_grid.refresh()

        # --- Lưới thẻ phòng
        @ui.refreshable
        def _room_grid() -> None:
            board = hotel.bookings.room_board_snapshot()
            available_ids: set[str] | None = None
            estimate_nights: int | None = None

            if filters["date_active"]:
                ci, co = filters["check_in"], filters["check_out"]
                req_type = None if filters["type"] == "all" else filters["type"]
                free_list = hotel.bookings.available_rooms(ci, co, req_type)
                available_ids = {r.room_id for r in free_list}
                estimate_nights = Booking.count_nights(ci, co)
                with ui.row().classes(
                    "w-full items-center justify-between px-4 py-2.5 rounded-xl "
                    "bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800"
                ):
                    ui.label(
                        f"Đang lọc phòng trống sẵn sàng phục vụ: {format_date(ci)} → "
                        f"{format_date(co)} ({estimate_nights} đêm) · Tìm thấy {len(free_list)} phòng"
                    ).classes("text-sm font-semibold text-emerald-800 dark:text-emerald-300")

            filtered = filter_room_board(
                board,
                status_filter=filters["status"],
                type_filter=filters["type"],
                search_text=filters["search"],
                available_ids=available_ids,
            )
            if not filtered:
                with ui.card().classes("w-full p-8 items-center text-center rounded-xl"):
                    ui.icon("meeting_room", size="40px").classes("text-slate-400")
                    ui.label("Không tìm thấy phòng phù hợp với điều kiện lọc.").classes(
                        "text-base font-medium text-slate-500 mt-2"
                    )
                return

            with ui.element("div").classes(
                "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 w-full"
            ):
                for item in filtered:
                    render_room_card(item, _open_room_actions, estimate_nights=estimate_nights)

        _room_grid()

        def _refresh_all() -> None:
            _status_chips.refresh()
            _room_grid.refresh()

        unsubs = [
            state.events.subscribe("rooms", _refresh_all),
            state.events.subscribe("bookings", _refresh_all),
        ]
        ui.context.client.on_disconnect(lambda: [fn() for fn in unsubs])

    return None
