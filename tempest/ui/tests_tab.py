"""Test list with search and check boxes."""

import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from ..results import filter_tests, read_plan
from ..runner import ListJob, TwisterError, cached_plan, cached_platforms

CHECKED = "\u2611"
UNCHECKED = "\u2610"
POLL_MS = 100


class TestsTab(ttk.Frame):
    def __init__(self, parent, config, on_run):
        super().__init__(parent, padding=8)
        self.config_data = config
        self.on_run = on_run  # called with plan file, test keys, coverage
        self.run_active = False
        self.tests = []
        self.selected = set()  # keys of checked tests, also when filtered out
        self.rows = {}  # tree row id -> PlannedTest
        self.listed_platform = None
        self.listed_at = ""

        self._job = None
        self._thread = None
        # Tk is not thread safe: the worker only puts its result here.
        self._results = queue.Queue()

        self._build_widgets()
        self.load_platform()

    def _build_widgets(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        top = ttk.Frame(self)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        top.columnconfigure(4, weight=1)

        ttk.Label(top, text="Platform:").grid(row=0, column=0, padx=(0, 4))
        self.platform = tk.StringVar(value=self.config_data.default_platform)
        self.platform_box = ttk.Combobox(top, textvariable=self.platform, width=30)
        self.platform_box.grid(row=0, column=1)
        self.platform_box.bind("<Return>", lambda _event: self.load_platform())
        self.platform_box.bind(
            "<<ComboboxSelected>>", lambda _event: self.load_platform()
        )
        self.refresh_button = ttk.Button(top, text="Refresh", command=self.refresh)
        self.refresh_button.grid(row=0, column=2, padx=(4, 24))

        ttk.Label(top, text="Search:").grid(row=0, column=3, padx=(0, 4))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_args: self.show_tests())
        ttk.Entry(top, textvariable=self.search).grid(row=0, column=4, sticky="ew")

        middle = ttk.Frame(self)
        middle.grid(row=1, column=0, sticky="nsew")
        middle.columnconfigure(0, weight=1)
        middle.rowconfigure(0, weight=1)

        columns = ("checked", "path", "name", "platform", "runnable")
        self.tree = ttk.Treeview(
            middle, columns=columns, show="headings", selectmode="browse"
        )
        for column, text, width, stretch in (
            ("checked", "", 36, False),
            ("path", "Folder", 420, True),
            ("name", "Scenario", 360, True),
            ("platform", "Platform", 140, False),
            ("runnable", "Can run", 80, False),
        ):
            self.tree.heading(column, text=text, anchor="w")
            self.tree.column(column, width=width, stretch=stretch, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(middle, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<space>", self._on_space)

        self.error_text = tk.Text(middle, wrap="word", height=10, state="disabled")

        bottom = ttk.Frame(self)
        bottom.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        bottom.columnconfigure(0, weight=1)
        self.status = tk.StringVar()
        ttk.Label(bottom, textvariable=self.status).grid(row=0, column=0, sticky="w")
        ttk.Button(bottom, text="Clear selection", command=self.clear_selection).grid(
            row=0, column=1
        )
        self.coverage = tk.BooleanVar()
        ttk.Checkbutton(bottom, text="Coverage", variable=self.coverage).grid(
            row=0, column=2, padx=(24, 8)
        )
        self.run_button = ttk.Button(
            bottom, text="Run", command=self._run, style="Accent.TButton"
        )
        self.run_button.grid(row=0, column=3)

    # Loading

    def load_platform(self):
        """Show the saved list of the platform, or ask Twister for it."""
        if self._job is not None:
            return
        platform = self.platform.get().strip()
        if cached_plan(platform).is_file():
            self._show_plan(platform)
        else:
            self.refresh()

    def refresh(self):
        if self._job is not None:
            return
        self._job = ListJob(self.config_data, self.platform.get().strip())
        self._set_loading(True)
        self._thread = threading.Thread(target=self._work, args=(self._job,))
        self._thread.start()
        self.after(POLL_MS, self._poll)

    def _work(self, job):
        try:
            job.run()
            self._results.put(None)
        except (TwisterError, OSError) as err:
            self._results.put(str(err))

    def _poll(self):
        try:
            error = self._results.get_nowait()
        except queue.Empty:
            self.after(POLL_MS, self._poll)
            return
        platform = self._job.platform
        self._job = None
        self._set_loading(False)
        if error is None:
            self._show_plan(platform)
        else:
            self._show_error(f"Twister could not list the tests.\n\n{error}")

    def _set_loading(self, loading):
        state = "disabled" if loading else "normal"
        self.refresh_button.configure(state=state)
        self.platform_box.configure(state=state)
        self._update_run_button()
        if loading:
            self.status.set(f"Asking Twister for the {self._job.platform} tests...")

    def _show_plan(self, platform):
        plan_file = cached_plan(platform)
        try:
            tests = read_plan(plan_file)
            listed_at = datetime.fromtimestamp(plan_file.stat().st_mtime)
        except (OSError, ValueError, KeyError) as err:
            self._show_error(f"Cannot read {plan_file}: {err!r}\n\nPress Refresh.")
            return
        self.tests = tests
        self.listed_platform = platform
        self.listed_at = listed_at.strftime("%Y-%m-%d %H:%M")
        self.selected &= {test.key for test in tests}
        self.platform.set(platform)
        self.platform_box.configure(values=cached_platforms())
        self.error_text.grid_remove()
        self.show_tests()

    def _show_error(self, message):
        """Replace the list, which would belong to another platform."""
        self.tests = []
        self.selected.clear()
        self.listed_platform = None
        self.show_tests()
        self.error_text.configure(state="normal")
        self.error_text.delete("1.0", "end")
        self.error_text.insert("1.0", message)
        self.error_text.configure(state="disabled")
        self.error_text.grid(row=0, column=0, columnspan=2, sticky="nsew")

    # Table

    def show_tests(self):
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        for test in filter_tests(self.tests, self.search.get()):
            row = self.tree.insert(
                "",
                "end",
                values=(
                    CHECKED if test.key in self.selected else UNCHECKED,
                    test.path,
                    test.name,
                    test.platform,
                    "yes" if test.runnable else "build only",
                ),
                tags=() if test.runnable else ("muted",),
            )
            self.rows[row] = test
        self._update_status()

    def set_run_active(self, active):
        self.run_active = active
        self._update_run_button()

    def _update_run_button(self):
        ready = self.selected and self._job is None and not self.run_active
        self.run_button.configure(state="normal" if ready else "disabled")

    def _run(self):
        self.on_run(
            cached_plan(self.listed_platform),
            frozenset(self.selected),
            self.coverage.get(),
        )

    def _update_status(self):
        self._update_run_button()
        if self.listed_platform is None:
            self.status.set("No test list")
            return
        self.status.set(
            f"{len(self.selected)} selected, {len(self.rows)} of "
            f"{len(self.tests)} shown. Listed {self.listed_at}"
        )

    def toggle(self, row):
        key = self.rows[row].key
        self.selected ^= {key}
        self.tree.set(row, "checked", CHECKED if key in self.selected else UNCHECKED)
        self._update_status()

    def clear_selection(self):
        self.selected.clear()
        for row in self.rows:
            self.tree.set(row, "checked", UNCHECKED)
        self._update_run_button()
        if self._job is None:
            self._update_status()

    def _on_click(self, event):
        if self.tree.identify_region(event.x, event.y) == "cell":
            self.toggle(self.tree.identify_row(event.y))

    def _on_space(self, _event):
        for row in self.tree.selection():
            self.toggle(row)
        return "break"

    def shutdown(self):
        """Stop a running listing so that no process is left behind."""
        if self._job is not None:
            self._job.cancel()
            self._thread.join(timeout=5)
