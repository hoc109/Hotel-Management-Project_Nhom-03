"""Màn hình Dashboard tổng quan (``/``): KPI, biểu đồ ECharts, tác vụ nhanh và xuất CSV."""

from datetime import date

from fastapi.responses import RedirectResponse
from nicegui import ui

from hotel.managers.report_manager import ReportManager
from hotel.models.enums import Permission, RoomStatus
from hotel.utils.format_utils import format_date, format_money, format_percent
from hotel.web.auth_guard import require_login
from hotel.web.components import (
    open_add_service_dialog,
    open_booking_detail_dialog,
    open_booking_dialog,
    open_confirm_dialog,
    open_invoice_dialog,
    render_kpi_card,
)
from hotel.web.layout import render_layout
from hotel.web.state import get_state, run_action


def available_revenue_years(summary: dict) -> list[int]:
    """Trích xuất danh sách năm (tăng dần) từ ``summary['revenue_by_month']``."""
    years: set[int] = set()
    for month_label, _count, _revenue in summary.get("revenue_by_month", []):
        if "/" in month_label:
            year_part = month_label.rsplit("/", 1)[-1].strip()
            if year_part.isdigit():
                years.add(int(year_part))
    return sorted(years)


def build_revenue_chart_options(
    summary: dict,
    *,
    mode: str = "monthly",
    year: int | None = None,
) -> dict:
    """Tạo cấu hình ECharts (JSON-safe) cho biểu đồ doanh thu theo tháng hoặc 14 ngày."""
    empty_title = {
        "text": "Chưa có dữ liệu doanh thu",
        "left": "center",
        "top": "middle",
        "textStyle": {"color": "#94A3B8", "fontSize": 14, "fontWeight": "normal"},
    }

    if mode == "daily":
        daily: list[tuple[date, float]] = summary.get("revenue_daily", [])
        labels = [day.strftime("%d/%m") for day, _ in daily]
        values = [round(rev) for _, rev in daily]
        options: dict = {
            "backgroundColor": "transparent",
            "tooltip": {"trigger": "axis"},
            "grid": {
                "left": "3%",
                "right": "4%",
                "top": "14%",
                "bottom": "8%",
                "containLabel": True,
            },
            "xAxis": {
                "type": "category",
                "boundaryGap": False,
                "data": labels,
                "axisLabel": {"color": "#64748B"},
            },
            "yAxis": {
                "type": "value",
                "name": "VND",
                "nameTextStyle": {"color": "#64748B"},
                "axisLabel": {"color": "#64748B"},
                "splitLine": {"lineStyle": {"color": "rgba(148, 163, 184, 0.2)"}},
            },
            "series": [
                {
                    "name": "Doanh thu (VND)",
                    "type": "line",
                    "smooth": True,
                    "symbolSize": 7,
                    "data": values,
                    "itemStyle": {"color": "#2563EB"},
                    "lineStyle": {"width": 3, "color": "#2563EB"},
                    "areaStyle": {"color": "rgba(37, 99, 235, 0.16)"},
                }
            ],
        }
        if not labels:
            options["title"] = empty_title
        return options

    rows: list[tuple[str, int, float]] = summary.get("revenue_by_month", [])
    if year is not None:
        suffix = f"/{year}"
        rows = [item for item in rows if item[0].endswith(suffix)]

    labels = [label for label, _cnt, _rev in rows]
    values = [round(rev) for _label, _cnt, rev in rows]
    options = {
        "backgroundColor": "transparent",
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {
            "left": "3%",
            "right": "4%",
            "top": "14%",
            "bottom": "8%",
            "containLabel": True,
        },
        "xAxis": {
            "type": "category",
            "data": labels,
            "axisLabel": {"color": "#64748B"},
        },
        "yAxis": {
            "type": "value",
            "name": "VND",
            "nameTextStyle": {"color": "#64748B"},
            "axisLabel": {"color": "#64748B"},
            "splitLine": {"lineStyle": {"color": "rgba(148, 163, 184, 0.2)"}},
        },
        "series": [
            {
                "name": "Doanh thu (VND)",
                "type": "bar",
                "barMaxWidth": 44,
                "data": values,
                "itemStyle": {
                    "color": "#2563EB",
                    "borderRadius": [6, 6, 0, 0],
                },
            }
        ],
    }
    if not labels:
        options["title"] = empty_title
    return options


