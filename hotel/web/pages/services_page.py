"""Màn hình Danh mục Dịch vụ phát sinh (``/services``)."""

from fastapi.responses import RedirectResponse
from nicegui import ui

from hotel.managers.hotel_manager import HotelManager
from hotel.models.enums import Permission
from hotel.models.service import Service
from hotel.utils.format_utils import format_money
from hotel.utils.text_utils import fuzzy_contains
from hotel.web.auth_guard import require_login
from hotel.web.components import open_confirm_dialog
from hotel.web.layout import render_layout
from hotel.web.state import get_state, run_action


def filter_services(hotel: HotelManager, *, keyword: str = "") -> list[Service]:
    """Lọc danh mục dịch vụ theo mã, tên không dấu hoặc đơn vị tính."""
    kw = keyword.strip()
    items = hotel.services.sort_by(lambda s: s.service_id)
    if not kw:
        return items
    return [
        s for s in items
        if fuzzy_contains(s.service_id, kw)
        or fuzzy_contains(s.name, kw)
        or fuzzy_contains(s.unit, kw)
    ]


@ui.page("/services")
def services_page() -> RedirectResponse | None:
    """Danh mục dịch vụ phát sinh: xem, tìm kiếm và CRUD (chỉ Quản trị viên)."""
    user, redirect = require_login("/services")
    if redirect is not None or user is None:
        return redirect

    state = get_state()
    hotel = state.hotel
    can_manage = user.has_permission(Permission.MANAGE_SERVICES)
    filters = {"keyword": ""}

    def _open_service_dialog(service: Service | None = None) -> None:
        is_edit = service is not None
        with ui.dialog() as dlg, ui.card().classes("w-full max-w-md p-5"):
            with ui.row().classes("w-full items-center justify-between mb-2"):
                ui.label(
                    f"Cập nhật dịch vụ {service.service_id}" if is_edit else "Thêm dịch vụ mới"
                ).classes("text-lg font-bold")
                ui.button(icon="close", on_click=dlg.close).props("flat round dense")

            id_in = ui.input(
                "Mã dịch vụ",
                value=service.service_id if service else hotel.services.next_id("S"),
            ).props(f"outlined dense{' readonly' if is_edit else ''}").classes("w-full")
            name_in = ui.input(
                "Tên dịch vụ",
                value=service.name if service else "",
            ).props("outlined dense autofocus").classes("w-full mt-2")
            price_in = ui.number(
                "Đơn giá (VNĐ)",
                value=service.price if service else 50_000,
                min=1,
                step=10_000,
                format="%.0f",
            ).props("outlined dense").classes("w-full mt-2")
            unit_in = ui.input(
                "Đơn vị tính",
                value=service.unit if service else "lần",
            ).props("outlined dense").classes("w-full mt-2")

            def _save() -> None:
                price_val = price_in.value if price_in.value is not None else 0
                if is_edit and service is not None:
                    ok, updated = run_action(
                        lambda: hotel.update_service(
                            service.service_id,
                            name=name_in.value or "",
                            price=price_val,
                            unit=unit_in.value or "",
                        ),
                        user=user,
                        notify_success=f"Đã cập nhật dịch vụ {service.service_id}.",
                        topic="services",
                    )
                    if ok and updated is not None:
                        dlg.close()
                else:
                    ok, created = run_action(
                        lambda: hotel.add_service(
                            Service(
                                id_in.value or "",
                                name_in.value or "",
                                price_val,
                                unit_in.value or "",
                            )
                        ),
                        user=user,
                        notify_success=f"Đã thêm dịch vụ {(name_in.value or '').strip()}.",
                        topic="services",
                    )
                    if ok and created is not None:
                        dlg.close()

            with ui.row().classes("w-full justify-end gap-2 mt-4"):
                ui.button("Hủy", on_click=dlg.close).props("flat color=grey")
                ui.button("Lưu" if is_edit else "Thêm dịch vụ", icon="save", on_click=_save).props(
                    "color=primary unelevated"
                )
        dlg.open()

    with render_layout(
        "Danh mục dịch vụ",
        "/services",
        user,
        subtitle="Quản lý các dịch vụ phát sinh (Minibar, Giặt ủi, Ăn sáng, Spa...)",
    ):
        if not can_manage:
            with ui.row().classes(
                "w-full items-center gap-2 px-4 py-2.5 rounded-xl "
                "bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 "
                "text-amber-800 dark:text-amber-300 text-sm"
            ):
                ui.icon("lock", size="18px")
                ui.label(
                    "Chế độ Chỉ xem: tài khoản Lễ tân không được thêm/sửa/xóa danh mục dịch vụ "
                    "(vẫn có thể thêm dịch vụ cho khách đang lưu trú)."
                )

        with ui.card().classes("w-full p-4 rounded-xl"):
            with ui.row().classes("w-full items-center justify-between flex-wrap gap-3"):
                kw_in = ui.input(
                    "Tìm kiếm dịch vụ",
                    placeholder="Mã DV, tên dịch vụ hoặc đơn vị tính...",
                    on_change=lambda e: _set_kw(e.value or ""),
                ).props("outlined dense clearable").classes("w-full sm:w-80")
                kw_in.add_slot("prepend", '<q-icon name="search" />')

                if can_manage:
                    ui.button(
                        "Thêm dịch vụ",
                        icon="add",
                        on_click=lambda: _open_service_dialog(),
                    ).props("color=primary unelevated")

        def _set_kw(val: str) -> None:
            filters["keyword"] = val
            _services_table.refresh()

        @ui.refreshable
        def _services_table() -> None:
            items = filter_services(hotel, keyword=filters["keyword"])
            rows = [
                {
                    "service_id": s.service_id,
                    "name": s.name,
                    "price_num": s.price,
                    "price_display": format_money(s.price),
                    "unit": s.unit,
                }
                for s in items
            ]
            columns = [
                {"name": "service_id", "label": "Mã DV", "field": "service_id", "align": "left", "sortable": True},
                {"name": "name", "label": "Tên dịch vụ", "field": "name", "align": "left", "sortable": True},
                {"name": "price_num", "label": "Đơn giá", "field": "price_num", "align": "right", "sortable": True},
                {"name": "unit", "label": "Đơn vị tính", "field": "unit", "align": "left", "sortable": True},
            ]
            if can_manage:
                columns.append({"name": "actions", "label": "Thao tác", "field": "actions", "align": "right"})

            with ui.card().classes("w-full p-4 rounded-xl"):
                ui.label(f"Danh mục dịch vụ ({len(rows)} dịch vụ)").classes("text-sm font-semibold mb-2")
                table = ui.table(
                    columns=columns,
                    rows=rows,
                    row_key="service_id",
                    pagination={"rowsPerPage": 10, "sortBy": "service_id", "descending": False},
                ).classes("w-full").props("flat bordered")

                table.add_slot(
                    "body-cell-price_num",
                    r"""<q-td :props="props" class="font-semibold">{{ props.row.price_display }}</q-td>""",
                )
                if can_manage:
                    table.add_slot(
                        "body-cell-actions",
                        r"""
                        <q-td :props="props" class="q-gutter-xs">
                            <q-btn flat dense round size="sm" icon="edit" color="primary"
                                   @click="$parent.$emit('edit', props.row.service_id)">
                                <q-tooltip>Cập nhật</q-tooltip>
                            </q-btn>
                            <q-btn flat dense round size="sm" icon="delete" color="negative"
                                   @click="$parent.$emit('delete', props.row.service_id)">
                                <q-tooltip>Xóa dịch vụ</q-tooltip>
                            </q-btn>
                        </q-td>
                        """,
                    )
                    table.on("edit", lambda e: _open_service_dialog(hotel.services.get(str(e.args))))

                    def _on_delete(event) -> None:
                        sid = str(event.args)
                        target = hotel.services.get(sid)
                        open_confirm_dialog(
                            "Xóa dịch vụ",
                            f"Xóa dịch vụ '{target.name}' ({sid}) khỏi danh mục? "
                            "Các hóa đơn cũ vẫn giữ nguyên tên và đơn giá tại thời điểm sử dụng.",
                            lambda: run_action(
                                lambda: hotel.delete_service(sid),
                                user=user,
                                notify_success=f"Đã xóa dịch vụ {target.name}.",
                                topic="services",
                            ),
                            confirm_label="Xóa dịch vụ",
                        )

                    table.on("delete", _on_delete)

        _services_table()
        unsub = state.events.subscribe("services", _services_table.refresh)
        ui.context.client.on_disconnect(unsub)

    return None
