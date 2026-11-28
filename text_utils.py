# ==========================================================================
# PHẦN CỦA TÙNG DƯƠNG - hỗ trợ F7 (tìm gần đúng không dấu)
# Ký hiệu: [F7] tìm kiếm | [F8] sắp xếp | [F9] đặt/trả phòng, tránh trùng lịch.
# ==========================================================================

"""Xử lý chuỗi tiếng Việt: bỏ dấu, chuẩn hóa để tìm kiếm gần đúng."""

import unicodedata


# Bỏ dấu tiếng Việt. Bước 1: 'đ' không phân rã được nên đổi tay thành 'd'.
def remove_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt, ví dụ ``"Nguyễn Văn Đức"`` -> ``"Nguyen Van Duc"``."""
    text = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


# Chuẩn hóa để so khớp: bỏ dấu, chữ thường, gộp nhiều khoảng trắng thành một.
def normalize_search(text: str) -> str:
    """Chuẩn hóa chuỗi để so khớp: bỏ dấu, chữ thường, gộp khoảng trắng."""
    return " ".join(remove_accents(text).lower().split())


# Trả True nếu 'needle' xuất hiện trong 'haystack' sau khi cả hai đã chuẩn hóa (không phân biệt hoa/thường/dấu).
def fuzzy_contains(haystack: str, needle: str) -> bool:
    """Kiểm tra ``needle`` có xuất hiện trong ``haystack`` (không phân biệt
    hoa/thường và dấu tiếng Việt)."""
    return normalize_search(needle) in normalize_search(haystack)

