"""Hộp thoại Đặt phòng, Thêm dịch vụ phát sinh và Xem chi tiết đặt phòng."""

from collections.abc import Callable
from datetime import date, timedelta

from nicegui import ui

from hotel.models.booking import Booking
from hotel.models.enums import BookingStatus
from hotel.models.guest import Guest
from hotel.models.user import User
from hotel.utils.exceptions import ValidationError
from hotel.utils.format_utils import format_date, format_money, format_percent
from hotel.utils.validators import parse_date
from hotel.web.components.confirm_dialog import open_confirm_dialog
from hotel.web.components.invoice_dialog import open_invoice_dialog
from hotel.web.state import get_state, run_action


def create_date_input(
    label: str,
    default_date: date | None,
    on_change: Callable[[], None] | None = None,
) -> ui.input:
    """Ô nhập ngày kết hợp Date Picker popup (hỗ trợ ``YYYY-MM-DD`` và ``dd/mm/yyyy``)."""
    initial = default_date.isoformat() if default_date else ""
    with ui.input(label, value=initial, placeholder="YYYY-MM-DD hoặc dd/mm/yyyy").props(
        "outlined dense"
    ).classes("w-full") as date_input:
        with ui.menu().props("no-parent-event") as menu:
            picker = ui.date(value=initial or None).bind_value(date_input)
            picker.on_value_change(lambda _: menu.close())
        with date_input.add_slot("append"):
            ui.icon("event").on("click", menu.open).classes(
                "cursor-pointer text-slate-500 hover:text-blue-600"
            )
    if on_change is not None:
        date_input.on_value_change(lambda _: on_change())
    return date_input


