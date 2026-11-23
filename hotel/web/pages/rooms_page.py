"""Màn hình Quản lý Phòng + Minh họa đa hình (``/rooms``)."""

from fastapi.responses import RedirectResponse
from nicegui import ui

from hotel.managers.hotel_manager import HotelManager
from hotel.models.enums import Permission, RoomStatus
from hotel.models.room import DeluxeRoom, Room, RoomFactory, StandardRoom, SuiteRoom
from hotel.utils.format_utils import format_money
from hotel.utils.text_utils import fuzzy_contains
from hotel.web.auth_guard import require_login
from hotel.web.components import open_confirm_dialog
from hotel.web.layout import render_layout
from hotel.web.state import get_state, run_action


def filter_rooms(
    hotel: HotelManager,
    *,
    keyword: str = "",
    type_filter: str = "all",
    status_filter: str = "all",
    min_price: float | None = None,
    max_price: float | None = None,
) -> list[Room]:
    """Lọc danh sách phòng theo từ khóa, loại phòng, trạng thái và khoảng giá."""
    low = float(min_price) if min_price is not None else None
    high = float(max_price) if max_price is not None else None
    if low is not None and high is not None and low > high:
        low, high = high, low

    target_status = RoomStatus.parse(status_filter) if status_filter != "all" else None
    kw = keyword.strip()

    result = []
    for room in hotel.rooms.sort_rooms("number"):
        if type_filter != "all" and room.ROOM_TYPE != type_filter:
            continue
        if target_status is not None and room.status != target_status:
            continue
        if low is not None and room.price_per_night < low:
            continue
        if high is not None and room.price_per_night > high:
            continue
        if kw and not (
            fuzzy_contains(room.room_id, kw)
            or fuzzy_contains(room.room_number, kw)
            or fuzzy_contains(room.get_room_type(), kw)
            or fuzzy_contains(room.get_extra_info(), kw)
        ):
            continue
        result.append(room)
    return result


