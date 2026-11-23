"""Hộp thoại xem trước, in và tải hóa đơn chi tiết (.txt / .pdf)."""

import html
import json

from nicegui import ui

from hotel.models.booking import Booking
from hotel.models.enums import BookingStatus
from hotel.models.guest import Guest
from hotel.models.invoice import HOTEL_NAME, Invoice
from hotel.models.room import Room
from hotel.models.user import User
from hotel.utils.format_utils import format_date, format_money, format_percent
from hotel.web.state import get_state, run_action


def _room_breakdown(booking: Booking, room: Room | None) -> list[tuple[str, float]]:
    """Chi tiết tiền phòng (giữ giá chốt nếu đơn đã đặt trước khi đổi giá)."""
    breakdown = room.cost_breakdown(booking.nights) if room else []
    if abs(sum(amount for _, amount in breakdown) - booking.room_cost) > 0.5:
        return [(f"Tiền phòng {booking.nights} đêm (giá chốt khi đặt)", booking.room_cost)]
    return breakdown


def _build_printable_html(
    invoice: Invoice,
    booking: Booking,
    guest: Guest | None,
    breakdown: list[tuple[str, float]],
    discount_details: list[tuple[str, float]],
) -> str:
    """Tạo tài liệu HTML gọn sạch phục vụ hộp thoại In của trình duyệt."""
    title = ("HÓA ĐƠN THANH TOÁN" if booking.status == BookingStatus.CHECKED_OUT
             else "HÓA ĐƠN TẠM TÍNH")
    guest_name = html.escape(guest.full_name if guest else booking.guest_id)
    guest_phone = html.escape(guest.phone if guest else "-")
    room_rows = "".join(
        f"<tr><td>{html.escape(label)}</td><td class='r'>{html.escape(format_money(amt))}</td></tr>"
        for label, amt in breakdown
    )
    discount_rows = ""
    if booking.discount_amount > 0:
        details_html = "".join(
            f"<tr class='sub'><td>- {html.escape(name)} ({html.escape(format_percent(rate))})</td><td></td></tr>"
            for name, rate in discount_details
        )
        discount_rows = (
            details_html
            + f"<tr class='bold'><td>Giảm giá ({html.escape(format_percent(booking.discount_rate))})</td>"
              f"<td class='r'>-{html.escape(format_money(booking.discount_amount))}</td></tr>"
        )
    if booking.services:
        svc_rows = "".join(
            f"<tr><td>{html.escape(format_date(u.used_on))}</td>"
            f"<td>{html.escape(u.service_name)}</td>"
            f"<td class='c'>{u.quantity}</td>"
            f"<td class='r'>{html.escape(format_money(u.unit_price))}</td>"
            f"<td class='r'>{html.escape(format_money(u.subtotal))}</td></tr>"
            for u in booking.services
        )
    else:
        svc_rows = "<tr><td colspan='5' class='muted'>(Không sử dụng dịch vụ phát sinh)</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><title>{html.escape(invoice.invoice_id)}</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 28px; color: #0f172a; font-size: 13px; }}
  h1 {{ margin: 0; font-size: 18px; text-align: center; }}
  h2 {{ margin: 4px 0 14px; font-size: 15px; text-align: center; color: #1d4ed8; }}
  .meta {{ width: 100%; margin-bottom: 14px; border-collapse: collapse; }}
  .meta td {{ padding: 3px 0; }}
  table.box {{ width: 100%; border-collapse: collapse; margin: 8px 0 14px; }}
  table.box th, table.box td {{ border-bottom: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; }}
  table.box th {{ background: #f1f5f9; }}
  .r {{ text-align: right !important; }} .c {{ text-align: center !important; }}
  .bold {{ font-weight: 700; }} .sub {{ color: #475569; font-size: 12px; }}
  .muted {{ color: #64748b; font-style: italic; }}
  .total {{ background: #e2e8f0; padding: 10px 12px; font-size: 15px; font-weight: 700;
            display: flex; justify-content: space-between; border: 1px solid #94a3b8; }}
  .thanks {{ text-align: center; margin-top: 18px; color: #475569; }}
</style></head><body>
  <h1>{html.escape(HOTEL_NAME)}</h1>
  <h2>{html.escape(title)}</h2>
  <table class="meta">
    <tr><td><b>Số hóa đơn:</b> {html.escape(invoice.invoice_id)}</td>
        <td><b>Trạng thái:</b> {html.escape(booking.status.label)}</td></tr>
    <tr><td><b>Khách hàng:</b> {guest_name} ({html.escape(booking.guest_id)})</td>
        <td><b>SĐT:</b> {guest_phone}</td></tr>
    <tr><td><b>Phòng:</b> {html.escape(booking.room_number)} ({html.escape(booking.room_id)}) - {html.escape(booking.room_type)}</td>
        <td><b>Lưu trú:</b> {html.escape(format_date(booking.check_in))} → {html.escape(format_date(booking.check_out))} ({booking.nights} đêm)</td></tr>
  </table>
  <table class="box">
    <thead><tr><th>1. Chi tiết tiền phòng</th><th class="r">Thành tiền</th></tr></thead>
    <tbody>
      {room_rows}
      <tr class="bold"><td>Cộng tiền phòng</td><td class="r">{html.escape(format_money(booking.room_cost))}</td></tr>
      {discount_rows}
    </tbody>
  </table>
  <table class="box">
    <thead><tr><th>Ngày</th><th>2. Dịch vụ phát sinh</th><th class="c">SL</th><th class="r">Đơn giá</th><th class="r">Thành tiền</th></tr></thead>
    <tbody>
      {svc_rows}
      <tr class="bold"><td colspan="4">Cộng dịch vụ phát sinh</td><td class="r">{html.escape(format_money(booking.service_total))}</td></tr>
    </tbody>
  </table>
  <div class="total"><span>TỔNG THANH TOÁN</span><span>{html.escape(format_money(booking.amount_due))}</span></div>
  <p class="thanks">Cảm ơn quý khách và hẹn gặp lại!</p>
</body></html>"""


def open_invoice_dialog(user: User, booking_id: str) -> ui.dialog | None:
    """Mở hộp thoại xem chi tiết hóa đơn và tải `.txt` / `.pdf` / In."""
    hotel = get_state().hotel
    if booking_id not in [b.booking_id for b in hotel.bookings.exportable_bookings()]:
        ui.notify("Không thể xem hóa đơn cho đặt phòng không tồn tại hoặc đã hủy.",
                  type="negative", position="top-right")
        return None

    booking = hotel.bookings.get(booking_id)
    guest = hotel.guests.find(booking.guest_id)
    room = hotel.rooms.find(booking.room_id)
    invoice = hotel.build_invoice(booking.booking_id)
    breakdown = _room_breakdown(booking, room)
    discount_details = hotel.bookings.discount_details(booking)
    title = ("HÓA ĐƠN THANH TOÁN" if booking.status == BookingStatus.CHECKED_OUT
             else "HÓA ĐƠN TẠM TÍNH")

    with ui.dialog() as dialog, ui.card().classes("w-full max-w-2xl p-5 md:p-6"):
        with ui.row().classes("w-full items-center justify-between"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("receipt_long", size="26px").classes("text-blue-600")
                with ui.column().classes("gap-0"):
                    ui.label(f"{title} · {invoice.invoice_id}").classes("text-lg font-bold")
                    ui.label(f"Đặt phòng {booking.booking_id} ({booking.status.label})").classes(
                        "text-xs text-slate-500"
                    )
            ui.button(icon="close", on_click=dialog.close).props("flat round dense")

        with ui.tabs().classes("w-full mt-2") as tabs:
            tab_visual = ui.tab("Bản trình bày", icon="description")
            tab_text = ui.tab("Bản văn bản (.txt)", icon="article")

        with ui.tab_panels(tabs, value=tab_visual).classes("w-full"):
            with ui.tab_panel(tab_visual).classes("p-0 pt-3 gap-3"):
                with ui.element("div").classes(
                    "grid grid-cols-1 sm:grid-cols-2 gap-2 p-3 rounded-xl "
                    "bg-slate-50 dark:bg-slate-800/70 text-sm"
                ):
                    ui.label(f"Khách hàng: {guest.full_name if guest else booking.guest_id}")
                    ui.label(f"SĐT: {guest.phone if guest else '-'}")
                    ui.label(f"Phòng: {booking.room_number} ({booking.room_type})")
                    ui.label(
                        f"Lưu trú: {format_date(booking.check_in)} → "
                        f"{format_date(booking.check_out)} ({booking.nights} đêm)"
                    )

                ui.label("1. Chi tiết tiền phòng & phụ phí").classes("text-sm font-bold mt-2")
                with ui.column().classes(
                    "w-full gap-1 border border-slate-200 dark:border-slate-700 rounded-xl p-3"
                ):
                    for label, amount in breakdown:
                        with ui.row().classes("w-full justify-between text-sm"):
                            ui.label(label)
                            ui.label(format_money(amount)).classes("font-medium")
                    ui.separator().classes("my-1")
                    with ui.row().classes("w-full justify-between text-sm font-bold"):
                        ui.label("Cộng tiền phòng")
                        ui.label(format_money(booking.room_cost))
                    if booking.discount_amount > 0:
                        for name, rate in discount_details:
                            ui.label(f"• {name}: {format_percent(rate)}").classes(
                                "text-xs text-emerald-700 dark:text-emerald-400 pl-2"
                            )
                        with ui.row().classes(
                            "w-full justify-between text-sm font-semibold text-emerald-700 dark:text-emerald-400"
                        ):
                            ui.label(f"Giảm giá ({format_percent(booking.discount_rate)})")
                            ui.label(f"-{format_money(booking.discount_amount)}")

                ui.label("2. Dịch vụ phát sinh").classes("text-sm font-bold mt-2")
                if booking.services:
                    svc_cols = [
                        {"name": "date", "label": "Ngày", "field": "date", "align": "left"},
                        {"name": "name", "label": "Dịch vụ", "field": "name", "align": "left"},
                        {"name": "qty", "label": "SL", "field": "qty", "align": "center"},
                        {"name": "price", "label": "Đơn giá", "field": "price", "align": "right"},
                        {"name": "sub", "label": "Thành tiền", "field": "sub", "align": "right"},
                    ]
                    svc_rows = [
                        {
                            "date": format_date(u.used_on),
                            "name": u.service_name,
                            "qty": u.quantity,
                            "price": format_money(u.unit_price),
                            "sub": format_money(u.subtotal),
                        }
                        for u in booking.services
                    ]
                    ui.table(columns=svc_cols, rows=svc_rows).classes("w-full").props(
                        "flat bordered dense hide-bottom"
                    )
                else:
                    ui.label("(Không sử dụng dịch vụ phát sinh)").classes(
                        "text-sm italic text-slate-500 px-3 py-2 border border-slate-200 "
                        "dark:border-slate-700 rounded-xl"
                    )

                with ui.row().classes("w-full justify-between text-sm font-semibold px-1"):
                    ui.label("Cộng dịch vụ phát sinh")
                    ui.label(format_money(booking.service_total))

                with ui.row().classes(
                    "w-full justify-between items-center p-3.5 rounded-xl "
                    "bg-blue-50 dark:bg-blue-950/60 border border-blue-200 dark:border-blue-800 mt-1"
                ):
                    ui.label("TỔNG THANH TOÁN").classes("text-base font-bold text-blue-800 dark:text-blue-200")
                    ui.label(format_money(booking.amount_due)).classes(
                        "text-xl font-extrabold text-blue-700 dark:text-blue-300"
                    )

            with ui.tab_panel(tab_text).classes("p-0 pt-3"):
                ui.label(invoice.render()).classes(
                    "w-full p-4 rounded-xl bg-slate-50 dark:bg-slate-900 border "
                    "border-slate-200 dark:border-slate-700 text-xs overflow-x-auto"
                ).style("white-space: pre; font-family: 'Consolas', 'Courier New', monospace;")

        def _download_txt() -> None:
            ok, res = run_action(
                lambda: hotel.export_invoice(booking.booking_id),
                user=user,
                notify_success=f"Đã lưu & tải {invoice.invoice_id}.txt",
            )
            if ok and res is not None:
                _, path = res
                ui.download.file(path, filename=path.name)

        def _download_pdf() -> None:
            ok, res = run_action(
                lambda: hotel.export_invoice_pdf(booking.booking_id),
                user=user,
                notify_success=f"Đã lưu & tải {invoice.invoice_id}.pdf",
            )
            if ok and res is not None:
                _, path = res
                ui.download.file(path, filename=path.name)

        def _print_invoice() -> None:
            doc_html = _build_printable_html(invoice, booking, guest, breakdown, discount_details)
            js = (
                "const w = window.open('', '_blank', 'width=820,height=900');"
                f"if (w) {{ w.document.open(); w.document.write({json.dumps(doc_html)}); "
                "w.document.close(); w.focus(); setTimeout(() => w.print(), 250); }"
            )
            ui.run_javascript(js)

        with ui.row().classes("w-full justify-between items-center flex-wrap gap-2 mt-4 pt-2 border-t"):
            ui.button("Đóng", on_click=dialog.close).props("flat color=grey")
            with ui.row().classes("gap-2 flex-wrap"):
                ui.button("In hóa đơn", icon="print", on_click=_print_invoice).props("outline color=primary")
                ui.button("Tải .txt", icon="description", on_click=_download_txt).props("outline color=secondary")
                ui.button("Tải .pdf", icon="picture_as_pdf", on_click=_download_pdf).props(
                    "color=primary unelevated"
                )

    dialog.open()
    return dialog
