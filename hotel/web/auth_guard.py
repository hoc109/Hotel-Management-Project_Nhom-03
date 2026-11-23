"""Kiểm tra đăng nhập và phân quyền theo phiên trình duyệt (``app.storage.user``)."""

from urllib.parse import quote

from fastapi.responses import RedirectResponse
from nicegui import app

from hotel.models.enums import Permission
from hotel.models.user import User
from hotel.web.state import get_state


def get_session_user() -> User | None:
    """Trả về ``User`` ứng với phiên hiện tại (tự xóa phiên nếu tài khoản không còn)."""
    username = app.storage.user.get("username")
    if not username:
        return None
    user = get_state().hotel.auth.find(username)
    if user is None:
        clear_session_user()
        return None
    return user


def set_session_user(user: User) -> None:
    """Lưu thông tin phiên đăng nhập vào ``app.storage.user``."""
    app.storage.user["username"] = user.username
    app.storage.user["role"] = user.role.value


def clear_session_user() -> None:
    """Đăng xuất phiên hiện tại (giữ lại tùy chọn dark_mode của trình duyệt)."""
    app.storage.user.pop("username", None)
    app.storage.user.pop("role", None)


def user_can(permission: Permission) -> bool:
    """Kiểm tra người dùng phiên hiện tại có quyền ``permission`` hay không."""
    user = get_session_user()
    return user is not None and user.has_permission(permission)


def is_safe_redirect(path: str | None) -> str:
    """Chỉ cho phép điều hướng nội bộ bắt đầu bằng một dấu ``/``."""
    if not path or not path.startswith("/") or path.startswith("//"):
        return "/"
    return path


def require_login(current_path: str) -> tuple[User | None, RedirectResponse | None]:
    """Bảo vệ trang: chưa đăng nhập thì chuyển hướng về ``/login``."""
    user = get_session_user()
    if user is None:
        target = quote(current_path or "/", safe="")
        return None, RedirectResponse(f"/login?redirect_to={target}")
    return user, None
