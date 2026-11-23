"""Trang Tài khoản, đổi mật khẩu và quản lý người dùng (``/accounts``)."""

from fastapi.responses import RedirectResponse
from nicegui import ui

from hotel.models.enums import Permission, Role
from hotel.web.auth_guard import require_login
from hotel.web.components import open_confirm_dialog
from hotel.web.layout import render_layout
from hotel.web.state import get_state, run_action


@ui.page("/accounts")
def accounts_page() -> RedirectResponse | None:
    """Hiển thị thông tin cá nhân, đổi mật khẩu và (với Admin) quản lý tài khoản."""
    user, redirect = require_login("/accounts")
    if redirect is not None or user is None:
        return redirect

    state = get_state()
    hotel = state.hotel

    with render_layout(
        "Tài khoản & Phân quyền",
        "/accounts",
        user,
        subtitle="Xem quyền hạn, đổi mật khẩu cá nhân và quản lý tài khoản nhân viên",
    ):
        with ui.element("div").classes("grid grid-cols-1 lg:grid-cols-2 gap-5 w-full"):
            # --- Card 1: Thông tin cá nhân & Ma trận phân quyền
            with ui.card().classes("w-full p-5 rounded-xl"):
                with ui.row().classes("w-full items-center justify-between mb-3"):
                    with ui.row().classes("items-center gap-3"):
                        ui.icon("badge", size="28px").classes("text-blue-600")
                        with ui.column().classes("gap-0"):
                            ui.label(user.full_name).classes("text-lg font-bold")
                            ui.label(f"Tên đăng nhập: {user.username}").classes(
                                "text-sm text-slate-500 dark:text-slate-400"
                            )
                    role_color = (
                        "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/60 dark:text-indigo-200"
                        if user.role == Role.ADMIN
                        else "bg-teal-100 text-teal-700 dark:bg-teal-900/60 dark:text-teal-200"
                    )
                    ui.label(user.role.label).classes(
                        f"text-xs font-semibold px-3 py-1 rounded-full {role_color}"
                    )

                ui.separator().classes("my-3")
                ui.label("Ma trận phân quyền của vai trò hiện tại").classes(
                    "text-sm font-semibold mb-2"
                )
                with ui.element("div").classes("grid grid-cols-1 sm:grid-cols-2 gap-2"):
                    for perm in Permission:
                        allowed = user.has_permission(perm)
                        with ui.row().classes(
                            "items-center gap-2 px-2.5 py-1.5 rounded-lg "
                            + (
                                "bg-emerald-50 text-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300"
                                if allowed
                                else "bg-slate-100 text-slate-500 dark:bg-slate-800/70 dark:text-slate-400"
                            )
                        ):
                            ui.icon(
                                "check_circle" if allowed else "lock",
                                size="18px",
                            ).classes("text-emerald-600" if allowed else "text-slate-400")
                            ui.label(perm.value).classes("text-xs font-medium")

            # --- Card 2: Đổi mật khẩu
            with ui.card().classes("w-full p-5 rounded-xl"):
                with ui.row().classes("items-center gap-2 mb-3"):
                    ui.icon("key", size="24px").classes("text-blue-600")
                    ui.label("Đổi mật khẩu cá nhân").classes("text-lg font-bold")

                old_pw = (
                    ui.input("Mật khẩu hiện tại", password=True, password_toggle_button=True)
                    .props("outlined")
                    .classes("w-full")
                )
                new_pw = (
                    ui.input("Mật khẩu mới (tối thiểu 6 ký tự)", password=True,
                             password_toggle_button=True)
                    .props("outlined")
                    .classes("w-full mt-2")
                )
                confirm_pw = (
                    ui.input("Nhập lại mật khẩu mới", password=True, password_toggle_button=True)
                    .props("outlined")
                    .classes("w-full mt-2")
                )

                def _change_password() -> None:
                    if not (old_pw.value or "") or not (new_pw.value or ""):
                        ui.notify("Vui lòng nhập đầy đủ mật khẩu cũ và mật khẩu mới.",
                                  type="warning", position="top-right")
                        return
                    if new_pw.value != confirm_pw.value:
                        ui.notify("Mật khẩu mới nhập lại không khớp.",
                                  type="negative", position="top-right")
                        return
                    ok, _ = run_action(
                        lambda: hotel.change_password(old_pw.value or "", new_pw.value or ""),
                        user=user,
                        notify_success="Đổi mật khẩu thành công.",
                    )
                    if ok:
                        old_pw.value = ""
                        new_pw.value = ""
                        confirm_pw.value = ""

                confirm_pw.on("keydown.enter", _change_password)
                ui.button("Cập nhật mật khẩu", icon="save", on_click=_change_password).props(
                    "color=primary unelevated"
                ).classes("mt-4")

        # --- Phần 2: Quản lý tài khoản (chỉ Admin)
        if user.has_permission(Permission.MANAGE_USERS):
            def _open_add_dialog() -> None:
                with ui.dialog() as dlg, ui.card().classes("w-full max-w-md p-5"):
                    ui.label("Thêm tài khoản nhân viên").classes("text-lg font-bold mb-2")
                    uname_in = ui.input("Tên đăng nhập (3–20 ký tự)").props("outlined autofocus").classes("w-full")
                    fname_in = ui.input("Họ và tên").props("outlined").classes("w-full mt-2")
                    role_in = ui.select(
                        {
                            Role.RECEPTIONIST.value: Role.RECEPTIONIST.label,
                            Role.ADMIN.value: Role.ADMIN.label,
                        },
                        label="Vai trò",
                        value=Role.RECEPTIONIST.value,
                    ).props("outlined").classes("w-full mt-2")
                    pw_in = ui.input("Mật khẩu (tối thiểu 6 ký tự)", password=True,
                                     password_toggle_button=True).props("outlined").classes("w-full mt-2")

                    def _save_user() -> None:
                        ok, created = run_action(
                            lambda: hotel.add_user(
                                role_in.value or Role.RECEPTIONIST.value,
                                uname_in.value or "",
                                pw_in.value or "",
                                fname_in.value or "",
                            ),
                            user=user,
                            notify_success=f"Đã tạo tài khoản '{(uname_in.value or '').strip().lower()}'.",
                            topic="users",
                        )
                        if ok and created is not None:
                            dlg.close()

                    with ui.row().classes("w-full justify-end gap-2 mt-4"):
                        ui.button("Hủy", on_click=dlg.close).props("flat color=grey")
                        ui.button("Tạo tài khoản", icon="person_add", on_click=_save_user).props(
                            "color=primary unelevated"
                        )
                dlg.open()

            with ui.card().classes("w-full p-5 rounded-xl"):
                with ui.row().classes("w-full items-center justify-between mb-3"):
                    with ui.row().classes("items-center gap-2"):
                        ui.icon("supervisor_account", size="24px").classes("text-blue-600")
                        ui.label("Quản lý tài khoản hệ thống").classes("text-lg font-bold")
                    ui.button("Thêm tài khoản", icon="person_add", on_click=_open_add_dialog).props(
                        "color=primary unelevated"
                    )

                @ui.refreshable
                def _users_table() -> None:
                    users_list = hotel.auth.sort_by(lambda u: (u.role.value, u.username))
                    admin_count = sum(1 for u in users_list if u.role == Role.ADMIN)
                    rows = [
                        {
                            "username": u.username,
                            "full_name": u.full_name,
                            "role": u.role.value,
                            "role_label": u.role.label,
                            "is_self": u.username == user.username,
                            "can_delete": not (
                                u.username == user.username
                                or (u.role == Role.ADMIN and admin_count <= 1)
                            ),
                        }
                        for u in users_list
                    ]
                    columns = [
                        {"name": "username", "label": "Tên đăng nhập", "field": "username",
                         "align": "left", "sortable": True},
                        {"name": "full_name", "label": "Họ tên", "field": "full_name",
                         "align": "left", "sortable": True},
                        {"name": "role_label", "label": "Vai trò", "field": "role_label",
                         "align": "left", "sortable": True},
                        {"name": "actions", "label": "Thao tác", "field": "actions", "align": "right"},
                    ]
                    table = ui.table(columns=columns, rows=rows, row_key="username").classes(
                        "w-full"
                    ).props("flat bordered")
                    table.add_slot(
                        "body-cell-role_label",
                        r"""
                        <q-td :props="props">
                            <q-badge :color="props.row.role === 'admin' ? 'indigo' : 'teal'"
                                     :label="props.row.role_label" class="q-px-sm q-py-xs" />
                            <q-badge v-if="props.row.is_self" color="blue-grey" outline
                                     label="Đang đăng nhập" class="q-ml-xs" />
                        </q-td>
                        """,
                    )
                    table.add_slot(
                        "body-cell-actions",
                        r"""
                        <q-td :props="props">
                            <q-btn flat dense round icon="delete" color="negative"
                                   :disable="!props.row.can_delete"
                                   @click="$parent.$emit('delete_user', props.row.username)">
                                <q-tooltip v-if="!props.row.can_delete">
                                    Không thể xóa tài khoản đang đăng nhập hoặc Admin cuối cùng
                                </q-tooltip>
                            </q-btn>
                        </q-td>
                        """,
                    )

                    def _on_delete(event) -> None:
                        target_username = str(event.args)
                        open_confirm_dialog(
                            "Xóa tài khoản",
                            f"Bạn chắc chắn muốn xóa tài khoản '{target_username}'?",
                            lambda: run_action(
                                lambda: hotel.delete_user(target_username),
                                user=user,
                                notify_success=f"Đã xóa tài khoản '{target_username}'.",
                                topic="users",
                            ),
                            confirm_label="Xóa tài khoản",
                        )

                    table.on("delete_user", _on_delete)

                _users_table()
                unsub = state.events.subscribe("users", _users_table.refresh)
                ui.context.client.on_disconnect(unsub)

    return None
