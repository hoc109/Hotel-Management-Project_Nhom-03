"""Quản lý tài khoản, đăng nhập và kiểm tra quyền (hỗ trợ đa phiên ContextVar)."""

import contextlib
import contextvars

from hotel.managers.base_manager import BaseManager
from hotel.models.enums import Permission, Role
from hotel.models.user import User, UserFactory
from hotel.utils.exceptions import (AuthenticationError, BusinessRuleError,
                                    PermissionDeniedError)


class AuthManager(BaseManager[User]):
    """Quản lý ``User`` (mã định danh là tên đăng nhập) và phiên đăng nhập."""

    def __init__(self) -> None:
        super().__init__()
        self.__current_user: User | None = None
        self.__session_user: contextvars.ContextVar[User | None] = contextvars.ContextVar(
            f"auth_session_user_{id(self)}", default=None)
        self.__has_override: contextvars.ContextVar[bool] = contextvars.ContextVar(
            f"auth_has_override_{id(self)}", default=False)

    @property
    def entity_name(self) -> str:
        return "tài khoản"

    def get_id(self, item: User) -> str:
        return item.username.upper()

    def create_from_dict(self, data: dict) -> User:
        return UserFactory.from_dict(data)

    # ------------------------------------------------------------- phiên
    @property
    def current_user(self) -> User | None:
        """Người dùng của phiên hiện tại (ưu tiên ContextVar cho Web đa tab)."""
        if self.__has_override.get():
            return self.__session_user.get()
        return self.__current_user

    def authenticate(self, username: str, password: str) -> User:
        """Xác thực tài khoản mà không thay đổi trạng thái phiên toàn cục."""
        user = self.find(username or "")
        if user is None or not user.check_password(password or ""):
            raise AuthenticationError("Sai tên đăng nhập hoặc mật khẩu.")
        return user

    def login(self, username: str, password: str) -> User:
        """Đăng nhập phiên mặc định (CLI); sai thông tin ném ``AuthenticationError``."""
        user = self.authenticate(username, password)
        self.__current_user = user
        return user

    def logout(self) -> None:
        self.__current_user = None

    @contextlib.contextmanager
    def use_user(self, user: User | str | None):
        """Gắn người dùng theo phạm vi request/sự kiện (an toàn khi nhiều tab cùng chạy)."""
        target = self.find(user) if isinstance(user, str) and user else (
            None if isinstance(user, str) else user
        )
        token_user = self.__session_user.set(target)
        token_flag = self.__has_override.set(True)
        try:
            yield target
        finally:
            self.__session_user.reset(token_user)
            self.__has_override.reset(token_flag)

    def require(self, permission: Permission) -> None:
        """Ném ``PermissionDeniedError`` nếu người dùng hiện tại không có quyền."""
        user = self.current_user
        if user is None:
            raise PermissionDeniedError("Bạn cần đăng nhập để thực hiện thao tác này.")
        if not user.has_permission(permission):
            raise PermissionDeniedError(
                f"Tài khoản {user.role.label} không có quyền '{permission.value}'.")

    # ------------------------------------------------------- quản lý tài khoản
    def add_user(self, role: Role | str, username: str, password: str, full_name: str) -> User:
        return self.add(UserFactory.create(role, username, password, full_name))

    # PHẦN CỦA ĐỖ PHÚ ĐẠT - F5 (tìm theo mã, kiểm tra ràng buộc, xóa tài khoản)
    # Ký hiệu: [F5] chức năng xóa (Delete).
    # [F5] XÓA TÀI KHOẢN: tìm theo tên đăng nhập -> KHÔNG xóa tài khoản đang đăng nhập và KHÔNG xóa Admin cuối cùng.
    def delete_user(self, username: str) -> User:
        """Xóa tài khoản: không xóa chính mình và không xóa admin cuối cùng."""
        user = self.get(username)
        active_user = self.current_user
        if active_user and user.username == active_user.username:
            raise BusinessRuleError("Không thể xóa tài khoản đang đăng nhập.")
        admins = [u for u in self._items.values() if u.role == Role.ADMIN]
        if user.role == Role.ADMIN and len(admins) <= 1:
            raise BusinessRuleError("Phải còn ít nhất một tài khoản quản trị viên.")
        return self.remove(username)

    def change_password(self, old_password: str, new_password: str) -> None:
        """Đổi mật khẩu cho người dùng đang đăng nhập."""
        user = self.current_user
        if user is None:
            raise PermissionDeniedError("Bạn cần đăng nhập.")
        if not user.check_password(old_password):
            raise AuthenticationError("Mật khẩu hiện tại không đúng.")
        if old_password == new_password:
            raise BusinessRuleError("Mật khẩu mới phải khác mật khẩu cũ.")
        user.set_password(new_password)
