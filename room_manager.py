# ==========================================================================
# PHẦN CỦA TÙNG DƯƠNG - F7 (tìm phòng) + F8 (sắp xếp phòng)
# Ký hiệu: [F7] tìm kiếm | [F8] sắp xếp | [F9] đặt/trả phòng, tránh trùng lịch.
# ==========================================================================

"""Quản lý danh sách phòng: thêm, sửa, tìm kiếm, sắp xếp."""

from hotel.managers.base_manager import BaseManager
from hotel.models.enums import RoomStatus
from hotel.models.room import Room, RoomFactory


# Kế thừa BaseManager nên đã có sẵn: add / get / update / remove / filter / sort_by / next_id.
class RoomManager(BaseManager[Room]):
    """Quản lý các đối tượng ``Room`` (mọi loại phòng)."""

    # ---------------------------------------------------------- tìm kiếm
    # [F7] Tìm theo LOẠI phòng ('standard' | 'deluxe' | 'suite').
    def search_by_type(self, room_type: str) -> list[Room]:
        """Lọc theo loại phòng (standard/deluxe/suite) – so khớp chính xác lớp."""
        return self.filter(lambda r: r.ROOM_TYPE == room_type)

    # [F7] Tìm theo KHOẢNG GIÁ mỗi đêm, lấy cả hai đầu mút: low <= giá <= high.
    def search_by_price(self, min_price: float, max_price: float) -> list[Room]:
        """Lọc phòng có giá/đêm trong khoảng [min_price, max_price]."""
        low, high = sorted((min_price, max_price))
        return self.filter(lambda r: low <= r.price_per_night <= high)

    # [F7] Tìm theo TRẠNG THÁI phòng (Trống / Đang ở / Đang dọn dẹp / Bảo trì).
    def search_by_status(self, status: RoomStatus) -> list[Room]:
        return self.filter(lambda r: r.status == status)

    # [F7] Tìm GẦN ĐÚNG theo số phòng: số phòng CHỨA chuỗi vừa gõ (vd '10' ra 101, 102, 210).
    def search_by_number(self, keyword: str) -> list[Room]:
        """Tìm gần đúng theo số phòng (chứa chuỗi), vd '0' -> 101, 102, 201..."""
        keyword = keyword.strip()
        return self.filter(lambda r: keyword in r.room_number)

    # [F7] Tìm CHÍNH XÁC theo số phòng. next(..., None) lấy phần tử đầu tiên khớp, không có thì trả None.
    def find_by_number(self, room_number: str) -> Room | None:
        return next((r for r in self._items.values() if r.room_number == room_number), None)

    # ---------------------------------------------------------- sắp xếp
    # [F8] Bảng TIÊU CHÍ sắp xếp. Mỗi tiêu chí = (tên hiển thị, hàm lấy 'khóa' để so sánh).
    SORT_KEYS = {
        "price": ("Giá/đêm", lambda r: (r.price_per_night, int(r.room_number))),
        "number": ("Số phòng", lambda r: int(r.room_number)),
        "type": ("Loại phòng", lambda r: (r.get_room_type(), int(r.room_number))),
    }

    # [F8] Sắp xếp phòng theo 'price' | 'number' | 'type'; reverse=True là GIẢM dần.
    def sort_rooms(self, criterion: str, reverse: bool = False,
                   rooms: list[Room] | None = None) -> list[Room]:
        """Sắp xếp theo 'price' | 'number' | 'type'."""
        _, key = self.SORT_KEYS[criterion]
        return self.sort_by(key, reverse, rooms)
