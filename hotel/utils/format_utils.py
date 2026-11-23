"""Các hàm định dạng thuần (tiền VNĐ, phần trăm, ngày tháng).

Tách riêng khỏi ``formatter.py`` để tầng ``models/``, ``managers/`` và ``web/``
không kéo theo phụ thuộc thư viện giao diện console (``colorama``, ``tabulate``).
"""

from datetime import date

from hotel.utils.validators import DATE_FORMAT


def format_money(amount: float) -> str:
    """Định dạng tiền Việt Nam: ``1200000`` -> ``"1.200.000 đ"``."""
    return f"{round(amount):,}".replace(",", ".") + " đ"


def format_percent(rate: float) -> str:
    """``0.155`` -> ``"15.5%"``."""
    return f"{rate * 100:.1f}%"


def format_date(value: date | None) -> str:
    """Định dạng ngày ``dd/mm/yyyy`` (trả ``"-"`` nếu không có)."""
    return value.strftime(DATE_FORMAT) if value else "-"
