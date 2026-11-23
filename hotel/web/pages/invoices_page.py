"""Màn hình Hóa đơn & Thanh toán: xem chi tiết và xuất .txt / .pdf (``/invoices``)."""

from fastapi.responses import RedirectResponse
from nicegui import ui

from hotel.managers.hotel_manager import HotelManager
from hotel.models.booking import Booking
from hotel.models.enums import BookingStatus
from hotel.utils.format_utils import format_date, format_money
from hotel.utils.text_utils import fuzzy_contains
from hotel.web.auth_guard import require_login
from hotel.web.components import open_invoice_dialog
from hotel.web.layout import render_layout
from hotel.web.state import get_state, run_action


def filter_invoices(
    hotel: HotelManager,
    *,
    keyword: str = "",
    status_filter: str = "all",
) -> list[Booking]:
    """Lọc danh sách đặt phòng có thể xuất hóa đơn (mới nhất lên đầu)."""
    items = sorted(
        hotel.bookings.exportable_bookings(),
        key=lambda b: (b.check_in, b.booking_id),
        reverse=True,
    )
    target_status = BookingStatus.parse(status_filter) if status_filter != "all" else None
    kw = keyword.strip()

    result = []
    for booking in items:
        if target_status is not None and booking.status != target_status:
            continue
        if kw:
            guest = hotel.guests.find(booking.guest_id)
            guest_name = guest.full_name if guest else ""
            if not (
                fuzzy_contains(f"INV-{booking.booking_id}", kw)
                or fuzzy_contains(booking.booking_id, kw)
                or fuzzy_contains(booking.guest_id, kw)
                or fuzzy_contains(guest_name, kw)
                or fuzzy_contains(booking.room_number, kw)
            ):
                continue
        result.append(booking)
    return result


