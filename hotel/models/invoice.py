"""Hóa đơn thanh toán khi trả phòng (chức năng mở rộng): xuất dạng .txt và .pdf."""

from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from hotel.models.booking import Booking
from hotel.models.enums import BookingStatus
from hotel.models.guest import Guest
from hotel.models.room import Room
from hotel.utils.exceptions import StorageError
from hotel.utils.format_utils import format_date, format_money, format_percent

HOTEL_NAME = "KHÁCH SẠN PYTHON HOTEL"
WIDTH = 64

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_FONT_SEARCH_DIRS = [
    _PROJECT_ROOT / "assets" / "fonts",
    Path(r"C:\Windows\Fonts"),
    Path("/usr/share/fonts/truetype/dejavu"),
]
_FONT_CANDIDATES = [
    ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ("Roboto-Regular.ttf", "Roboto-Bold.ttf"),
    ("arial.ttf", "arialbd.ttf"),
    ("segoeui.ttf", "segoeuib.ttf"),
    ("tahoma.ttf", "tahomabd.ttf"),
]


def _resolve_unicode_fonts() -> tuple[Path, Path]:
    """Tìm cặp font TrueType Unicode (thường, đậm) để xuất PDF tiếng Việt."""
    for folder in _FONT_SEARCH_DIRS:
        if not folder.is_dir():
            continue
        for regular_name, bold_name in _FONT_CANDIDATES:
            regular = folder / regular_name
            if regular.is_file():
                bold = folder / bold_name
                return regular, (bold if bold.is_file() else regular)
    raise StorageError(
        "Không tìm thấy font Unicode (.ttf) để xuất hóa đơn PDF tiếng Việt. "
        "Hãy đặt DejaVuSans.ttf / Roboto-Regular.ttf vào thư mục assets/fonts/."
    )


