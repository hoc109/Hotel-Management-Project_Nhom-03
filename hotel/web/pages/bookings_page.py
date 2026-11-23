"""Màn hình Quản lý Đặt phòng & Check-in/Check-out (``/bookings``)."""

from datetime import date

from fastapi.responses import RedirectResponse
from nicegui import ui

from hotel.managers.hotel_manager import HotelManager
from hotel.models.booking import Booking
from hotel.models.enums import BookingStatus
from hotel.utils.exceptions import ValidationError
from hotel.utils.format_utils import format_date, format_money
from hotel.utils.text_utils import fuzzy_contains
from hotel.utils.validators import parse_date
from hotel.web.auth_guard import require_login
from hotel.web.components import (
    create_date_input,
    open_add_service_dialog,
    open_booking_detail_dialog,
    open_booking_dialog,
    open_confirm_dialog,
    open_invoice_dialog,
)
from hotel.web.layout import render_layout
from hotel.web.state import get_state, run_action


def filter_bookings(
    hotel: HotelManager,
    *,
    keyword: str = "",
    status_filter: str = "all",
    day_filter: date | None = None,
    day_mode: str = "staying",
) -> list[Booking]:
    """Lọc danh sách đặt phòng theo từ khóa không dấu, trạng thái và ngày."""
    if day_filter is not None:
        items = hotel.bookings.bookings_on(day_filter, day_mode)
    else:
        items = hotel.bookings.sort_bookings("check_in", reverse=True)

    kw = keyword.strip()
    target_status = BookingStatus.parse(status_filter) if status_filter != "all" else None

    result = []
    for booking in items:
        if target_status is not None and booking.status != target_status:
            continue
        if kw:
            guest = hotel.guests.find(booking.guest_id)
            guest_name = guest.full_name if guest else ""
            if not (
                fuzzy_contains(booking.booking_id, kw)
                or fuzzy_contains(booking.guest_id, kw)
                or fuzzy_contains(guest_name, kw)
                or fuzzy_contains(booking.room_id, kw)
                or fuzzy_contains(booking.room_number, kw)
            ):
                continue
        result.append(booking)
    return result