def open_booking_dialog(
    user: User,
    *,
    booking: Booking | None = None,
    default_room_id: str | None = None,
    default_check_in: date | None = None,
    default_check_out: date | None = None,
) -> ui.dialog:
    """Mở Modal Tạo mới hoặc Cập nhật đặt phòng kèm lọc phòng trống & báo giá realtime."""
    hotel = get_state().hotel
    is_edit = booking is not None
    today = hotel.today()

    init_in = booking.check_in if booking else (default_check_in or today)
    init_out = booking.check_out if booking else (default_check_out or (init_in + timedelta(days=1)))
    exclude_id = booking.booking_id if booking else None

    def _guest_options() -> dict[str, str]:
        return {
            g.guest_id: f"{g.guest_id} – {g.full_name} ({g.phone})"
            for g in hotel.guests.sort_guests("id")
        }

    def _room_options_for(ci: date | None, co: date | None) -> tuple[dict[str, str], str | None]:
        if ci is None or co is None or co < ci:
            return {}, None
        try:
            free = hotel.bookings.available_rooms(ci, co, exclude_booking_id=exclude_id)
        except ValidationError:
            return {}, None
        ordered = hotel.rooms.sort_rooms("number", rooms=free)
        opts = {
            r.room_id: f"Phòng {r.room_number} ({r.get_room_type()}) – {format_money(r.price_per_night)}/đêm"
            for r in ordered
        }
        return opts, None

    with ui.dialog() as dialog, ui.card().classes("w-full max-w-xl p-5 md:p-6"):
        with ui.row().classes("w-full items-center justify-between mb-2"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("event_available" if not is_edit else "edit_calendar", size="26px").classes(
                    "text-blue-600"
                )
                ui.label(
                    f"Cập nhật đặt phòng {booking.booking_id}" if is_edit else "Tạo đặt phòng mới"
                ).classes("text-lg font-bold")
            ui.button(icon="close", on_click=dialog.close).props("flat round dense")

        # --- Khách hàng
        guest_opts = _guest_options()
        if is_edit and booking is not None:
            g_obj = hotel.guests.find(booking.guest_id)
            g_text = f"{g_obj.full_name} ({g_obj.guest_id}) – {g_obj.phone}" if g_obj else booking.guest_id
            ui.input("Khách hàng", value=g_text).props("outlined dense readonly").classes("w-full")
            guest_select = None
        else:
            first_guest = next(iter(guest_opts), None)
            with ui.row().classes("w-full items-end gap-2"):
                guest_select = ui.select(
                    guest_opts,
                    label="Khách hàng",
                    value=first_guest,
                    with_input=True,
                ).props("outlined dense").classes("flex-1")

                def _open_quick_guest() -> None:
                    with ui.dialog() as gdlg, ui.card().classes("w-full max-w-md p-5"):
                        ui.label("Thêm nhanh khách hàng").classes("text-base font-bold mb-2")
                        gid_in = ui.input(
                            "Mã khách", value=hotel.guests.next_id("G")
                        ).props("outlined dense").classes("w-full")
                        gname_in = ui.input("Họ và tên").props("outlined dense autofocus").classes("w-full mt-2")
                        gphone_in = ui.input("Số điện thoại (10 số)").props("outlined dense").classes("w-full mt-2")
                        gcard_in = ui.input("CCCD/Hộ chiếu (tùy chọn)").props("outlined dense").classes("w-full mt-2")

                        def _save_quick_guest() -> None:
                            ok, created = run_action(
                                lambda: hotel.add_guest(
                                    Guest(
                                        gid_in.value or "",
                                        gname_in.value or "",
                                        gphone_in.value or "",
                                        gcard_in.value or "",
                                    )
                                ),
                                user=user,
                                notify_success="Đã thêm khách hàng mới.",
                                topic="guests",
                            )
                            if ok and created is not None and guest_select is not None:
                                guest_select.set_options(_guest_options(), value=created.guest_id)
                                gdlg.close()
                                _quote_panel.refresh()

                        with ui.row().classes("w-full justify-end gap-2 mt-4"):
                            ui.button("Hủy", on_click=gdlg.close).props("flat color=grey")
                            ui.button("Thêm khách", icon="person_add", on_click=_save_quick_guest).props(
                                "color=primary unelevated"
                            )
                    gdlg.open()

                ui.button("+ Khách mới", icon="person_add", on_click=_open_quick_guest).props(
                    "outline color=primary dense"
                ).classes("h-10")

        # --- Khoảng ngày nhận / trả
        def _parse_dates() -> tuple[date | None, date | None, str | None]:
            try:
                ci = parse_date(check_in_in.value or "", "Ngày nhận phòng")
                co = parse_date(check_out_in.value or "", "Ngày trả phòng")
            except ValidationError as exc:
                return None, None, str(exc)
            if ci < today:
                return ci, co, f"Ngày nhận phòng ({format_date(ci)}) không được trước hôm nay ({format_date(today)})."
            if co < ci:
                return ci, co, "Ngày trả phòng không được trước ngày nhận phòng."
            return ci, co, None

        def _on_date_change() -> None:
            ci, co, _ = _parse_dates()
            opts, _ = _room_options_for(ci, co)
            current = room_select.value
            preferred = current if current in opts else (
                (booking.room_id if booking and booking.room_id in opts else None)
                or (default_room_id if default_room_id in opts else None)
                or next(iter(opts), None)
            )
            room_select.set_options(opts, value=preferred)
            _quote_panel.refresh()

        with ui.element("div").classes("grid grid-cols-1 sm:grid-cols-2 gap-3 w-full mt-3"):
            check_in_in = create_date_input("Ngày nhận phòng (check-in)", init_in, _on_date_change)
            check_out_in = create_date_input(
                "Ngày trả phòng (cùng ngày = 1 đêm)", init_out, _on_date_change
            )

        # --- Chọn phòng & Mã đặt phòng
        init_opts, _ = _room_options_for(init_in, init_out)
        preferred_room = (
            (booking.room_id if booking and booking.room_id in init_opts else None)
            or (default_room_id if default_room_id in init_opts else None)
            or next(iter(init_opts), None)
        )
        room_select = ui.select(
            init_opts,
            label="Phòng trống phù hợp",
            value=preferred_room,
            with_input=True,
            on_change=lambda _: _quote_panel.refresh(),
        ).props("outlined dense").classes("w-full mt-3")

        if not is_edit:
            booking_id_in = ui.input(
                "Mã đặt phòng",
                value=hotel.bookings.next_id("B"),
            ).props("outlined dense").classes("w-full mt-3")
        else:
            booking_id_in = None

        # --- Khung báo giá realtime
        @ui.refreshable
        def _quote_panel() -> None:
            ci, co, date_err = _parse_dates()
            if date_err:
                with ui.row().classes(
                    "w-full items-center gap-2 p-3 rounded-xl bg-rose-50 dark:bg-rose-950/50 "
                    "text-rose-700 dark:text-rose-300 text-sm mt-3"
                ):
                    ui.icon("error_outline")
                    ui.label(date_err)
                return

            rid = room_select.value
            if not rid or not hotel.rooms.exists(rid):
                with ui.row().classes(
                    "w-full items-center gap-2 p-3 rounded-xl bg-amber-50 dark:bg-amber-950/50 "
                    "text-amber-700 dark:text-amber-300 text-sm mt-3"
                ):
                    ui.icon("info")
                    ui.label("Không có phòng trống khả dụng trong khoảng thời gian đã chọn.")
                return

            room = hotel.rooms.get(rid)
            gid = booking.guest_id if booking is not None else (guest_select.value if guest_select else "")
            if not gid or not hotel.guests.exists(gid):
                ui.label("Vui lòng chọn khách hàng để tính ưu đãi.").classes(
                    "text-xs text-slate-500 mt-2"
                )
                return

            q = hotel.bookings.quote_breakdown(room, gid, ci, co, exclude_id)
            with ui.column().classes(
                "w-full gap-1 p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/70 "
                "border border-slate-200 dark:border-slate-700 mt-3"
            ):
                ui.label(
                    f"BÁO GIÁ TẠM TÍNH · Phòng {room.room_number} ({q['nights']} đêm)"
                ).classes("text-xs font-bold uppercase tracking-wider text-blue-600 dark:text-blue-400")
                for line_label, amount in q["breakdown"]:
                    with ui.row().classes("w-full justify-between text-xs"):
                        ui.label(line_label)
                        ui.label(format_money(amount)).classes("font-medium")
                if q["discount_amount"] > 0:
                    for name, rate in q["discount_details"]:
                        ui.label(f"• {name}: {format_percent(rate)}").classes(
                            "text-xs text-emerald-700 dark:text-emerald-400"
                        )
                    with ui.row().classes(
                        "w-full justify-between text-xs font-semibold text-emerald-700 dark:text-emerald-400"
                    ):
                        ui.label(f"Giảm giá ({format_percent(q['discount_rate'])})")
                        ui.label(f"-{format_money(q['discount_amount'])}")
                ui.separator().classes("my-1")
                with ui.row().classes("w-full justify-between items-center font-bold text-sm"):
                    ui.label("Tạm tính (chưa gồm dịch vụ phát sinh)")
                    ui.label(format_money(q["total"])).classes("text-base text-blue-600 dark:text-blue-400")

        _quote_panel()
        if guest_select is not None:
            guest_select.on_value_change(lambda _: _quote_panel.refresh())

        def _submit() -> None:
            ci, co, date_err = _parse_dates()
            if date_err or ci is None or co is None:
                ui.notify(date_err or "Ngày không hợp lệ.", type="negative", position="top-right")
                return
            rid = room_select.value
            if not rid:
                ui.notify("Vui lòng chọn phòng trống.", type="negative", position="top-right")
                return

            if is_edit and booking is not None:
                ok, updated = run_action(
                    lambda: hotel.update_booking(
                        booking.booking_id, room_id=rid, check_in=ci, check_out=co
                    ),
                    user=user,
                    notify_success=f"Đã cập nhật đặt phòng {booking.booking_id}.",
                    topic=("bookings", "rooms"),
                )
                if ok and updated is not None:
                    dialog.close()
            else:
                gid = guest_select.value if guest_select is not None else ""
                if not gid:
                    ui.notify("Vui lòng chọn khách hàng.", type="negative", position="top-right")
                    return
                bid = (booking_id_in.value or "").strip() if booking_id_in else ""
                ok, created = run_action(
                    lambda: hotel.create_booking(bid, gid, rid, ci, co),
                    user=user,
                    notify_success=f"Đặt phòng {bid.upper()} thành công!",
                    topic=("bookings", "rooms"),
                )
                if ok and created is not None:
                    dialog.close()

        with ui.row().classes("w-full justify-end gap-2 mt-4"):
            ui.button("Hủy", on_click=dialog.close).props("flat color=grey")
            ui.button(
                "Lưu thay đổi" if is_edit else "Xác nhận đặt phòng",
                icon="check",
                on_click=_submit,
            ).props("color=primary unelevated")

    dialog.open()
    return dialog


def open_add_service_dialog(user: User, booking: Booking) -> ui.dialog | None:
    """Mở Modal thêm dịch vụ phát sinh cho khách đang lưu trú."""
    hotel = get_state().hotel
    services = hotel.services.sort_by(lambda s: s.service_id)
    if not services:
        ui.notify("Danh mục dịch vụ đang trống.", type="warning", position="top-right")
        return None

    svc_options = {
        s.service_id: f"{s.service_id} – {s.name} ({format_money(s.price)}/{s.unit})"
        for s in services
    }

    with ui.dialog() as dialog, ui.card().classes("w-full max-w-md p-5"):
        with ui.row().classes("w-full items-center justify-between mb-2"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("room_service", size="24px").classes("text-blue-600")
                ui.label(f"Thêm dịch vụ · Phòng {booking.room_number}").classes("text-lg font-bold")
            ui.button(icon="close", on_click=dialog.close).props("flat round dense")

        ui.label(f"Đặt phòng: {booking.booking_id}").classes("text-xs text-slate-500 mb-2")
        svc_select = ui.select(
            svc_options, label="Chọn dịch vụ", value=services[0].service_id, with_input=True
        ).props("outlined dense").classes("w-full")
        qty_input = ui.number("Số lượng", value=1, min=1, max=1000, step=1, format="%.0f").props(
            "outlined dense"
        ).classes("w-full mt-3")

        subtotal_label = ui.label("").classes(
            "text-sm font-bold text-blue-600 dark:text-blue-400 mt-3"
        )

        def _update_subtotal() -> None:
            sid = svc_select.value
            svc = hotel.services.find(sid) if sid else None
            qty = int(qty_input.value or 0)
            if svc and qty >= 1:
                subtotal_label.text = f"Thành tiền: {format_money(svc.price * qty)}"
            else:
                subtotal_label.text = "Số lượng tối thiểu là 1."

        svc_select.on_value_change(lambda _: _update_subtotal())
        qty_input.on_value_change(lambda _: _update_subtotal())
        _update_subtotal()

        def _save_service() -> None:
            sid = svc_select.value or ""
            qty = int(qty_input.value or 0)
            ok, usage = run_action(
                lambda: hotel.add_service_to_booking(booking.booking_id, sid, qty),
                user=user,
                notify_success=f"Đã thêm dịch vụ vào đơn {booking.booking_id}.",
                topic=("bookings", "rooms"),
            )
            if ok and usage is not None:
                dialog.close()

        with ui.row().classes("w-full justify-end gap-2 mt-4"):
            ui.button("Hủy", on_click=dialog.close).props("flat color=grey")
            ui.button("Thêm dịch vụ", icon="add_shopping_cart", on_click=_save_service).props(
                "color=primary unelevated"
            )

    dialog.open()
    return dialog


def open_booking_detail_dialog(user: User, booking_id: str) -> ui.dialog:
    """Mở Modal xem chi tiết đơn đặt phòng kèm các nút thao tác nhanh."""
    hotel = get_state().hotel
    booking = hotel.bookings.get(booking_id)
    guest = hotel.guests.find(booking.guest_id)
    today = hotel.today()

    with ui.dialog() as dialog, ui.card().classes("w-full max-w-2xl p-5 md:p-6"):
        with ui.row().classes("w-full items-center justify-between mb-2"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("info", size="24px").classes("text-blue-600")
                ui.label(f"Chi tiết đặt phòng {booking.booking_id}").classes("text-lg font-bold")
            ui.button(icon="close", on_click=dialog.close).props("flat round dense")

        with ui.element("div").classes(
            "grid grid-cols-1 sm:grid-cols-2 gap-2 p-3.5 rounded-xl "
            "bg-slate-50 dark:bg-slate-800/70 text-sm"
        ):
            ui.label(f"Khách hàng: {guest.full_name if guest else booking.guest_id}")
            ui.label(f"SĐT: {guest.phone if guest else '-'}")
            ui.label(f"Phòng: {booking.room_number} ({booking.room_id}) · {booking.room_type}")
            ui.label(f"Trạng thái: {booking.status.label}")
            ui.label(
                f"Thời gian: {format_date(booking.check_in)} → "
                f"{format_date(booking.check_out)} ({booking.nights} đêm)"
            )
            ui.label(f"Ngày tạo: {format_date(booking.created_on)}")
            ui.label(f"Nhận phòng thực tế: {format_date(booking.checked_in_on)}")
            ui.label(f"Trả phòng thực tế: {format_date(booking.checked_out_on)}")

        with ui.element("div").classes("grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3"):
            for lbl, val in (
                ("Tiền phòng", format_money(booking.room_cost)),
                (f"Giảm giá ({format_percent(booking.discount_rate)})",
                 f"-{format_money(booking.discount_amount)}" if booking.discount_amount else "0 đ"),
                ("Dịch vụ phát sinh", format_money(booking.service_total)),
                ("TỔNG TIỀN", format_money(booking.amount_due)),
            ):
                with ui.card().classes("p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60"):
                    ui.label(lbl).classes("text-[11px] text-slate-500")
                    ui.label(val).classes("text-sm font-bold")

        ui.label("Dịch vụ đã sử dụng").classes("text-sm font-bold mt-3")
        if booking.services:
            cols = [
                {"name": "date", "label": "Ngày", "field": "date", "align": "left"},
                {"name": "name", "label": "Dịch vụ", "field": "name", "align": "left"},
                {"name": "qty", "label": "SL", "field": "qty", "align": "center"},
                {"name": "price", "label": "Đơn giá", "field": "price", "align": "right"},
                {"name": "sub", "label": "Thành tiền", "field": "sub", "align": "right"},
            ]
            rows = [
                {
                    "date": format_date(u.used_on),
                    "name": u.service_name,
                    "qty": u.quantity,
                    "price": format_money(u.unit_price),
                    "sub": format_money(u.subtotal),
                }
                for u in booking.services
            ]
            ui.table(columns=cols, rows=rows).classes("w-full").props("flat bordered dense hide-bottom")
        else:
            ui.label("Chưa phát sinh dịch vụ nào.").classes("text-sm italic text-slate-500")

        with ui.row().classes("w-full justify-between flex-wrap gap-2 mt-4 pt-2 border-t"):
            ui.button("Đóng", on_click=dialog.close).props("flat color=grey")
            with ui.row().classes("gap-2 flex-wrap"):
                if booking.status != BookingStatus.CANCELLED:
                    ui.button(
                        "Xem / Xuất hóa đơn",
                        icon="receipt_long",
                        on_click=lambda: (dialog.close(), open_invoice_dialog(user, booking.booking_id)),
                    ).props("outline color=primary")
                if booking.status == BookingStatus.BOOKED:
                    ui.button(
                        "Sửa đặt phòng",
                        icon="edit",
                        on_click=lambda: (dialog.close(), open_booking_dialog(user, booking=booking)),
                    ).props("outline color=secondary")
                    if booking.covers(today):
                        def _do_checkin() -> None:
                            ok, _ = run_action(
                                lambda: hotel.check_in(booking.booking_id),
                                user=user,
                                notify_success=f"Nhận phòng {booking.room_number} thành công.",
                                topic=("bookings", "rooms"),
                            )
                            if ok:
                                dialog.close()

                        ui.button("Nhận phòng", icon="login", on_click=_do_checkin).props(
                            "color=positive unelevated"
                        )
                elif booking.status == BookingStatus.CHECKED_IN:
                    ui.button(
                        "Thêm dịch vụ",
                        icon="room_service",
                        on_click=lambda: (dialog.close(), open_add_service_dialog(user, booking)),
                    ).props("outline color=primary")

                    def _confirm_checkout() -> None:
                        early = " Lưu ý: khách trả phòng sớm vẫn tính đủ số đêm đã đặt." if today < booking.check_out else ""
                        open_confirm_dialog(
                            "Xác nhận trả phòng",
                            f"Trả phòng {booking.room_number} cho đặt phòng {booking.booking_id}?{early}",
                            lambda: _do_checkout(),
                            confirm_label="Trả phòng",
                            confirm_color="primary",
                        )

                    def _do_checkout() -> None:
                        ok, res = run_action(
                            lambda: hotel.check_out(booking.booking_id),
                            user=user,
                            notify_success=f"Đã trả phòng {booking.room_number}. Phòng chuyển sang 'Đang dọn dẹp'.",
                            topic=("bookings", "rooms"),
                        )
                        if ok and res is not None:
                            dialog.close()
                            open_invoice_dialog(user, booking.booking_id)

                    ui.button("Trả phòng", icon="logout", on_click=_confirm_checkout).props(
                        "color=negative unelevated"
                    )

    dialog.open()
    return dialog