class Invoice:
    """Tạo nội dung hóa đơn chi tiết và lưu ra file ``.txt`` hoặc ``.pdf``."""

    def __init__(self, booking: Booking, guest: Guest | None, room: Room | None,
                 discount_details: list[tuple[str, float]] | None = None,
                 issued_at: datetime | None = None) -> None:
        self.__booking = booking
        self.__guest = guest
        self.__room = room
        self.__discount_details = discount_details or []
        self.__issued_at = issued_at or datetime.now()

    @property
    def invoice_id(self) -> str:
        return f"INV-{self.__booking.booking_id}"

    @staticmethod
    def _line(label: str, amount: float) -> str:
        """Một dòng: nhãn bên trái, số tiền căn phải."""
        money = format_money(amount)
        width = max(1, WIDTH - len(money) - 1)
        return f"{label:<{width}} {money}"

    def _room_breakdown(self) -> list[tuple[str, float]]:
        """Chi tiết tiền phòng (đa hình theo loại phòng, giữ giá chốt khi đặt)."""
        b = self.__booking
        breakdown = self.__room.cost_breakdown(b.nights) if self.__room else []
        if abs(sum(amount for _, amount in breakdown) - b.room_cost) > 0.5:
            return [(f"Tiền phòng {b.nights} đêm (giá chốt khi đặt)", b.room_cost)]
        return breakdown

    def _title(self) -> str:
        return ("HÓA ĐƠN THANH TOÁN" if self.__booking.status == BookingStatus.CHECKED_OUT
                else "HÓA ĐƠN TẠM TÍNH")

    def render(self) -> str:
        """Trả về toàn bộ nội dung hóa đơn dạng văn bản."""
        b = self.__booking
        sep, thin = "=" * WIDTH, "-" * WIDTH
        guest_name = self.__guest.full_name if self.__guest else b.guest_id
        guest_phone = self.__guest.phone if self.__guest else "-"
        lines = [
            sep,
            HOTEL_NAME.center(WIDTH),
            self._title().center(WIDTH),
            sep,
            f"Số hóa đơn : {self.invoice_id}",
            f"Ngày lập   : {self.__issued_at.strftime('%d/%m/%Y %H:%M')}",
            f"Khách hàng : {guest_name} ({b.guest_id}) - SĐT: {guest_phone}",
            f"Phòng      : {b.room_number} ({b.room_id}) - Loại: {b.room_type}",
            f"Lưu trú    : {format_date(b.check_in)} → {format_date(b.check_out)} ({b.nights} đêm)",
            thin,
            "TIỀN PHÒNG",
        ]
        lines += [self._line(f"  {label}", amount) for label, amount in self._room_breakdown()]
        lines.append(self._line("  Cộng tiền phòng", b.room_cost))
        if b.discount_amount > 0:
            for name, rate in self.__discount_details:
                lines.append(f"  - {name}: {format_percent(rate)}")
            lines.append(self._line(f"  Giảm giá ({format_percent(b.discount_rate)})",
                                    -b.discount_amount))
        lines += [thin, "DỊCH VỤ PHÁT SINH"]
        if b.services:
            for usage in b.services:
                label = (f"  {format_date(usage.used_on)} {usage.service_name} "
                         f"{usage.quantity} × {format_money(usage.unit_price)}")
                lines.append(self._line(label, usage.subtotal))
        else:
            lines.append("  (Không sử dụng dịch vụ)")
        lines.append(self._line("  Cộng dịch vụ", b.service_total))
        lines += [sep, self._line("TỔNG THANH TOÁN", b.amount_due), sep,
                  "Cảm ơn quý khách và hẹn gặp lại!".center(WIDTH)]
        return "\n".join(lines)

    def to_pdf_bytes(self) -> bytes:
        """Tạo hóa đơn PDF hỗ trợ đầy đủ tiếng Việt Unicode."""
        regular_font, bold_font = _resolve_unicode_fonts()
        b = self.__booking
        guest_name = self.__guest.full_name if self.__guest else b.guest_id
        guest_phone = self.__guest.phone if self.__guest else "-"

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_margins(15, 15, 15)
        pdf.add_page()
        pdf.add_font("VNFont", "", str(regular_font))
        pdf.add_font("VNFont", "B", str(bold_font))

        # Tiêu đề
        pdf.set_font("VNFont", "B", 16)
        pdf.cell(0, 9, HOTEL_NAME, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("VNFont", "B", 13)
        pdf.cell(0, 8, self._title(), align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
        pdf.line(15, pdf.get_y(), 195, pdf.get_y())
        pdf.ln(4)

        # Thông tin chung
        info_rows = [
            ("Số hóa đơn:", self.invoice_id),
            ("Ngày lập:", self.__issued_at.strftime("%d/%m/%Y %H:%M")),
            ("Khách hàng:", f"{guest_name} ({b.guest_id}) - SĐT: {guest_phone}"),
            ("Phòng:", f"{b.room_number} ({b.room_id}) - Loại: {b.room_type}"),
            ("Lưu trú:", f"{format_date(b.check_in)} -> {format_date(b.check_out)} "
                         f"({b.nights} đêm)"),
            ("Trạng thái:", b.status.label),
        ]
        for label, value in info_rows:
            pdf.set_font("VNFont", "B", 10)
            pdf.cell(32, 6.5, label)
            pdf.set_font("VNFont", "", 10)
            pdf.cell(0, 6.5, value, new_x="LMARGIN", new_y="NEXT")

        # Tiền phòng & phụ phí
        pdf.ln(3)
        pdf.set_fill_color(240, 244, 248)
        pdf.set_font("VNFont", "B", 11)
        pdf.cell(135, 8, "1. CHI TIẾT TIỀN PHÒNG", fill=True)
        pdf.cell(45, 8, "Thành tiền", align="R", fill=True, new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("VNFont", "", 10)
        for label, amount in self._room_breakdown():
            pdf.cell(135, 7, label, border="B")
            pdf.cell(45, 7, format_money(amount), align="R", border="B",
                     new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("VNFont", "B", 10)
        pdf.cell(135, 7, "Cộng tiền phòng")
        pdf.cell(45, 7, format_money(b.room_cost), align="R", new_x="LMARGIN", new_y="NEXT")

        if b.discount_amount > 0:
            pdf.set_font("VNFont", "", 10)
            for name, rate in self.__discount_details:
                pdf.cell(135, 6.5, f"  - {name}: {format_percent(rate)}")
                pdf.cell(45, 6.5, "", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("VNFont", "B", 10)
            pdf.cell(135, 7, f"Giảm giá ({format_percent(b.discount_rate)})")
            pdf.cell(45, 7, f"-{format_money(b.discount_amount)}", align="R",
                     new_x="LMARGIN", new_y="NEXT")

        # Dịch vụ phát sinh
        pdf.ln(3)
        pdf.set_font("VNFont", "B", 11)
        pdf.cell(28, 8, "Ngày", fill=True)
        pdf.cell(68, 8, "2. DỊCH VỤ PHÁT SINH", fill=True)
        pdf.cell(14, 8, "SL", align="C", fill=True)
        pdf.cell(34, 8, "Đơn giá", align="R", fill=True)
        pdf.cell(36, 8, "Thành tiền", align="R", fill=True, new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("VNFont", "", 10)
        if b.services:
            for usage in b.services:
                pdf.cell(28, 7, format_date(usage.used_on), border="B")
                pdf.cell(68, 7, usage.service_name, border="B")
                pdf.cell(14, 7, str(usage.quantity), align="C", border="B")
                pdf.cell(34, 7, format_money(usage.unit_price), align="R", border="B")
                pdf.cell(36, 7, format_money(usage.subtotal), align="R", border="B",
                         new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.cell(0, 7, "(Không sử dụng dịch vụ phát sinh)", border="B",
                     new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("VNFont", "B", 10)
        pdf.cell(144, 7, "Cộng dịch vụ phát sinh")
        pdf.cell(36, 7, format_money(b.service_total), align="R",
                 new_x="LMARGIN", new_y="NEXT")

        # Tổng thanh toán
        pdf.ln(4)
        pdf.set_fill_color(226, 232, 240)
        pdf.set_font("VNFont", "B", 12)
        pdf.cell(125, 10, "TỔNG THANH TOÁN", border=1, fill=True)
        pdf.cell(55, 10, format_money(b.amount_due), border=1, align="R", fill=True,
                 new_x="LMARGIN", new_y="NEXT")

        pdf.ln(6)
        pdf.set_font("VNFont", "", 10)
        pdf.cell(0, 7, "Cảm ơn quý khách và hẹn gặp lại!", align="C",
                 new_x="LMARGIN", new_y="NEXT")
        return bytes(pdf.output())

    def save(self, directory: str | Path) -> Path:
        """Lưu hóa đơn ra file ``<directory>/INV-<mã đặt phòng>.txt``."""
        folder = Path(directory)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.invoice_id}.txt"
        path.write_text(self.render(), encoding="utf-8")
        return path

    def save_pdf(self, directory: str | Path) -> Path:
        """Lưu hóa đơn ra file ``<directory>/INV-<mã đặt phòng>.pdf``."""
        folder = Path(directory)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.invoice_id}.pdf"
        path.write_bytes(self.to_pdf_bytes())
        return path

    def __str__(self) -> str:
        return self.render()