def _parse_optional_price(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@ui.page("/rooms")
def rooms_page() -> RedirectResponse | None:
    """Quản lý phòng: tìm kiếm, lọc, CRUD (Admin), dọn phòng và minh họa đa hình."""
    user, redirect = require_login("/rooms")
    if redirect is not None or user is None:
        return redirect

    state = get_state()
    hotel = state.hotel
    can_manage = user.has_permission(Permission.MANAGE_ROOMS)
    can_clean = user.has_permission(Permission.MANAGE_BOOKINGS)

    filters: dict = {
        "keyword": "",
        "type": "all",
        "status": "all",
        "min_price": None,
        "max_price": None,
    }

    def _open_polymorphism_dialog() -> None:
        with ui.dialog() as dlg, ui.card().classes("w-full max-w-4xl p-5 md:p-6"):
            with ui.row().classes("w-full items-center justify-between mb-2"):
                with ui.row().classes("items-center gap-2"):
                    ui.icon("calculate", size="26px").classes("text-blue-600")
                    ui.label("Minh họa Đa hình: room.calculate_cost(N)").classes("text-lg font-bold")
                ui.button(icon="close", on_click=dlg.close).props("flat round dense")

            ui.label(
                "Cùng một lời gọi calculate_cost(N) nhưng StandardRoom, DeluxeRoom và SuiteRoom "
                "tự tính theo công thức ghi đè riêng. Nhập 0 đêm (nhận/trả cùng ngày) vẫn tính tối thiểu 1 đêm."
            ).classes("text-xs text-slate-500 dark:text-slate-400 mb-3")

            nights_in = ui.number(
                "Số đêm (N)", value=3, min=0, max=365, step=1, format="%.0f"
            ).props("outlined dense").classes("w-48 mb-3")

            @ui.refreshable
            def _poly_table() -> None:
                try:
                    n = max(0, min(365, int(nights_in.value or 0)))
                except (TypeError, ValueError):
                    n = 1
                rows = [
                    {
                        "room_number": r.room_number,
                        "cls_name": type(r).__name__,
                        "room_type": r.get_room_type(),
                        "formula": " + ".join(lbl for lbl, _ in r.cost_breakdown(n)),
                        "total": format_money(r.calculate_cost(n)),
                    }
                    for r in hotel.rooms.sort_rooms("number")
                ]
                cols = [
                    {"name": "room_number", "label": "Phòng", "field": "room_number", "align": "left"},
                    {"name": "cls_name", "label": "Lớp Python", "field": "cls_name", "align": "left"},
                    {"name": "room_type", "label": "Loại", "field": "room_type", "align": "left"},
                    {"name": "formula", "label": "Cách tính (cost_breakdown)", "field": "formula", "align": "left"},
                    {"name": "total", "label": f"calculate_cost({n})", "field": "total", "align": "right"},
                ]
                t = ui.table(columns=cols, rows=rows, row_key="room_number").classes("w-full").props(
                    "flat bordered dense hide-bottom"
                )
                t.add_slot(
                    "body-cell-total",
                    r"""<q-td :props="props" class="font-bold text-primary">{{ props.row.total }}</q-td>""",
                )

            _poly_table()
            nights_in.on_value_change(lambda _: _poly_table.refresh())

            with ui.row().classes("w-full justify-end mt-4"):
                ui.button("Đóng", on_click=dlg.close).props("color=primary flat")
        dlg.open()

    def _open_room_dialog(room: Room | None = None) -> None:
        is_edit = room is not None
        with ui.dialog() as dlg, ui.card().classes("w-full max-w-lg p-5 md:p-6"):
            with ui.row().classes("w-full items-center justify-between mb-2"):
                ui.label(
                    f"Cập nhật phòng {room.room_number} ({room.room_id})" if is_edit else "Thêm phòng mới"
                ).classes("text-lg font-bold")
                ui.button(icon="close", on_click=dlg.close).props("flat round dense")

            type_options = {k: RoomFactory.type_label(k) for k in RoomFactory.room_types()}
            init_type = room.ROOM_TYPE if room else "standard"
            type_select = ui.select(
                type_options, label="Loại phòng", value=init_type
            ).props(f"outlined dense{' readonly' if is_edit else ''}").classes("w-full")

            with ui.element("div").classes("grid grid-cols-1 sm:grid-cols-2 gap-3 w-full mt-2"):
                id_in = ui.input(
                    "Mã phòng",
                    value=room.room_id if room else hotel.rooms.next_id("R"),
                ).props(f"outlined dense{' readonly' if is_edit else ''}").classes("w-full")
                num_in = ui.input(
                    "Số phòng (3–4 chữ số)",
                    value=room.room_number if room else "",
                    placeholder="vd: 105",
                ).props("outlined dense").classes("w-full")

            price_in = ui.number(
                "Giá phòng/đêm (VNĐ)",
                value=room.price_per_night if room else 500_000,
                min=1,
                step=50_000,
                format="%.0f",
            ).props("outlined dense").classes("w-full mt-2")

            if is_edit and room is not None and room.status == RoomStatus.OCCUPIED:
                ui.input(
                    "Trạng thái",
                    value="Đang ở (chỉ thay đổi qua nghiệp vụ Trả phòng)",
                ).props("outlined dense readonly").classes("w-full mt-2")
                status_select = None
            else:
                status_opts = (
                    {"available": "Trống", "cleaning": "Đang dọn dẹp", "maintenance": "Bảo trì"}
                    if is_edit
                    else {"available": "Trống", "maintenance": "Bảo trì"}
                )
                status_select = ui.select(
                    status_opts,
                    label="Trạng thái",
                    value=room.status.value if room else "available",
                ).props("outlined dense").classes("w-full mt-2")

            basic_in = ui.input(
                "Dịch vụ cơ bản miễn phí",
                value=room.basic_service if isinstance(room, StandardRoom) else StandardRoom.DEFAULT_BASIC_SERVICE,
            ).props("outlined dense").classes("w-full mt-2")
            extra_in = ui.number(
                "Phụ phí dịch vụ cao cấp/đêm (VNĐ)",
                value=room.extra_service_fee if isinstance(room, DeluxeRoom) else 200_000,
                min=0,
                step=50_000,
                format="%.0f",
            ).props("outlined dense").classes("w-full mt-2")
            butler_in = ui.number(
                "Phí quản gia/lượt ở (VNĐ)",
                value=room.butler_fee if isinstance(room, SuiteRoom) else 500_000,
                min=0,
                step=50_000,
                format="%.0f",
            ).props("outlined dense").classes("w-full mt-2")

            def _sync_type_fields() -> None:
                t = type_select.value or "standard"
                basic_in.set_visibility(t == "standard")
                extra_in.set_visibility(t in ("deluxe", "suite"))
                butler_in.set_visibility(t == "suite")

            _sync_type_fields()
            if not is_edit:
                type_select.on_value_change(lambda _: _sync_type_fields())

            def _save() -> None:
                t = type_select.value or "standard"
                number = (num_in.value or "").strip()
                price = price_in.value if price_in.value is not None else 0
                if is_edit and room is not None:
                    changes: dict = {
                        "room_number": number,
                        "price_per_night": price,
                    }
                    if status_select is not None and status_select.value:
                        changes["status"] = status_select.value
                    if isinstance(room, StandardRoom):
                        changes["basic_service"] = basic_in.value or ""
                    if isinstance(room, DeluxeRoom):
                        changes["extra_service_fee"] = extra_in.value if extra_in.value is not None else 0
                    if isinstance(room, SuiteRoom):
                        changes["butler_fee"] = butler_in.value if butler_in.value is not None else 0
                    ok, res = run_action(
                        lambda: hotel.update_room(room.room_id, **changes),
                        user=user,
                        notify_success=f"Đã cập nhật phòng {room.room_id}.",
                        topic=("rooms", "bookings"),
                    )
                    if ok and res is not None:
                        _, warnings = res
                        for w in warnings:
                            ui.notify(w, type="warning", position="top-right")
                        dlg.close()
                else:
                    kwargs: dict = {}
                    if t == "standard":
                        kwargs["basic_service"] = basic_in.value or ""
                    else:
                        kwargs["extra_service_fee"] = extra_in.value if extra_in.value is not None else 0
                        if t == "suite":
                            kwargs["butler_fee"] = butler_in.value if butler_in.value is not None else 0
                    ok, created = run_action(
                        lambda: hotel.add_room(
                            RoomFactory.create(
                                t,
                                id_in.value or "",
                                number,
                                price,
                                status_select.value if status_select else RoomStatus.AVAILABLE,
                                **kwargs,
                            )
                        ),
                        user=user,
                        notify_success=f"Đã thêm phòng {number}.",
                        topic=("rooms", "bookings"),
                    )
                    if ok and created is not None:
                        dlg.close()

            with ui.row().classes("w-full justify-end gap-2 mt-4"):
                ui.button("Hủy", on_click=dlg.close).props("flat color=grey")
                ui.button("Lưu thay đổi" if is_edit else "Thêm phòng", icon="save", on_click=_save).props(
                    "color=primary unelevated"
                )
        dlg.open()

    with render_layout(
        "Quản lý phòng",
        "/rooms",
        user,
        subtitle="Danh mục phòng Tiêu chuẩn / Cao cấp / Suite, tìm kiếm theo giá và minh họa đa hình",
    ):
        if not can_manage:
            with ui.row().classes(
                "w-full items-center gap-2 px-4 py-2.5 rounded-xl "
                "bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 "
                "text-amber-800 dark:text-amber-300 text-sm"
            ):
                ui.icon("lock", size="18px")
                ui.label(
                    "Chế độ Chỉ xem: tài khoản Lễ tân không được thêm/sửa/xóa phòng "
                    "(vẫn xem được minh họa đa hình và xác nhận phòng đã dọn xong)."
                )

        with ui.card().classes("w-full p-4 rounded-xl"):
            with ui.element("div").classes(
                "grid grid-cols-1 md:grid-cols-12 gap-3 w-full items-end"
            ):
                kw_in = ui.input(
                    "Tìm kiếm",
                    placeholder="Mã phòng, số phòng, tiện ích...",
                    on_change=lambda e: _set_filter("keyword", e.value or ""),
                ).props("outlined dense clearable").classes("md:col-span-3")
                kw_in.add_slot("prepend", '<q-icon name="search" />')

                type_opts = {"all": "Tất cả loại",
                             **{k: RoomFactory.type_label(k) for k in RoomFactory.room_types()}}
                type_in = ui.select(
                    type_opts,
                    label="Loại phòng",
                    value="all",
                    on_change=lambda e: _set_filter("type", e.value or "all"),
                ).props("outlined dense").classes("md:col-span-2")

                status_opts = {"all": "Tất cả trạng thái", **{s.value: s.label for s in RoomStatus}}
                status_in = ui.select(
                    status_opts,
                    label="Trạng thái",
                    value="all",
                    on_change=lambda e: _set_filter("status", e.value or "all"),
                ).props("outlined dense").classes("md:col-span-2")

                min_in = ui.number(
                    "Giá từ",
                    value=None,
                    min=0,
                    step=100_000,
                    format="%.0f",
                    on_change=lambda e: _set_filter("min_price", _parse_optional_price(e.value)),
                ).props("outlined dense clearable").classes("md:col-span-1")

                max_in = ui.number(
                    "Giá đến",
                    value=None,
                    min=0,
                    step=100_000,
                    format="%.0f",
                    on_change=lambda e: _set_filter("max_price", _parse_optional_price(e.value)),
                ).props("outlined dense clearable").classes("md:col-span-1")

                def _reset_filters() -> None:
                    kw_in.value = ""
                    type_in.value = "all"
                    status_in.value = "all"
                    min_in.value = None
                    max_in.value = None
                    filters.update({"keyword": "", "type": "all", "status": "all",
                                    "min_price": None, "max_price": None})
                    _rooms_table.refresh()

                with ui.row().classes("md:col-span-3 gap-2 justify-end flex-wrap"):
                    ui.button("Xóa lọc", icon="clear", on_click=_reset_filters).props(
                        "outline color=grey dense"
                    ).classes("h-10 px-2.5")
                    ui.button(
                        "Đa hình",
                        icon="calculate",
                        on_click=_open_polymorphism_dialog,
                    ).props("outline color=primary dense").classes("h-10 px-3")
                    if can_manage:
                        ui.button(
                            "Thêm phòng",
                            icon="add",
                            on_click=lambda: _open_room_dialog(),
                        ).props("color=primary unelevated").classes("h-10 px-3")

        def _set_filter(key: str, val) -> None:
            filters[key] = val
            _rooms_table.refresh()

        @ui.refreshable
        def _rooms_table() -> None:
            items = filter_rooms(
                hotel,
                keyword=filters["keyword"],
                type_filter=filters["type"],
                status_filter=filters["status"],
                min_price=filters["min_price"],
                max_price=filters["max_price"],
            )
            rows = [
                {
                    "room_id": r.room_id,
                    "room_number": r.room_number,
                    "room_type": r.get_room_type(),
                    "price_num": r.price_per_night,
                    "price_display": format_money(r.price_per_night),
                    "status": r.status.value,
                    "status_label": r.status.label,
                    "extra_info": r.get_extra_info(),
                    "can_clean": can_clean and r.status == RoomStatus.CLEANING,
                    "can_manage": can_manage,
                }
                for r in items
            ]
            columns = [
                {"name": "room_id", "label": "Mã phòng", "field": "room_id", "align": "left", "sortable": True},
                {"name": "room_number", "label": "Số phòng", "field": "room_number", "align": "left", "sortable": True},
                {"name": "room_type", "label": "Loại", "field": "room_type", "align": "left", "sortable": True},
                {"name": "price_num", "label": "Giá/đêm", "field": "price_num", "align": "right", "sortable": True},
                {"name": "status_label", "label": "Trạng thái", "field": "status_label", "align": "left", "sortable": True},
                {"name": "extra_info", "label": "Tiện ích / Phụ phí", "field": "extra_info", "align": "left"},
                {"name": "actions", "label": "Thao tác", "field": "actions", "align": "right"},
            ]

            with ui.card().classes("w-full p-4 rounded-xl"):
                ui.label(f"Danh sách phòng ({len(rows)} phòng)").classes("text-sm font-semibold mb-2")
                table = ui.table(
                    columns=columns,
                    rows=rows,
                    row_key="room_id",
                    pagination={"rowsPerPage": 10, "sortBy": "room_number", "descending": False},
                ).classes("w-full").props("flat bordered")

                table.add_slot(
                    "body-cell-price_num",
                    r"""<q-td :props="props" class="font-semibold">{{ props.row.price_display }}</q-td>""",
                )
                table.add_slot(
                    "body-cell-status_label",
                    r"""
                    <q-td :props="props">
                        <q-badge
                            :color="props.row.status === 'available' ? 'positive' :
                                    props.row.status === 'occupied' ? 'negative' :
                                    props.row.status === 'cleaning' ? 'warning' : 'grey-7'"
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
                        <q-btn v-if="props.row.can_clean" flat dense round size="sm"
                               icon="cleaning_services" color="positive"
                               @click="$parent.$emit('clean', props.row.room_id)">
                            <q-tooltip>Xác nhận đã dọn xong</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_manage" flat dense round size="sm"
                               icon="edit" color="primary"
                               @click="$parent.$emit('edit', props.row.room_id)">
                            <q-tooltip>Cập nhật phòng</q-tooltip>
                        </q-btn>
                        <q-btn v-if="props.row.can_manage" flat dense round size="sm"
                               icon="delete" color="negative"
                               @click="$parent.$emit('delete', props.row.room_id)">
                            <q-tooltip>Xóa phòng</q-tooltip>
                        </q-btn>
                    </q-td>
                    """,
                )

                table.on("clean", lambda e: run_action(
                    lambda rid=str(e.args): hotel.mark_room_cleaned(rid),
                    user=user,
                    notify_success=f"Phòng {hotel.rooms.get(str(e.args)).room_number} đã dọn xong → Trống.",
                    topic=("rooms", "bookings"),
                ))
                table.on("edit", lambda e: _open_room_dialog(hotel.rooms.get(str(e.args))))

                def _on_delete(event) -> None:
                    rid = str(event.args)
                    target = hotel.rooms.get(rid)
                    active = hotel.bookings.active_for_room(rid)
                    warn = (
                        f" Phòng này đang có {len(active)} đặt phòng hiệu lực — hệ thống sẽ chặn xóa."
                        if active
                        else ""
                    )
                    open_confirm_dialog(
                        "Xóa phòng",
                        f"Bạn chắc chắn muốn xóa phòng {target.room_number} ({rid})?{warn}",
                        lambda: run_action(
                            lambda: hotel.delete_room(rid),
                            user=user,
                            notify_success=f"Đã xóa phòng {target.room_number} ({rid}).",
                            topic=("rooms", "bookings"),
                        ),
                        confirm_label="Xóa phòng",
                    )

                table.on("delete", _on_delete)

        _rooms_table()
        unsubs = [
            state.events.subscribe("rooms", _rooms_table.refresh),
            state.events.subscribe("bookings", _rooms_table.refresh),
        ]
        ui.context.client.on_disconnect(lambda: [fn() for fn in unsubs])

    return None
