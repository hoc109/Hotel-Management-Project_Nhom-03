"""Màn hình Quản lý Khách hàng & Lịch sử lưu trú (``/guests``)."""

from fastapi.responses import RedirectResponse
from nicegui import ui

from hotel.managers.hotel_manager import HotelManager
from hotel.models.enums import BookingStatus, Permission
from hotel.models.guest import Guest
from hotel.utils.format_utils import format_date, format_money
from hotel.utils.text_utils import fuzzy_contains
from hotel.web.auth_guard import require_login
from hotel.web.components import open_confirm_dialog, open_invoice_dialog
from hotel.web.layout import render_layout
from hotel.web.state import get_state, run_action


def filter_guests(
    hotel: HotelManager,
    *,
    keyword: str = "",
    loyal_only: bool = False,
) -> list[dict]:
    """Lọc danh sách khách hàng kèm thống kê lưu trú theo từ khóa không dấu và hạng thân thiết."""
    kw = keyword.strip()
    result = []
    for guest in hotel.guests.sort_guests("id"):
        summary = hotel.bookings.guest_summary(guest.guest_id)
        if loyal_only and not summary["is_loyal"]:
            continue
        if kw and not (
            fuzzy_contains(guest.guest_id, kw)
            or fuzzy_contains(guest.full_name, kw)
            or fuzzy_contains(guest.phone, kw)
            or fuzzy_contains(guest.id_card, kw)
        ):
            continue
        result.append({"guest": guest, "summary": summary})
    return result


