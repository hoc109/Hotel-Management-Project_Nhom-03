# ==========================================================================
# PHẦN CỦA TÙNG DƯƠNG - F7 (tìm khách) + F8 (sắp xếp khách)
# Ký hiệu: [F7] tìm kiếm | [F8] sắp xếp | [F9] đặt/trả phòng, tránh trùng lịch.
# ==========================================================================

"""Quản lý khách hàng: thêm, sửa, tìm kiếm gần đúng, sắp xếp."""

from hotel.managers.base_manager import BaseManager
from hotel.models.guest import Guest
from hotel.utils.text_utils import fuzzy_contains, normalize_search


# Cũng kế thừa BaseManager (đã có CRUD, filter, sort_by). Thêm tìm gần đúng (F7) và sắp xếp (F8) cho khách.
class GuestManager(BaseManager[Guest]):
    """Quản lý các đối tượng ``Guest``."""

    # [F7] Tìm GẦN ĐÚNG theo họ tên. fuzzy_contains (text_utils.py) bỏ dấu + đổi chữ thường rồi kiểm tra 'chứa'.
    def search_by_name(self, keyword: str) -> list[Guest]:
        """Tìm gần đúng theo họ tên, không phân biệt hoa/thường và dấu."""
        return self.filter(lambda g: fuzzy_contains(g.full_name, keyword))

    # [F7] Tìm theo số điện thoại: SĐT CHỨA chuỗi gõ vào (gõ 4 số cuối cũng ra).
    def search_by_phone(self, keyword: str) -> list[Guest]:
        """Tìm gần đúng theo số điện thoại (chứa chuỗi)."""
        keyword = keyword.strip()
        return self.filter(lambda g: keyword in g.phone)

    # [F8] Ba tiêu chí sắp xếp khách:
    SORT_KEYS = {
        "name": ("Họ tên", lambda g: normalize_search(g.full_name)),
        "given_name": ("Tên (chữ cuối)", lambda g: (normalize_search(g.given_name),
                                                     normalize_search(g.full_name))),
        "id": ("Mã khách", lambda g: g.guest_id),
    }

    # [F8] Sắp xếp khách theo tiêu chí đã chọn; reverse=True là giảm dần; guests=None là sắp xếp toàn bộ.
    def sort_guests(self, criterion: str, reverse: bool = False,
                    guests: list[Guest] | None = None) -> list[Guest]:
        _, key = self.SORT_KEYS[criterion]
        return self.sort_by(key, reverse, guests)