def build_room_type_chart_options(summary: dict, *, mode: str = "revenue") -> dict:
    """Tạo cấu hình ECharts (JSON-safe) phân bổ doanh thu hoặc công suất theo loại phòng."""
    if mode == "occupancy":
        rows: list[tuple[str, int, int, float]] = summary.get("occupancy_by_type", [])
        labels = [room_type for room_type, _occ, _total, _rate in rows]
        occupied_vals = [occ for _rt, occ, _total, _rate in rows]
        other_vals = [max(0, total - occ) for _rt, occ, total, _rate in rows]
        options: dict = {
            "backgroundColor": "transparent",
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "legend": {"bottom": 0, "textStyle": {"color": "#64748B"}},
            "grid": {
                "left": "4%",
                "right": "4%",
                "top": "12%",
                "bottom": "18%",
                "containLabel": True,
            },
            "xAxis": {
                "type": "category",
                "data": labels,
                "axisLabel": {"color": "#64748B"},
            },
            "yAxis": {
                "type": "value",
                "minInterval": 1,
                "axisLabel": {"color": "#64748B"},
                "splitLine": {"lineStyle": {"color": "rgba(148, 163, 184, 0.2)"}},
            },
            "series": [
                {
                    "name": "Đang ở",
                    "type": "bar",
                    "stack": "rooms",
                    "barMaxWidth": 42,
                    "itemStyle": {"color": "#E11D48"},
                    "data": occupied_vals,
                },
                {
                    "name": "Trống / Khác",
                    "type": "bar",
                    "stack": "rooms",
                    "barMaxWidth": 42,
                    "itemStyle": {"color": "#94A3B8", "borderRadius": [6, 6, 0, 0]},
                    "data": other_vals,
                },
            ],
        }
        if not rows:
            options["title"] = {
                "text": "Chưa có dữ liệu phòng",
                "left": "center",
                "top": "middle",
                "textStyle": {"color": "#94A3B8", "fontSize": 14, "fontWeight": "normal"},
            }
        return options

    rev_rows: list[tuple[str, int, float]] = [
        item for item in summary.get("revenue_by_type", []) if item[2] > 0
    ]
    pie_data = [{"name": room_type, "value": round(revenue)} for room_type, _cnt, revenue in rev_rows]
    options = {
        "backgroundColor": "transparent",
        "color": ["#2563EB", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899"],
        "tooltip": {"trigger": "item"},
        "legend": {"bottom": 0, "textStyle": {"color": "#64748B"}},
        "series": [
            {
                "name": "Doanh thu",
                "type": "pie",
                "radius": ["44%", "70%"],
                "center": ["50%", "44%"],
                "avoidLabelOverlap": True,
                "itemStyle": {
                    "borderRadius": 6,
                    "borderColor": "transparent",
                    "borderWidth": 2,
                },
                "label": {"show": True, "color": "#64748B", "formatter": "{b}: {d}%"},
                "data": pie_data,
            }
        ],
    }
    if not pie_data:
        options["title"] = {
            "text": "Chưa có dữ liệu doanh thu",
            "left": "center",
            "top": "middle",
            "textStyle": {"color": "#94A3B8", "fontSize": 14, "fontWeight": "normal"},
        }
    return options


@ui.page("/")
def dashboard_page() -> RedirectResponse | None:
    """Dashboard tổng quan: KPI, biểu đồ ECharts, tác vụ hôm nay và xuất CSV."""
    user, redirect = require_login("/")
    if redirect is not None or user is None:
        return redirect

    state = get_state()
    hotel = state.hotel
    chart_state: dict[str, str] = {
        "rev_mode": "monthly",
        "rev_year": "all",
        "type_mode": "revenue",
    }
    op_state: dict[str, str] = {"tab": "checkin"}

    with render_layout(
        "Dashboard tổng quan",
        "/",
        user,
        subtitle=f"Theo dõi vận hành và doanh thu hôm nay ({format_date(hotel.today())})",
    ):
        @ui.refreshable
        def _kpi_section() -> None:
            summary = hotel.reports.dashboard_summary(days=14)
            occ = summary["occupancy"]
            rev_today = summary["revenue_today"]
            rev_month = summary["revenue_month"]
            rev_all = summary["revenue_all"]

            with ui.element("div").classes(
                "grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 w-full"
            ):
                render_kpi_card(
                    "Công suất phòng",
                    f"{occ['occupied']}/{occ['total']} ({format_percent(occ['rate_total'])})",
                    subtitle=f"Trên phòng kinh doanh: {format_percent(occ['rate_operating'])}",
                    icon="hotel",
                    accent="rose",
                    on_click=lambda: ui.navigate.to("/rooms-grid"),
                )
                render_kpi_card(
                    "Phòng sẵn sàng",
                    f"{occ['available']} phòng trống",
                    subtitle=f"{occ['cleaning']} đang dọn · {occ['maintenance']} bảo trì",
                    icon="meeting_room",
                    accent="emerald",
                    on_click=lambda: ui.navigate.to("/rooms-grid"),
                )
                render_kpi_card(
                    "Hoạt động hôm nay",
                    f"{len(summary['check_ins_today'])} chờ nhận",
                    subtitle=(
                        f"{len(summary['staying_now'])} đang ở · "
                        f"{len(summary['check_outs_today'])} dự kiến trả"
                    ),
                    icon="today",
                    accent="amber",
                    on_click=lambda: ui.navigate.to("/bookings"),
                )
                render_kpi_card(
                    "Doanh thu tháng này",
                    format_money(rev_month["total"]),
                    subtitle=(
                        f"Hôm nay: {format_money(rev_today['total'])} · "
                        f"Tổng: {format_money(rev_all['total'])}"
                    ),
                    icon="payments",
                    accent="blue",
                    on_click=lambda: ui.navigate.to("/invoices"),
                )

        _kpi_section()

        def _set_chart(key: str, value: str) -> None:
            chart_state[key] = value
            _charts_section.refresh()

        @ui.refreshable
        def _charts_section() -> None:
            summary = hotel.reports.dashboard_summary(days=14)
            years = available_revenue_years(summary)
            year_options = {"all": "Tất cả năm"} | {str(y): f"Năm {y}" for y in years}
            if chart_state["rev_year"] not in year_options:
                chart_state["rev_year"] = "all"
            selected_year = (
                int(chart_state["rev_year"]) if chart_state["rev_year"] != "all" else None
            )

            with ui.element("div").classes("grid grid-cols-1 lg:grid-cols-12 gap-4 w-full"):
                with ui.card().classes("p-4 rounded-xl lg:col-span-7"):
                    with ui.row().classes("w-full items-center justify-between flex-wrap gap-2 mb-2"):
                        with ui.column().classes("gap-0"):
                            ui.label("Biểu đồ doanh thu").classes("text-base font-bold")
                            sub = (
                                "Thực thu theo tháng (từ các lượt đã trả phòng)"
                                if chart_state["rev_mode"] == "monthly"
                                else "Diễn biến thực thu 14 ngày gần nhất"
                            )
                            ui.label(sub).classes("text-xs text-slate-500 dark:text-slate-400")

                        with ui.row().classes("items-center gap-2 flex-wrap"):
                            if chart_state["rev_mode"] == "monthly" and years:
                                ui.select(
                                    year_options,
                                    value=chart_state["rev_year"],
                                    on_change=lambda e: _set_chart(
                                        "rev_year", str(e.value or "all")
                                    ),
                                ).props("outlined dense").classes("w-32")

                            for mode_key, mode_label in (
                                ("monthly", "Theo tháng"),
                                ("daily", "14 ngày"),
                            ):
                                active = chart_state["rev_mode"] == mode_key
                                props = "color=primary unelevated" if active else "outline color=primary"
                                ui.button(
                                    mode_label,
                                    on_click=lambda mk=mode_key: _set_chart("rev_mode", mk),
                                ).props(f"{props} dense no-caps size=sm")

                    ui.echart(
                        build_revenue_chart_options(
                            summary,
                            mode=chart_state["rev_mode"],
                            year=selected_year,
                        )
                    ).classes("w-full h-72")

                with ui.card().classes("p-4 rounded-xl lg:col-span-5"):
                    with ui.row().classes("w-full items-center justify-between flex-wrap gap-2 mb-2"):
                        with ui.column().classes("gap-0"):
                            ui.label("Phân bổ theo loại phòng").classes("text-base font-bold")
                            sub_rt = (
                                "Tỷ trọng doanh thu Tiêu chuẩn / Cao cấp / Suite"
                                if chart_state["type_mode"] == "revenue"
                                else "Số phòng đang ở so với phòng trống / khác"
                            )
                            ui.label(sub_rt).classes("text-xs text-slate-500 dark:text-slate-400")

                        with ui.row().classes("items-center gap-1.5"):
                            for mode_key, mode_label in (
                                ("revenue", "Doanh thu"),
                                ("occupancy", "Công suất"),
                            ):
                                active = chart_state["type_mode"] == mode_key
                                props = "color=primary unelevated" if active else "outline color=primary"
                                ui.button(
                                    mode_label,
                                    on_click=lambda mk=mode_key: _set_chart("type_mode", mk),
                                ).props(f"{props} dense no-caps size=sm")

                    ui.echart(
                        build_room_type_chart_options(
                            summary,
                            mode=chart_state["type_mode"],
                        )
                    ).classes("w-full h-72")

        _charts_section()

        def _guest_label(guest_id: str) -> str:
            guest = hotel.guests.find(guest_id)
            return f"{guest.full_name} ({guest_id})" if guest else guest_id

        @ui.refreshable
        def _operations_section() -> None:
            today = hotel.today()
            summary = hotel.reports.dashboard_summary(days=14)
            check_ins = summary["check_ins_today"]
            staying = summary["staying_now"]
            cleaning_rooms = [
                r for r in hotel.rooms.sort_rooms("number") if r.status == RoomStatus.CLEANING
            ]

            with ui.element("div").classes("grid grid-cols-1 lg:grid-cols-12 gap-4 w-full"):
                # Cột trái: 3 tab tác vụ nhanh hôm nay
                with ui.card().classes("p-4 rounded-xl lg:col-span-8"):
                    with ui.row().classes("w-full items-center justify-between flex-wrap gap-2 mb-2"):
                        with ui.column().classes("gap-0"):
                            ui.label("Tác vụ vận hành nhanh").classes("text-base font-bold")
                            ui.label(
                                "Xử lý nhận phòng, trả phòng và xác nhận dọn dẹp trực tiếp từ Dashboard"
                            ).classes("text-xs text-slate-500 dark:text-slate-400")
                        with ui.row().classes("items-center gap-2"):
                            ui.button(
                                "Đặt phòng mới",
                                icon="add",
                                on_click=lambda: open_booking_dialog(user),
                            ).props("color=primary unelevated dense size=sm")
                            ui.button(
                                "Sơ đồ phòng",
                                icon="grid_view",
                                on_click=lambda: ui.navigate.to("/rooms-grid"),
                            ).props("outline color=primary dense size=sm")

                    with ui.tabs(
                        value=op_state["tab"],
                        on_change=lambda e: op_state.update({"tab": str(e.value)}),
                    ).classes("w-full") as tabs:
                        tab_checkin = ui.tab(
                            "checkin",
                            label=f"Chờ nhận hôm nay ({len(check_ins)})",
                            icon="login",
                        )
                        tab_staying = ui.tab(
                            "staying",
                            label=f"Đang lưu trú ({len(staying)})",
                            icon="bed",
                        )
                        tab_cleaning = ui.tab(
                            "cleaning",
                            label=f"Đang dọn dẹp ({len(cleaning_rooms)})",
                            icon="cleaning_services",
                        )

                    with ui.tab_panels(tabs, value=op_state["tab"]).classes(
                        "w-full bg-transparent pt-2"
                    ):
                        with ui.tab_panel(tab_checkin).classes("p-0"):
                            if not check_ins:
                                with ui.row().classes(
                                    "w-full items-center gap-2 p-4 rounded-lg bg-slate-50 dark:bg-slate-800/60"
                                ):
                                    ui.icon("event_available", size="20px").classes("text-slate-400")
                                    ui.label("Không có lượt đặt nào chờ nhận phòng hôm nay.").classes(
                                        "text-sm text-slate-500 dark:text-slate-400"
                                    )
                            else:
                                ci_rows = [
                                    {
                                        "booking_id": b.booking_id,
                                        "guest_name": _guest_label(b.guest_id),
                                        "room_display": f"{b.room_number} ({b.room_type})",
                                        "stay_range": f"{format_date(b.check_in)} → {format_date(b.check_out)}",
                                        "amount_display": format_money(b.amount_due),
                                    }
                                    for b in check_ins
                                ]
                                ci_cols = [
                                    {"name": "booking_id", "label": "Mã ĐP", "field": "booking_id", "align": "left"},
                                    {"name": "guest_name", "label": "Khách hàng", "field": "guest_name", "align": "left"},
                                    {"name": "room_display", "label": "Phòng", "field": "room_display", "align": "left"},
                                    {"name": "stay_range", "label": "Lưu trú", "field": "stay_range", "align": "left"},
                                    {"name": "amount_display", "label": "Tạm tính", "field": "amount_display", "align": "right"},
                                    {"name": "actions", "label": "Thao tác", "field": "actions", "align": "right"},
                                ]
                                ci_table = ui.table(
                                    columns=ci_cols,
                                    rows=ci_rows,
                                    row_key="booking_id",
                                    pagination={"rowsPerPage": 5},
                                ).classes("w-full").props("flat bordered dense")
                                ci_table.add_slot(
                                    "body-cell-actions",
                                    r"""
                                    <q-td :props="props" class="q-gutter-xs">
                                        <q-btn flat dense round size="sm" icon="visibility" color="primary"
                                               @click="$parent.$emit('detail', props.row.booking_id)">
                                            <q-tooltip>Chi tiết</q-tooltip>
                                        </q-btn>
                                        <q-btn unelevated dense size="sm" icon="login" label="Nhận phòng" color="positive"
                                               @click="$parent.$emit('checkin', props.row.booking_id)" />
                                    </q-td>
                                    """,
                                )
                                ci_table.on("detail", lambda e: open_booking_detail_dialog(user, str(e.args)))
                                ci_table.on(
                                    "checkin",
                                    lambda e: run_action(
                                        lambda bid=str(e.args): hotel.check_in(bid),
                                        user=user,
                                        notify_success=f"Nhận phòng cho đơn {e.args} thành công.",
                                        topic=("bookings", "rooms"),
                                    ),
                                )

                        with ui.tab_panel(tab_staying).classes("p-0"):
                            if not staying:
                                with ui.row().classes(
                                    "w-full items-center gap-2 p-4 rounded-lg bg-slate-50 dark:bg-slate-800/60"
                                ):
                                    ui.icon("hotel", size="20px").classes("text-slate-400")
                                    ui.label("Hiện chưa có khách đang lưu trú.").classes(
                                        "text-sm text-slate-500 dark:text-slate-400"
                                    )
                            else:
                                st_rows = []
                                for b in staying:
                                    is_overdue = b.check_out < today
                                    is_due_today = b.check_out == today
                                    due_label = (
                                        "Quá hạn trả"
                                        if is_overdue
                                        else "Trả hôm nay"
                                        if is_due_today
                                        else f"Trả {format_date(b.check_out)}"
                                    )
                                    st_rows.append({
                                        "booking_id": b.booking_id,
                                        "guest_name": _guest_label(b.guest_id),
                                        "room_display": f"{b.room_number} ({b.room_type})",
                                        "due_label": due_label,
                                        "is_overdue": is_overdue,
                                        "is_due_today": is_due_today,
                                        "amount_display": format_money(b.amount_due),
                                    })
                                st_cols = [
                                    {"name": "booking_id", "label": "Mã ĐP", "field": "booking_id", "align": "left"},
                                    {"name": "guest_name", "label": "Khách hàng", "field": "guest_name", "align": "left"},
                                    {"name": "room_display", "label": "Phòng", "field": "room_display", "align": "left"},
                                    {"name": "due_label", "label": "Lịch trả", "field": "due_label", "align": "left"},
                                    {"name": "amount_display", "label": "Tạm tính", "field": "amount_display", "align": "right"},
                                    {"name": "actions", "label": "Thao tác", "field": "actions", "align": "right"},
                                ]
                                st_table = ui.table(
                                    columns=st_cols,
                                    rows=st_rows,
                                    row_key="booking_id",
                                    pagination={"rowsPerPage": 5},
                                ).classes("w-full").props("flat bordered dense")
                                st_table.add_slot(
                                    "body-cell-due_label",
                                    r"""
                                    <q-td :props="props">
                                        <q-badge
                                            :color="props.row.is_overdue ? 'negative' :
                                                    props.row.is_due_today ? 'warning' : 'info'"
                                            :label="props.row.due_label"
                                            class="q-px-sm q-py-xs"
                                        />
                                    </q-td>
                                    """,
                                )
                                st_table.add_slot(
                                    "body-cell-actions",
                                    r"""
                                    <q-td :props="props" class="q-gutter-xs">
                                        <q-btn flat dense round size="sm" icon="room_service" color="info"
                                               @click="$parent.$emit('service', props.row.booking_id)">
                                            <q-tooltip>Thêm dịch vụ</q-tooltip>
                                        </q-btn>
                                        <q-btn flat dense round size="sm" icon="receipt_long" color="indigo"
                                               @click="$parent.$emit('invoice', props.row.booking_id)">
                                            <q-tooltip>Xem hóa đơn</q-tooltip>
                                        </q-btn>
                                        <q-btn flat dense round size="sm" icon="logout" color="negative"
                                               @click="$parent.$emit('checkout', props.row.booking_id)">
                                            <q-tooltip>Trả phòng</q-tooltip>
                                        </q-btn>
                                    </q-td>
                                    """,
                                )
                                st_table.on(
                                    "service",
                                    lambda e: open_add_service_dialog(user, hotel.bookings.get(str(e.args))),
                                )
                                st_table.on(
                                    "invoice",
                                    lambda e: open_invoice_dialog(user, str(e.args)),
                                )

                                def _on_checkout(event) -> None:
                                    bid = str(event.args)
                                    b = hotel.bookings.get(bid)
                                    early = (
                                        " Lưu ý: khách trả sớm vẫn tính đủ số đêm đã đặt."
                                        if today < b.check_out
                                        else ""
                                    )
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
                                        notify_success=(
                                            f"Đã trả phòng {room_num}. "
                                            "Phòng chuyển sang 'Đang dọn dẹp'."
                                        ),
                                        topic=("bookings", "rooms"),
                                    )
                                    if ok and res is not None:
                                        open_invoice_dialog(user, bid)

                                st_table.on("checkout", _on_checkout)

                        with ui.tab_panel(tab_cleaning).classes("p-0"):
                            if not cleaning_rooms:
                                with ui.row().classes(
                                    "w-full items-center gap-2 p-4 rounded-lg bg-slate-50 dark:bg-slate-800/60"
                                ):
                                    ui.icon("verified", size="20px").classes("text-emerald-500")
                                    ui.label("Tất cả phòng đã được dọn dẹp sạch sẽ.").classes(
                                        "text-sm text-slate-500 dark:text-slate-400"
                                    )
                            else:
                                cl_rows = [
                                    {
                                        "room_id": r.room_id,
                                        "room_number": r.room_number,
                                        "room_type": r.get_room_type(),
                                        "extra_info": r.get_extra_info(),
                                    }
                                    for r in cleaning_rooms
                                ]
                                cl_cols = [
                                    {"name": "room_number", "label": "Phòng", "field": "room_number", "align": "left"},
                                    {"name": "room_id", "label": "Mã phòng", "field": "room_id", "align": "left"},
                                    {"name": "room_type", "label": "Loại", "field": "room_type", "align": "left"},
                                    {"name": "extra_info", "label": "Đặc điểm", "field": "extra_info", "align": "left"},
                                    {"name": "actions", "label": "Thao tác", "field": "actions", "align": "right"},
                                ]
                                cl_table = ui.table(
                                    columns=cl_cols,
                                    rows=cl_rows,
                                    row_key="room_id",
                                    pagination={"rowsPerPage": 5},
                                ).classes("w-full").props("flat bordered dense")
                                cl_table.add_slot(
                                    "body-cell-actions",
                                    r"""
                                    <q-td :props="props">
                                        <q-btn unelevated dense size="sm" icon="cleaning_services"
                                               label="Đã dọn xong → Trống" color="positive"
                                               @click="$parent.$emit('cleaned', props.row.room_id)" />
                                    </q-td>
                                    """,
                                )
                                cl_table.on(
                                    "cleaned",
                                    lambda e: run_action(
                                        lambda rid=str(e.args): hotel.mark_room_cleaned(rid),
                                        user=user,
                                        notify_success=f"Phòng {e.args} đã dọn xong và sẵn sàng đón khách.",
                                        topic=("rooms", "bookings"),
                                    ),
                                )

                # Cột phải: Xuất báo cáo CSV (phân quyền Admin)
                with ui.card().classes("p-4 rounded-xl lg:col-span-4 flex flex-col justify-between gap-3"):
                    with ui.column().classes("w-full gap-3"):
                        with ui.row().classes("items-center gap-2"):
                            ui.icon("file_download", size="22px").classes("text-blue-600")
                            ui.label("Xuất báo cáo CSV").classes("text-base font-bold")

                        ui.label(
                            "Xuất tệp CSV chuẩn UTF-8 BOM (mở trực tiếp bằng Microsoft Excel không lỗi tiếng Việt)."
                        ).classes("text-xs text-slate-500 dark:text-slate-400")

                        if user.has_permission(Permission.EXPORT_REPORTS):
                            def _export_csv(kind: str) -> None:
                                ok, path = run_action(
                                    lambda k=kind: hotel.export_csv(k),
                                    user=user,
                                    notify_success=f"Đã xuất CSV: {ReportManager.EXPORT_KINDS[kind]}.",
                                )
                                if ok and path is not None:
                                    ui.download.file(path, filename=path.name)

                            csv_buttons = (
                                ("rooms", "Xuất CSV Danh sách phòng", "meeting_room", "primary"),
                                ("bookings", "Xuất CSV Đặt phòng", "calendar_month", "secondary"),
                                ("revenue", "Xuất CSV Doanh thu", "bar_chart", "positive"),
                            )
                            with ui.column().classes("w-full gap-2 mt-1"):
                                for kind, btn_label, icon_name, btn_color in csv_buttons:
                                    ui.button(
                                        btn_label,
                                        icon=icon_name,
                                        on_click=lambda k=kind: _export_csv(k),
                                    ).props(f"outline color={btn_color} no-caps").classes("w-full justify-start")
                        else:
                            with ui.row().classes(
                                "w-full items-start gap-2.5 p-3 rounded-lg "
                                "bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800"
                            ):
                                ui.icon("lock", size="18px").classes("text-amber-600 mt-0.5")
                                ui.label(
                                    "Chức năng xuất báo cáo CSV chỉ dành cho Quản trị viên (Admin)."
                                ).classes("text-xs text-amber-800 dark:text-amber-200")

                    ui.label("Thư mục lưu cục bộ: exports/").classes(
                        "text-[11px] text-slate-400 dark:text-slate-500"
                    )

        _operations_section()

        def _refresh_all() -> None:
            _kpi_section.refresh()
            _charts_section.refresh()
            _operations_section.refresh()

        unsubs = [
            state.events.subscribe("rooms", _refresh_all),
            state.events.subscribe("bookings", _refresh_all),
            state.events.subscribe("guests", _refresh_all),
            state.events.subscribe("services", _refresh_all),
        ]
        ui.context.client.on_disconnect(lambda: [fn() for fn in unsubs])

    return None
