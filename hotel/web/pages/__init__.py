"""Đăng ký toàn bộ các trang NiceGUI."""


def register_pages() -> None:
    """Import các module chứa ``@ui.page`` để đăng ký route vào NiceGUI."""
    from hotel.web.pages import accounts_page  # noqa: F401
    from hotel.web.pages import bookings_page  # noqa: F401
    from hotel.web.pages import dashboard_page  # noqa: F401
    from hotel.web.pages import guests_page  # noqa: F401
    from hotel.web.pages import invoices_page  # noqa: F401
    from hotel.web.pages import login_page  # noqa: F401
    from hotel.web.pages import room_grid_page  # noqa: F401
    from hotel.web.pages import rooms_page  # noqa: F401
    from hotel.web.pages import services_page  # noqa: F401
