# ==========================================================================
# PHẦN CỦA TÙNG DƯƠNG - F9 (vòng đời đặt phòng, chống trùng lịch, tính tiền)
# Ký hiệu: [F7] tìm kiếm | [F8] sắp xếp | [F9] đặt/trả phòng, tránh trùng lịch.
# ==========================================================================

"""Lớp thực thể đặt phòng (Booking) và vòng đời trạng thái của nó."""

from datetime import date, timedelta

from hotel.models.enums import BookingStatus
from hotel.models.service import ServiceUsage
from hotel.utils.exceptions import BusinessRuleError, ValidationError
from hotel.utils.validators import parse_date, validate_date_range, validate_id


# Một lượt đặt phòng. Mọi thuộc tính để dạng private (__xxx) và chỉ đọc qua @property => bên ngoài không sửa bừa được.
class Booking:
    """Một lượt đặt phòng của khách.

    Vòng đời: ``BOOKED`` (Đã đặt) -> ``CHECKED_IN`` (Đang ở) -> ``CHECKED_OUT`` (Đã trả),
    hoặc ``BOOKED`` -> ``CANCELLED`` (Đã hủy). Các phương thức chuyển trạng thái
    tự kiểm tra tính hợp lệ, bảo đảm không thể nhảy cóc trạng thái.

    Số đêm tối thiểu là 1: nhận và trả cùng ngày vẫn tính 1 đêm.
    """

    # ------------------------------------------------------------ properties
    # Tiền giảm = tiền phòng × tỷ lệ giảm (làm tròn). CHỈ giảm trên tiền phòng, không giảm dịch vụ.
    @property
    def discount_amount(self) -> float:
        """Số tiền giảm giá (chỉ áp dụng trên tiền phòng)."""
        return round(self.__room_cost * self.__discount_rate)

    @property
    def service_total(self) -> float:
        return sum(usage.subtotal for usage in self.__services)

    # Tổng thanh toán = tiền phòng - giảm giá + dịch vụ phát sinh.
    @property
    def amount_due(self) -> float:
        """Tổng thanh toán = tiền phòng − giảm giá + dịch vụ."""
        return self.__room_cost - self.discount_amount + self.service_total

    # 'Còn hiệu lực' = Đã đặt hoặc Đang ở: lượt này đang GIỮ phòng, nên mới tính khi kiểm tra trùng lịch.
    @property
    def is_active(self) -> bool:
        """Còn hiệu lực (Đã đặt hoặc Đang ở)."""
        return self.__status.is_active

    # ------------------------------------------------------- tính toán ngày
    # Số đêm = ngày trả - ngày nhận, tối thiểu 1. Nhận và trả CÙNG NGÀY vẫn tính 1 đêm (max(1, ...)).
    @staticmethod
    def count_nights(check_in: date, check_out: date) -> int:
        """Số đêm, tối thiểu 1 (nhận/trả cùng ngày vẫn tính 1 đêm)."""
        return max(1, (check_out - check_in).days)

    # Ngày phòng được trả lại = ngày nhận + số đêm. Lượt ở trong ngày chiếm phòng đến hôm sau.
    @staticmethod
    def occupied_until(check_in: date, check_out: date) -> date:
        """Ngày phòng được giải phóng; lượt ở trong ngày chiếm phòng tới hôm sau."""
        return check_in + timedelta(days=Booking.count_nights(check_in, check_out))

    @property
    def nights(self) -> int:
        return self.count_nights(self.__check_in, self.__check_out)

    @property
    def effective_end(self) -> date:
        return self.occupied_until(self.__check_in, self.__check_out)

    # [F9] THUẬT TOÁN CHỐNG TRÙNG LỊCH (quan trọng nhất của F9).
    def overlaps(self, start: date, end: date) -> bool:
        """Khoảng [start, end) có giao với thời gian lưu trú của đặt phòng này không.

        Hai khoảng [a1, a2) và [b1, b2) giao nhau khi a1 < b2 và b1 < a2,
        nên khách mới được nhận phòng đúng ngày khách cũ trả.
        """
        other_end = self.occupied_until(start, end)
        return self.__check_in < other_end and start < self.effective_end

    # Khách có đang chiếm phòng vào ngày 'day' không: check_in <= day < ngày trả phòng thực tế.
    def covers(self, day: date) -> bool:
        """Khách đang lưu trú (chiếm phòng) vào ngày ``day``."""
        return self.__check_in <= day < self.effective_end

    # ------------------------------------------------ thay đổi dữ liệu/trạng thái
    # Cổng kiểm tra trạng thái dùng chung: nếu trạng thái hiện tại không nằm trong danh sách cho phép thì báo BusinessRuleError.
    def _require_status(self, *allowed: BookingStatus, action: str) -> None:
        if self.__status not in allowed:
            raise BusinessRuleError(
                f"Không thể {action}: đặt phòng {self.booking_id} đang ở trạng thái "
                f"'{self.__status.label}'.")

    # Ghi tiền phòng và tỷ lệ giảm (kiểm tra: tiền không âm, tỷ lệ trong [0, 1)).
    def set_pricing(self, room_cost: float, discount_rate: float) -> None:
        """Cập nhật tiền phòng và tỷ lệ giảm giá."""
        if room_cost < 0:
            raise ValidationError("Tiền phòng không được âm.")
        if not 0 <= discount_rate < 1:
            raise ValidationError("Tỷ lệ giảm giá phải trong khoảng [0, 1).")
        self.__room_cost = float(room_cost)
        self.__discount_rate = float(discount_rate)

    # Đổi ngày nhận/trả: CHỈ khi 'Đã đặt' (chưa nhận phòng).
    def update_stay(self, check_in: date, check_out: date) -> None:
        """Đổi ngày nhận/trả (chỉ khi Đã đặt)."""
        self._require_status(BookingStatus.BOOKED, action="sửa ngày lưu trú")
        validate_date_range(check_in, check_out)
        self.__check_in, self.__check_out = check_in, check_out

    # Đổi sang phòng khác: CHỈ khi 'Đã đặt'. Lưu lại số phòng và loại phòng mới.
    def assign_room(self, room_id: str, room_number: str, room_type: str) -> None:
        """Đổi phòng (chỉ khi Đã đặt)."""
        self._require_status(BookingStatus.BOOKED, action="đổi phòng")
        self.__room_id = validate_id(room_id, "Mã phòng")
        self.__room_number, self.__room_type = room_number, room_type

    # NHẬN PHÒNG: chỉ từ 'Đã đặt' sang 'Đang ở'; ghi ngày nhận thực tế.
    def mark_checked_in(self, on_date: date) -> None:
        """Chuyển sang Đang ở."""
        self._require_status(BookingStatus.BOOKED, action="nhận phòng")
        self.__status = BookingStatus.CHECKED_IN
        self.__checked_in_on = on_date

    # TRẢ PHÒNG: chỉ từ 'Đang ở' sang 'Đã trả'; ghi ngày trả thực tế.
    def mark_checked_out(self, on_date: date) -> None:
        """Chuyển sang Đã trả."""
        self._require_status(BookingStatus.CHECKED_IN, action="trả phòng")
        self.__status = BookingStatus.CHECKED_OUT
        self.__checked_out_on = on_date

    # HỦY: chỉ khi còn 'Đã đặt'. Đã nhận phòng thì không được hủy (TC23).
    def cancel(self) -> None:
        """Hủy đặt phòng (chỉ khi Đã đặt, chưa nhận phòng)."""
        self._require_status(BookingStatus.BOOKED, action="hủy")
        self.__status = BookingStatus.CANCELLED

    # Thêm dịch vụ phát sinh (minibar, giặt ủi...): CHỈ khi khách đang ở.
    def add_service(self, usage: ServiceUsage) -> None:
        """Ghi nhận dịch vụ phát sinh (chỉ khi khách Đang ở)."""
        self._require_status(BookingStatus.CHECKED_IN, action="thêm dịch vụ")
        self.__services.append(usage)

    # ------------------------------------------------------ chuyển đổi dữ liệu