@ui.page("/bookings")
def bookings_page() -> RedirectResponse | None:
    """Quản lý đặt phòng: tìm kiếm, lọc ngày/trạng thái, tạo/sửa, check-in, dịch vụ, check-out."""
    user, redirect = require_login("/bookings")
    if redirect is not None or user is None:
        return redirect

    state = get_state()
    hotel = state.hotel

    filters: dict = {
        "keyword": "",
        "status": "all",
        "day": None,
        "day_mode": "staying",
    }

    with render_layout(
        "Đặt phòng & Lưu trú",
        "/bookings",
        user,
        subtitle="Tìm kiếm, đặt phòng mới, nhận phòng (Check-in), thêm dịch vụ và trả phòng (Check-out)",
    ):
        with ui.card().classes("w-full p-4 rounded-xl"):
            with ui.element("div").classes(
                "grid grid-cols-1 md:grid-cols-12 gap-3 w-full items-end"
            ):
                kw_in = ui.input(
                    "Tìm kiếm",
                    placeholder="Mã ĐP, tên khách không dấu, số phòng...",
                    on_change=lambda e: _set_filter("keyword", e.value or ""),
                ).props("outlined dense clearable").classes("md:col-span-3")
                kw_in.add_slot("prepend", '<q-icon name="search" />')

                status_opts = {"all": "Tất cả trạng thái",
                               **{s.value: s.label for s in BookingStatus}}
                ui.select(
                    status_opts,
                    label="Trạng thái",
                    value="all",
                    on_change=lambda e: _set_filter("status", e.value or "all"),
                ).props("outlined dense").classes("md:col-span-2")

                day_in = create_date_input("Lọc theo ngày (tùy chọn)", None)
                day_in.classes("md:col-span-2")

                def _on_day_change() -> None:
                    raw = (day_in.value or "").strip()
                    if not raw:
                        filters["day"] = None
                        _bookings_table.refresh()
                        return
                    try:
                        filters["day"] = parse_date(raw, "Ngày lọc")
                        _bookings_table.refresh()
                    except ValidationError:
                        # Chờ người dùng gõ xong định dạng ngày
                        pass

                day_in.on_value_change(lambda _: _on_day_change())

                ui.select(
                    {
                        "staying": "Đang lưu trú vào ngày",
                        "check_in": "Nhận phòng đúng ngày",
                        "check_out": "Trả phòng đúng ngày",
                    },
                    label="Kiểu lọc ngày",
                    value="staying",
                    on_change=lambda e: _set_filter("day_mode", e.value or "staying"),
                ).props("outlined dense").classes("md:col-span-2")

                def _clear_day() -> None:
                    day_in.value = ""
                    filters["day"] = None
                    _bookings_table.refresh()

                with ui.row().classes("md:col-span-3 gap-2 justify-end"):
                    ui.button("Xóa ngày", icon="clear", on_click=_clear_day).props(
                        "outline color=grey dense"
                    ).classes("h-10 px-3")
                    ui.button(
                        "Tạo đặt phòng",
                        icon="add",
                        on_click=lambda: open_booking_dialog(user),
                    ).props("color=primary unelevated").classes("h-10 px-3")

        def _set_filter(key: str, val: str) -> None:
            filters[key] = val
            _bookings_table.refresh()

        @ui.refreshable
        def _bookings_table() -> None:
            today = hotel.today()
            items = filter_bookings(
                hotel,
                keyword=filters["keyword"],
                status_filter=filters["status"],
                day_filter=filters["day"],
                day_mode=filters["day_mode"],
            )
            rows = []
            for b in items:
                guest = hotel.guests.find(b.guest_id)
                rows.append({
                    "booking_id": b.booking_id,
                    "guest_name": f"{guest.full_name} ({b.guest_id})" if guest else b.guest_id,
                    "room_display": f"{b.room_number} ({b.room_type})",
                    "stay_range": f"{format_date(b.check_in)} → {format_date(b.check_out)}",
                    "nights": b.nights,
                    "status": b.status.value,
                    "status_label": b.status.label,
                    "amount_num": b.amount_due,
                    "amount_display": format_money(b.amount_due),
                    "can_edit": b.status == BookingStatus.BOOKED,
                    "can_checkin": b.status == BookingStatus.BOOKED and b.covers(today),
                    "can_service": b.status == BookingStatus.CHECKED_IN,
                    "can_checkout": b.status == BookingStatus.CHECKED_IN,
                    "can_invoice": b.status != BookingStatus.CANCELLED,
                    "can_cancel": b.status == BookingStatus.BOOKED,
                })

            columns = [
                {"name": "booking_id", "label": "Mã ĐP", "field": "booking_id",
                 "align": "left", "sortable": True},
                {"name": "guest_name", "label": "Khách hàng", "field": "guest_name",
                 "align": "left", "sortable": True},
                {"name": "room_display", "label": "Phòng", "field": "room_display",
                 "align": "left", "sortable": True},
                {"name": "stay_range", "label": "Nhận → Trả", "field": "stay_range",
                 "align": "left", "sortable": True},
                {"name": "nights", "label": "Đêm", "field": "nights",
                 "align": "center", "sortable": True},
                {"name": "status_label", "label": "Trạng thái", "field": "status_label",
                 "align": "left", "sortable": True},
                {"name": "amount_num", "label": "Tổng tiền", "field": "amount_num",
                 "align": "right", "sortable": True},
                {"name": "actions", "label": "Thao tác", "field": "actions", "align": "right"},
            ]

            with ui.card().classes("w-full p-4 rounded-xl"):
                with ui.row().classes("w-full items-center justify-between mb-2"):
                    ui.label(f"Danh sách đặt phòng ({len(rows)} đơn)").classes("text-sm font-semibold")

                table = ui.table(
                    columns=columns,
                    rows=rows,
                    row_key="booking_id",
                    pagination={"rowsPerPage": 10, "sortBy": "booking_id", "descending": True},
                ).classes("w-full").props("flat bordered")

                table.add_slot(
                    "body-cell-amount_num",
                    r"""<q-td :props="props" class="font-semibold">{{ props.row.amount_display }}</q-td>""",
                )
                table.add_slot(
                    "body-cell-status_label",
                    r"""
                    <q-td :props="props">
                        <q-badge
                            :color="props.row.status === 'booked' ? 'info' :
                                    props.row.status === 'checked_in' ? 'negative' :
                                    props.row.status === 'checked_out' ? 'positive' : 'grey-7'"
                            :label="props.row.status_label"
                            class="q-px-sm q-py-xs"
                        />
                    </q-td>
                    """,
                )
                table.add_slot(
                    "body-cell-actions",
                    r"""
                    <q-td :props="props" class="q-gutter-xs">
                        <q-btn flat dense round size="sm" icon="visibility" color="primary"
                               @click="$parent.$emit('detail', props.row.booking_id)">
                            <q-tooltip>Chi tiết</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_edit" flat dense round size="sm" icon="edit" color="secondary"
                               @click="$parent.$emit('edit', props.row.booking_id)">
                            <q-tooltip>Sửa đặt phòng</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_checkin" flat dense round size="sm" icon="login" color="positive"
                               @click="$parent.$emit('checkin', props.row.booking_id)">
                            <q-tooltip>Nhận phòng</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_service" flat dense round size="sm" icon="room_service" color="info"
                               @click="$parent.$emit('service', props.row.booking_id)">
                            <q-tooltip>Thêm dịch vụ</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_checkout" flat dense round size="sm" icon="logout" color="negative"
                               @click="$parent.$emit('checkout', props.row.booking_id)">
                            <q-tooltip>Trả phòng</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_invoice" flat dense round size="sm" icon="receipt_long" color="indigo"
                               @click="$parent.$emit('invoice', props.row.booking_id)">
                            <q-tooltip>Hóa đơn</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_cancel" flat dense round size="sm" icon="cancel" color="negative"
                               @click="$parent.$emit('cancel', props.row.booking_id)">
                            <q-tooltip>Hủy đặt phòng</q-tooltip>
                        </q-btn>
                    </q-td>
                    """,
                )

                table.on("detail", lambda e: open_booking_detail_dialog(user, str(e.args)))
                table.on("edit", lambda e: open_booking_dialog(
                    user, booking=hotel.bookings.get(str(e.args))
                ))
                table.on("checkin", lambda e: run_action(
                    lambda bid=str(e.args): hotel.check_in(bid),
                    user=user,
                    notify_success=f"Nhận phòng cho đơn {e.args} thành công.",
                    topic=("bookings", "rooms"),
                ))
                table.on("service", lambda e: open_add_service_dialog(
                    user, hotel.bookings.get(str(e.args))
                ))
                table.on("invoice", lambda e: open_invoice_dialog(user, str(e.args)))

                def _on_checkout(event) -> None:
                    bid = str(event.args)
                    b = hotel.bookings.get(bid)
                    early = " Lưu ý: khách trả sớm vẫn tính đủ số đêm đã đặt." if today < b.check_out else ""
                    open_confirm_dialog(
                        "Xác nhận trả phòng",
                        f"Trả phòng {b.room_number} cho đặt phòng {bid}?{early}",
                        lambda: _do_checkout(bid, b.room_number),
                        confirm_label="Trả phòng",
                        confirm_color="negative",
                    )

                def _do_checkout(bid: str, room_num: str) -> None:
                    ok, res = run_action(
                        lambda: hotel.check_out(bid),
                        user=user,
                        notify_success=f"Đã trả phòng {room_num}. Phòng chuyển sang 'Đang dọn dẹp'.",
                        topic=("bookings", "rooms"),
                    )
                    if ok and res is not None:
                        open_invoice_dialog(user, bid)

                def _on_cancel(event) -> None:
                    bid = str(event.args)
                    open_confirm_dialog(
                        "Hủy đặt phòng",
                        f"Bạn chắc chắn muốn hủy đặt phòng {bid}?",
                        lambda: run_action(
                            lambda: hotel.cancel_booking(bid),
                            user=user,
                            notify_success=f"Đã hủy đặt phòng {bid}.",
                            topic=("bookings", "rooms"),
                        ),
                        confirm_label="Hủy đặt phòng",
                    )

                table.on("checkout", _on_checkout)
                table.on("cancel", _on_cancel)

        _bookings_table()
        unsubs = [
            state.events.subscribe("bookings", _bookings_table.refresh),
            state.events.subscribe("rooms", _bookings_table.refresh),
            state.events.subscribe("guests", _bookings_table.refresh),
        ]
        ui.context.client.on_disconnect(lambda: [fn() for fn in unsubs])

    return None
