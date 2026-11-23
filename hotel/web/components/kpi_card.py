"""Thẻ KPI (KPI Card) hiển thị chỉ số tổng quan trên Dashboard."""

from collections.abc import Callable
from typing import Any

from nicegui import ui

ACCENT_STYLES: dict[str, dict[str, str]] = {
    "blue": {
        "border": "border-l-4 border-blue-500",
        "icon_bg": "bg-blue-100 dark:bg-blue-950/70",
        "icon_text": "text-blue-600 dark:text-blue-400",
        "value_text": "text-blue-700 dark:text-blue-300",
    },
    "emerald": {
        "border": "border-l-4 border-emerald-500",
        "icon_bg": "bg-emerald-100 dark:bg-emerald-950/70",
        "icon_text": "text-emerald-600 dark:text-emerald-400",
        "value_text": "text-emerald-700 dark:text-emerald-300",
    },
    "amber": {
        "border": "border-l-4 border-amber-500",
        "icon_bg": "bg-amber-100 dark:bg-amber-950/70",
        "icon_text": "text-amber-600 dark:text-amber-400",
        "value_text": "text-amber-700 dark:text-amber-300",
    },
    "rose": {
        "border": "border-l-4 border-rose-500",
        "icon_bg": "bg-rose-100 dark:bg-rose-950/70",
        "icon_text": "text-rose-600 dark:text-rose-400",
        "value_text": "text-rose-700 dark:text-rose-300",
    },
    "indigo": {
        "border": "border-l-4 border-indigo-500",
        "icon_bg": "bg-indigo-100 dark:bg-indigo-950/70",
        "icon_text": "text-indigo-600 dark:text-indigo-400",
        "value_text": "text-indigo-700 dark:text-indigo-300",
    },
    "violet": {
        "border": "border-l-4 border-violet-500",
        "icon_bg": "bg-violet-100 dark:bg-violet-950/70",
        "icon_text": "text-violet-600 dark:text-violet-400",
        "value_text": "text-violet-700 dark:text-violet-300",
    },
}


def render_kpi_card(
    title: str,
    value: str,
    *,
    subtitle: str = "",
    icon: str = "insights",
    accent: str = "blue",
    on_click: Callable[[], Any] | None = None,
) -> ui.card:
    """Vẽ thẻ KPI gọn đẹp, hỗ trợ nhấp chuột để điều hướng nhanh."""
    style = ACCENT_STYLES.get(accent, ACCENT_STYLES["blue"])
    interactive = "cursor-pointer hover:shadow-md hover:-translate-y-0.5 transition-all" if on_click else ""
    card = ui.card().classes(f"w-full p-4 rounded-xl {style['border']} {interactive}")
    if on_click is not None:
        card.on("click", lambda _: on_click())

    with card:
        with ui.row().classes("w-full items-start justify-between gap-3 no-wrap"):
            with ui.column().classes("gap-1 min-w-0 flex-1"):
                ui.label(title).classes(
                    "text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400"
                )
                ui.label(value).classes(
                    f"text-2xl font-extrabold tracking-tight leading-tight {style['value_text']}"
                )
            with ui.element("div").classes(
                f"p-2.5 rounded-xl shrink-0 flex items-center justify-center {style['icon_bg']}"
            ):
                ui.icon(icon, size="22px").classes(style["icon_text"])

        if subtitle:
            ui.label(subtitle).classes(
                "text-xs text-slate-500 dark:text-slate-400 mt-2 truncate w-full"
            )

    return card
