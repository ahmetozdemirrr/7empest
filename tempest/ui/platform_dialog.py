"""Window to choose one of all platforms Zephyr supports."""

import tkinter as tk
from tkinter import ttk

from .theme import color_new_window


class PlatformDialog(tk.Toplevel):
    """The name of the chosen platform is in result, or None."""

    def __init__(self, parent, platforms, checker, current):
        super().__init__(parent)
        self.result = None
        self.title("Choose a platform")
        self.geometry("860x560")
        self.minsize(600, 300)
        self.transient(parent.winfo_toplevel())

        # What works on this computer comes first.
        self._items = []
        for platform in platforms:
            problems = checker.problems(platform)
            build_only = checker.build_only_reason(platform)
            order = (bool(build_only), bool(problems), platform.name)
            self._items.append((order, platform, problems, build_only))
        self._items.sort(key=lambda item: item[0])

        body = ttk.Frame(self, padding=8)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(1, weight=1)
        ttk.Label(body, text="Search:").grid(row=0, column=0, padx=(0, 4))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_args: self._fill())
        entry = ttk.Entry(body, textvariable=self.search)
        entry.grid(row=0, column=1, sticky="ew")
        self.ready_only = tk.BooleanVar()
        ttk.Checkbutton(
            body,
            text="Only what can run here",
            variable=self.ready_only,
            command=self._fill,
        ).grid(row=0, column=2, padx=(12, 0))

        frame = ttk.Frame(body)
        frame.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=8)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            frame,
            columns=("name", "arch", "runs_on", "status"),
            show="headings",
            selectmode="browse",
        )
        for column, text, width, stretch in (
            ("name", "Platform", 300, True),
            ("arch", "Architecture", 100, False),
            ("runs_on", "Tests run on", 110, False),
            ("status", "Status", 300, True),
        ):
            self.tree.heading(column, text=text, anchor="w")
            self.tree.column(column, width=width, stretch=stretch, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(frame, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.status = tk.StringVar()
        ttk.Label(body, textvariable=self.status).grid(
            row=2, column=0, columnspan=2, sticky="w"
        )
        buttons = ttk.Frame(body)
        buttons.grid(row=2, column=2, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).grid(padx=(0, 8))
        self.select_button = ttk.Button(
            buttons, text="Select", command=self.choose, style="Accent.TButton"
        )
        self.select_button.grid(row=0, column=1)

        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._update_button())
        self.tree.bind("<Double-1>", self._on_double_click)
        self.bind("<Return>", lambda _event: self.choose())
        self.bind("<Escape>", lambda _event: self.destroy())
        self._fill()
        if self.tree.exists(current):
            self.tree.selection_set(current)
            self.tree.see(current)
        color_new_window(self)
        entry.focus_set()
        self.wait_visibility()
        self.grab_set()

    def _fill(self):
        words = self.search.get().lower().split()
        self.tree.delete(*self.tree.get_children())
        for _, platform, problems, build_only in self._items:
            if self.ready_only.get() and (build_only or problems):
                continue
            text = " ".join((platform.name, *platform.aliases, platform.arch)).lower()
            if not all(word in text for word in words):
                continue
            if problems:
                status = ". ".join(problem.summary for problem in problems)
            else:
                status = f"build only, {build_only}" if build_only else "ready"
            self.tree.insert(
                "",
                "end",
                iid=platform.name,
                values=(
                    platform.name,
                    platform.arch,
                    platform.runs_on or "real board",
                    status,
                ),
                tags=("failed",) if problems else ("muted",) if build_only else (),
            )
        count = len(self.tree.get_children())
        self.status.set(f"{count} of {len(self._items)} platforms shown")
        self._update_button()

    def _update_button(self):
        state = "normal" if self.tree.selection() else "disabled"
        self.select_button.configure(state=state)

    def _on_double_click(self, event):
        if self.tree.identify_region(event.x, event.y) == "cell":
            self.choose()

    def choose(self):
        rows = self.tree.selection() or self.tree.get_children()
        # Enter in the search field takes the only match.
        if self.tree.selection() or len(rows) == 1:
            self.result = rows[0]
            self.destroy()