@ui.page("/guests")
def guests_page() -> RedirectResponse | None:
    """Quản lý khách hàng: tìm kiếm không dấu, CRUD và xem lịch sử lưu trú."""
    user, redirect = require_login("/guests")
    if redirect is not None or user is None:
        return redirect

    state = get_state()
    hotel = state.hotel
    can_manage = user.has_permission(Permission.MANAGE_GUESTS)

    filters: dict = {"keyword": "", "loyal_only": False}

    def _open_guest_dialog(guest: Guest | None = None) -> None:
        is_edit = guest is not None
        with ui.dialog() as dlg, ui.card().classes("w-full max-w-md p-5"):
            with ui.row().classes("w-full items-center justify-between mb-2"):
                ui.label(
                    f"Cập nhật khách hàng {guest.guest_id}" if is_edit else "Thêm khách hàng mới"
                ).classes("text-lg font-bold")
                ui.button(icon="close", on_click=dlg.close).props("flat round dense")

            id_in = ui.input(
                "Mã khách hàng",
                value=guest.guest_id if guest else hotel.guests.next_id("G"),
            ).props(f"outlined dense{' readonly' if is_edit else ''}").classes("w-full")
            name_in = ui.input(
                "Họ và tên",
                value=guest.full_name if guest else "",
            ).props("outlined dense autofocus").classes("w-full mt-2")
            phone_in = ui.input(
                "Số điện thoại (10 số, bắt đầu bằng 0)",
                value=guest.phone if guest else "",
            ).props("outlined dense").classes("w-full mt-2")
            card_in = ui.input(
                "CCCD / CMND / Hộ chiếu (không bắt buộc)",
                value=guest.id_card if guest else "",
            ).props("outlined dense").classes("w-full mt-2")

            def _save() -> None:
                if is_edit and guest is not None:
                    ok, updated = run_action(
                        lambda: hotel.update_guest(
                            guest.guest_id,
                            full_name=name_in.value or "",
                            phone=phone_in.value or "",
                            id_card=card_in.value or "",
                        ),
                        user=user,
                        notify_success=f"Đã cập nhật khách hàng {guest.guest_id}.",
                        topic=("guests", "bookings"),
                    )
                    if ok and updated is not None:
                        dlg.close()
                else:
                    ok, created = run_action(
                        lambda: hotel.add_guest(
                            Guest(
                                id_in.value or "",
                                name_in.value or "",
                                phone_in.value or "",
                                card_in.value or "",
                            )
                        ),
                        user=user,
                        notify_success=f"Đã thêm khách hàng {(name_in.value or '').strip()}.",
                        topic=("guests", "bookings"),
                    )
                    if ok and created is not None:
                        dlg.close()

            with ui.row().classes("w-full justify-end gap-2 mt-4"):
                ui.button("Hủy", on_click=dlg.close).props("flat color=grey")
                ui.button("Lưu" if is_edit else "Thêm khách", icon="save", on_click=_save).props(
                    "color=primary unelevated"
                )
        dlg.open()

    def _open_guest_history_dialog(guest_id: str) -> None:
        guest = hotel.guests.get(guest_id)
        summary = hotel.bookings.guest_summary(guest_id)
        remain = max(0, summary["loyalty_min_stays"] - summary["completed_stays"])
        loyalty_text = (
            "Thân thiết (giảm thêm 5%)"
            if summary["is_loyal"]
            else f"Thường (cần thêm {remain} lượt trả phòng)"
        )

        with ui.dialog() as dlg, ui.card().classes("w-full max-w-3xl p-5 md:p-6"):
            with ui.row().classes("w-full items-center justify-between mb-2"):
                with ui.row().classes("items-center gap-2"):
                    ui.icon("history", size="26px").classes("text-blue-600")
                    with ui.column().classes("gap-0"):
                        ui.label(f"Lịch sử lưu trú · {guest.full_name}").classes("text-lg font-bold")
                        ui.label(f"{guest.guest_id} · SĐT: {guest.phone}").classes(
                            "text-xs text-slate-500"
                        )
                ui.button(icon="close", on_click=dlg.close).props("flat round dense")

            with ui.element("div").classes("grid grid-cols-2 sm:grid-cols-4 gap-3 w-full mb-3"):
                for lbl, val in (
                    ("Tổng lượt đặt", str(summary["total_bookings"])),
                    ("Đã trả phòng", str(summary["completed_stays"])),
                    ("Tổng chi tiêu", format_money(summary["total_spent"])),
                    ("Hạng khách", loyalty_text),
                ):
                    with ui.card().classes("p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70"):
                        ui.label(lbl).classes("text-[11px] text-slate-500")
                        ui.label(val).classes("text-sm font-bold mt-0.5")

            history = sorted(summary["history"], key=lambda b: (b.check_in, b.booking_id), reverse=True)
            if not history:
                ui.label("Khách chưa có lượt đặt phòng nào.").classes(
                    "text-sm italic text-slate-500 py-4"
                )
            else:
                cols = [
                    {"name": "booking_id", "label": "Mã ĐP", "field": "booking_id", "align": "left"},
                    {"name": "room", "label": "Phòng", "field": "room", "align": "left"},
                    {"name": "dates", "label": "Thời gian", "field": "dates", "align": "left"},
                    {"name": "status_label", "label": "Trạng thái", "field": "status_label", "align": "left"},
                    {"name": "amount", "label": "Tổng tiền", "field": "amount", "align": "right"},
                    {"name": "actions", "label": "Hóa đơn", "field": "actions", "align": "right"},
                ]
                rows = [
                    {
                        "booking_id": b.booking_id,
                        "room": f"{b.room_number} ({b.room_type})",
                        "dates": f"{format_date(b.check_in)} → {format_date(b.check_out)} ({b.nights}đ)",
                        "status_label": b.status.label,
                        "amount": format_money(b.amount_due),
                        "can_invoice": b.status != BookingStatus.CANCELLED,
                    }
                    for b in history
                ]
                t = ui.table(columns=cols, rows=rows, row_key="booking_id").classes("w-full").props(
                    "flat bordered dense hide-bottom"
                )
                t.add_slot(
                    "body-cell-actions",
                    r"""
                    <q-td :props="props">
                        <q-btn v-if="props.row.can_invoice" flat dense round size="sm"
                               icon="receipt_long" color="primary"
                               @click="$parent.$emit('invoice', props.row.booking_id)">
                            <q-tooltip>Xem / Tải hóa đơn</q-tooltip>
                        </q-btn>
                    </q-td>
                    """,
                )
                t.on("invoice", lambda e: open_invoice_dialog(user, str(e.args)))

            with ui.row().classes("w-full justify-end mt-4"):
                ui.button("Đóng", on_click=dlg.close).props("color=primary flat")
        dlg.open()

    with render_layout(
        "Quản lý khách hàng",
        "/guests",
        user,
        subtitle="Tìm kiếm không dấu, quản lý thông tin khách hàng và theo dõi khách thân thiết",
    ):
        with ui.card().classes("w-full p-4 rounded-xl"):
            with ui.row().classes("w-full items-center justify-between flex-wrap gap-3"):
                with ui.row().classes("items-center flex-wrap gap-3 flex-1"):
                    kw_in = ui.input(
                        "Tìm kiếm khách hàng",
                        placeholder="Mã KH, họ tên không dấu, SĐT, CCCD...",
                        on_change=lambda e: _set_filter("keyword", e.value or ""),
                    ).props("outlined dense clearable").classes("w-full sm:w-80")
                    kw_in.add_slot("prepend", '<q-icon name="search" />')

                    ui.switch(
                        "Chỉ khách thân thiết (≥ 3 lượt trả phòng)",
                        value=False,
                        on_change=lambda e: _set_filter("loyal_only", bool(e.value)),
                    )

                if can_manage:
                    ui.button(
                        "Thêm khách hàng",
                        icon="person_add",
                        on_click=lambda: _open_guest_dialog(),
                    ).props("color=primary unelevated")

        def _set_filter(key: str, val) -> None:
            filters[key] = val
            _guests_table.refresh()

        @ui.refreshable
        def _guests_table() -> None:
            items = filter_guests(
                hotel,
                keyword=filters["keyword"],
                loyal_only=filters["loyal_only"],
            )
            rows = [
                {
                    "guest_id": item["guest"].guest_id,
                    "full_name": item["guest"].full_name,
                    "phone": item["guest"].phone,
                    "id_card": item["guest"].id_card or "-",
                    "completed_stays": item["summary"]["completed_stays"],
                    "total_spent_num": item["summary"]["total_spent"],
                    "total_spent_display": format_money(item["summary"]["total_spent"]),
                    "is_loyal": item["summary"]["is_loyal"],
                    "can_manage": can_manage,
                }
                for item in items
            ]
            columns = [
                {"name": "guest_id", "label": "Mã KH", "field": "guest_id", "align": "left", "sortable": True},
                {"name": "full_name", "label": "Họ tên", "field": "full_name", "align": "left", "sortable": True},
                {"name": "phone", "label": "Số điện thoại", "field": "phone", "align": "left", "sortable": True},
                {"name": "id_card", "label": "CCCD/Hộ chiếu", "field": "id_card", "align": "left"},
                {"name": "completed_stays", "label": "Lượt ở", "field": "completed_stays",
                 "align": "center", "sortable": True},
                {"name": "total_spent_num", "label": "Tổng chi tiêu", "field": "total_spent_num",
                 "align": "right", "sortable": True},
                {"name": "actions", "label": "Thao tác", "field": "actions", "align": "right"},
            ]

            with ui.card().classes("w-full p-4 rounded-xl"):
                ui.label(f"Danh sách khách hàng ({len(rows)} khách)").classes("text-sm font-semibold mb-2")
                table = ui.table(
                    columns=columns,
                    rows=rows,
                    row_key="guest_id",
                    pagination={"rowsPerPage": 10, "sortBy": "guest_id", "descending": False},
                ).classes("w-full").props("flat bordered")

                table.add_slot(
                    "body-cell-full_name",
                    r"""
                    <q-td :props="props">
                        <span class="font-medium">{{ props.row.full_name }}</span>
                        <q-badge v-if="props.row.is_loyal" color="amber-8" label="Thân thiết"
                                 class="q-ml-xs" />
                    </q-td>
                    """,
                )
                table.add_slot(
                    "body-cell-total_spent_num",
                    r"""<q-td :props="props" class="font-semibold">{{ props.row.total_spent_display }}</q-td>""",
                )
                table.add_slot(
                    "body-cell-actions",
                    r"""
                    <q-td :props="props" class="q-gutter-xs">
                        <q-btn flat dense round size="sm" icon="history" color="info"
                               @click="$parent.$emit('history', props.row.guest_id)">
                            <q-tooltip>Lịch sử lưu trú</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_manage" flat dense round size="sm"
                               icon="edit" color="primary"
                               @click="$parent.$emit('edit', props.row.guest_id)">
                            <q-tooltip>Cập nhật</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_manage" flat dense round size="sm"
                               icon="delete" color="negative"
                               @click="$parent.$emit('delete', props.row.guest_id)">
                            <q-tooltip>Xóa khách hàng</q-tooltip>
                        </q-btn>
                    </q-td>
                    """,
                )

                table.on("history", lambda e: _open_guest_history_dialog(str(e.args)))
                table.on("edit", lambda e: _open_guest_dialog(hotel.guests.get(str(e.args))))

                def _on_delete(event) -> None:
                    gid = str(event.args)
                    target = hotel.guests.get(gid)
                    active = hotel.bookings.active_for_guest(gid)
                    warn = (
                        f" Khách còn {len(active)} đặt phòng hiệu lực — hệ thống sẽ từ chối xóa."
                        if active
                        else ""
                    )
                    open_confirm_dialog(
                        "Xóa khách hàng",
                        f"Bạn chắc chắn muốn xóa khách '{target.full_name}' ({gid})?{warn}",
                        lambda: run_action(
                            lambda: hotel.delete_guest(gid),
                            user=user,
                            notify_success=f"Đã xóa khách hàng {target.full_name} ({gid}).",
                            topic=("guests", "bookings"),
                        ),
                        confirm_label="Xóa khách hàng",
                    )

                table.on("delete", _on_delete)

        _guests_table()
        unsubs = [
            state.events.subscribe("guests", _guests_table.refresh),
            state.events.subscribe("bookings", _guests_table.refresh),
        ]
        ui.context.client.on_disconnect(lambda: [fn() for fn in unsubs])

    return None
