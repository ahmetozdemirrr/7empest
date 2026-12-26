"""Light and dark colors for ttk and plain Tk widgets."""

import tkinter as tk
from tkinter import ttk

LIGHT = {
    "window": "#f3f4f6", "field": "#ffffff", "text": "#1f2328",
    "muted": "#666c74", "button": "#e4e7eb", "hover": "#d5dae0",
    "border": "#b9bfc7", "accent": "#1f63b5", "accent_hover": "#184f91",
    "accent_text": "#ffffff", "selected": "#cfe2f8",
    "passed": "#1a7037", "failed": "#b3261e", "skipped": "#8a5a00",
}  # fmt: skip
DARK = {
    "window": "#1e2126", "field": "#15171b", "text": "#e3e6ea",
    "muted": "#9299a3", "button": "#2e333b", "hover": "#3a414b",
    "border": "#454c57", "accent": "#2f73c4", "accent_hover": "#3d83d8",
    "accent_text": "#ffffff", "selected": "#264a73",
    "passed": "#6cc985", "failed": "#ff8f87", "skipped": "#e3b341",
}  # fmt: skip


_current = LIGHT


def color_new_window(window):
    """Apply the current theme to a window created after apply_theme()."""
    window.configure(background=_current["window"])
    _color_plain_widgets(window, _current)


def apply_theme(root, dark):
    global _current
    c = _current = DARK if dark else LIGHT
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        ".",
        background=c["window"], foreground=c["text"], fieldbackground=c["field"],
        bordercolor=c["border"], lightcolor=c["window"], darkcolor=c["window"],
        troughcolor=c["field"], arrowcolor=c["text"], insertcolor=c["text"],
        selectbackground=c["accent"], selectforeground=c["accent_text"],
        focuscolor=c["accent"],
    )  # fmt: skip
    style.map(".", foreground=[("disabled", c["muted"])])

    for name in ("TButton", "TScrollbar", "Treeview.Heading"):
        style.configure(name, background=c["button"])
        style.map(
            name,
            background=[("disabled", c["window"]), ("active", c["hover"])],
        )
    style.configure(
        "Accent.TButton", background=c["accent"], foreground=c["accent_text"]
    )
    style.map(
        "Accent.TButton",
        background=[("disabled", c["window"]), ("active", c["accent_hover"])],
        foreground=[("disabled", c["muted"])],
    )
    for name in ("TCheckbutton", "TRadiobutton"):
        style.configure(
            name, indicatorbackground=c["field"], indicatorforeground=c["text"]
        )
        style.map(
            name,
            background=[("active", c["window"])],
            indicatorbackground=[("pressed", c["hover"])],
        )
    style.configure("TCombobox", background=c["button"])
    style.map("TCombobox", fieldbackground=[("disabled", c["window"])])
    style.configure("TNotebook.Tab", background=c["button"], padding=(12, 5))
    style.map("TNotebook.Tab", background=[("selected", c["window"])])
    style.configure("Treeview", background=c["field"], foreground=c["text"])
    style.map(
        "Treeview",
        background=[("selected", c["selected"])],
        foreground=[("selected", c["text"])],
    )

    style.configure("Error.TLabel", foreground=c["failed"])
    style.configure("Muted.TLabel", foreground=c["muted"])

    root.configure(background=c["window"])
    _color_plain_widgets(root, c)


def _color_plain_widgets(widget, c):
    """ttk styles do not reach Text widgets, row tags and drop-down lists."""
    if isinstance(widget, tk.Text):
        widget.configure(
            background=c["field"], foreground=c["text"],
            insertbackground=c["text"], selectbackground=c["accent"],
            selectforeground=c["accent_text"], highlightthickness=1,
            highlightbackground=c["border"], highlightcolor=c["border"],
            relief="flat",
        )  # fmt: skip
        widget.tag_configure("title", foreground=c["muted"])
        widget.tag_configure("problem", foreground=c["failed"])
    elif isinstance(widget, ttk.Treeview):
        for tag in ("muted", "passed", "failed", "skipped"):
            widget.tag_configure(tag, foreground=c[tag])
    elif isinstance(widget, ttk.Combobox):
        popdown = widget.tk.call("ttk::combobox::PopdownWindow", widget)
        widget.tk.call(
            f"{popdown}.f.l", "configure",
            "-background", c["field"], "-foreground", c["text"],
            "-selectbackground", c["accent"], "-selectforeground", c["accent_text"],
        )  # fmt: skip
    for child in widget.winfo_children():
        _color_plain_widgets(child, c)