@ui.page("/invoices")
def invoices_page() -> RedirectResponse | None:
    """Tra cứu, xem trước, in và tải hóa đơn chi tiết (.txt / .pdf)."""
    user, redirect = require_login("/invoices")
    if redirect is not None or user is None:
        return redirect

    state = get_state()
    hotel = state.hotel
    filters = {"keyword": "", "status": "all"}

    with render_layout(
        "Hóa đơn & Thanh toán",
        "/invoices",
        user,
        subtitle="Xem chi tiết tiền phòng + phụ phí + dịch vụ và tải hóa đơn dạng .txt hoặc .pdf",
    ):
        @ui.refreshable
        def _summary_cards() -> None:
            all_exportable = hotel.bookings.exportable_bookings()
            paid = [b for b in all_exportable if b.status == BookingStatus.CHECKED_OUT]
            staying = [b for b in all_exportable if b.status == BookingStatus.CHECKED_IN]
            paid_total = sum(b.amount_due for b in paid)
            staying_total = sum(b.amount_due for b in staying)
            svc_total = sum(b.service_total for b in paid)

            with ui.element("div").classes("grid grid-cols-1 sm:grid-cols-3 gap-4 w-full"):
                for title, main_val, sub_val, accent in (
                    ("Hóa đơn đã thanh toán", format_money(paid_total),
                     f"{len(paid)} hóa đơn hoàn tất", "text-emerald-600"),
                    ("Hóa đơn tạm tính (Đang ở)", format_money(staying_total),
                     f"{len(staying)} phòng đang lưu trú", "text-rose-600"),
                    ("Doanh thu dịch vụ đã thu", format_money(svc_total),
                     "Tổng Minibar, Giặt ủi, Spa...", "text-blue-600"),
                ):
                    with ui.card().classes("p-4 rounded-xl"):
                        ui.label(title).classes("text-xs uppercase tracking-wider text-slate-500")
                        ui.label(main_val).classes(f"text-xl font-extrabold mt-1 {accent}")
                        ui.label(sub_val).classes("text-xs text-slate-500 mt-0.5")

        _summary_cards()

        with ui.card().classes("w-full p-4 rounded-xl"):
            with ui.row().classes("w-full items-center flex-wrap gap-3"):
                kw_in = ui.input(
                    "Tìm kiếm hóa đơn",
                    placeholder="Số HĐ (INV-B003), mã ĐP, tên khách, số phòng...",
                    on_change=lambda e: _set_filter("keyword", e.value or ""),
                ).props("outlined dense clearable").classes("w-full sm:w-80")
                kw_in.add_slot("prepend", '<q-icon name="search" />')

                ui.select(
                    {
                        "all": "Tất cả hóa đơn",
                        BookingStatus.CHECKED_OUT.value: "Đã trả – Hóa đơn thanh toán",
                        BookingStatus.CHECKED_IN.value: "Đang ở – Hóa đơn tạm tính",
                        BookingStatus.BOOKED.value: "Đã đặt – Báo giá tạm tính",
                    },
                    label="Loại hóa đơn",
                    value="all",
                    on_change=lambda e: _set_filter("status", e.value or "all"),
                ).props("outlined dense").classes("w-full sm:w-64")

        def _set_filter(key: str, val: str) -> None:
            filters[key] = val
            _invoices_table.refresh()

        @ui.refreshable
        def _invoices_table() -> None:
            items = filter_invoices(
                hotel,
                keyword=filters["keyword"],
                status_filter=filters["status"],
            )
            rows = []
            for b in items:
                guest = hotel.guests.find(b.guest_id)
                inv_kind = (
                    "Hóa đơn thanh toán"
                    if b.status == BookingStatus.CHECKED_OUT
                    else f"Tạm tính ({b.status.label})"
                )
                rows.append({
                    "invoice_id": f"INV-{b.booking_id}",
                    "booking_id": b.booking_id,
                    "guest_name": f"{guest.full_name} ({b.guest_id})" if guest else b.guest_id,
                    "room_display": f"{b.room_number} ({b.room_type})",
                    "stay_range": f"{format_date(b.check_in)} → {format_date(b.check_out)} ({b.nights}đ)",
                    "room_cost_display": format_money(b.room_cost),
                    "discount_display": (
                        f"-{format_money(b.discount_amount)}" if b.discount_amount else "0 đ"
                    ),
                    "service_display": format_money(b.service_total),
                    "amount_num": b.amount_due,
                    "amount_display": format_money(b.amount_due),
                    "status": b.status.value,
                    "invoice_kind": inv_kind,
                })

            columns = [
                {"name": "invoice_id", "label": "Số HĐ", "field": "invoice_id", "align": "left", "sortable": True},
                {"name": "guest_name", "label": "Khách hàng", "field": "guest_name", "align": "left", "sortable": True},
                {"name": "room_display", "label": "Phòng", "field": "room_display", "align": "left"},
                {"name": "stay_range", "label": "Lưu trú", "field": "stay_range", "align": "left"},
                {"name": "room_cost_display", "label": "Tiền phòng", "field": "room_cost_display", "align": "right"},
                {"name": "discount_display", "label": "Giảm giá", "field": "discount_display", "align": "right"},
                {"name": "service_display", "label": "Dịch vụ", "field": "service_display", "align": "right"},
                {"name": "amount_num", "label": "Tổng tiền", "field": "amount_num", "align": "right", "sortable": True},
                {"name": "invoice_kind", "label": "Loại HĐ", "field": "invoice_kind", "align": "left"},
                {"name": "actions", "label": "Xuất / Xem", "field": "actions", "align": "right"},
            ]

            with ui.card().classes("w-full p-4 rounded-xl"):
                ui.label(f"Danh sách hóa đơn ({len(rows)} phiếu)").classes("text-sm font-semibold mb-2")
                table = ui.table(
                    columns=columns,
                    rows=rows,
                    row_key="booking_id",
                    pagination={"rowsPerPage": 10},
                ).classes("w-full").props("flat bordered")

                table.add_slot(
                    "body-cell-amount_num",
                    r"""<q-td :props="props" class="font-bold text-primary">{{ props.row.amount_display }}</q-td>""",
                )
                table.add_slot(
                    "body-cell-invoice_kind",
                    r"""
                    <q-td :props="props">
                        <q-badge
                            :color="props.row.status === 'checked_out' ? 'positive' :
                                    props.row.status === 'checked_in' ? 'negative' : 'info'"
                            :label="props.row.invoice_kind"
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
                               @click="$parent.$emit('preview', props.row.booking_id)">
                            <q-tooltip>Xem chi tiết & In</q-tooltip>
                        </q-btn>
                        <q-btn flat dense round size="sm" icon="description" color="secondary"
                               @click="$parent.$emit('txt', props.row.booking_id)">
                            <q-tooltip>Tải file .txt</q-tooltip>
                        </q-btn>
                        <q-btn flat dense round size="sm" icon="picture_as_pdf" color="negative"
                               @click="$parent.$emit('pdf', props.row.booking_id)">
                            <q-tooltip>Tải file .pdf</q-tooltip>
                        </q-btn>
                    </q-td>
                    """,
                )

                table.on("preview", lambda e: open_invoice_dialog(user, str(e.args)))

                def _export_txt(event) -> None:
                    bid = str(event.args)
                    ok, res = run_action(
                        lambda: hotel.export_invoice(bid),
                        user=user,
                        notify_success=f"Đã lưu & tải INV-{bid}.txt",
                    )
                    if ok and res is not None:
                        _, path = res
                        ui.download.file(path, filename=path.name)

                def _export_pdf(event) -> None:
                    bid = str(event.args)
                    ok, res = run_action(
                        lambda: hotel.export_invoice_pdf(bid),
                        user=user,
                        notify_success=f"Đã lưu & tải INV-{bid}.pdf",
                    )
                    if ok and res is not None:
                        _, path = res
                        ui.download.file(path, filename=path.name)

                table.on("txt", _export_txt)
                table.on("pdf", _export_pdf)

        _invoices_table()

        def _refresh_all() -> None:
            _summary_cards.refresh()
            _invoices_table.refresh()

        unsubs = [
            state.events.subscribe("bookings", _refresh_all),
            state.events.subscribe("rooms", _refresh_all),
            state.events.subscribe("guests", _refresh_all),
        ]
        ui.context.client.on_disconnect(lambda: [fn() for fn in unsubs])

    return None
