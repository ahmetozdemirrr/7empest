"""Test tree with search and check boxes."""

import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from ..platforms import Checker, find_platform, read_platforms
from ..results import filter_tests, read_plan
from ..runner import (
    ListJob,
    TwisterError,
    cached_plan,
    cached_platforms,
    platforms_file,
)
from ..tree import build_tree
from .checkbox import create_images
from .platform_dialog import PlatformDialog

POLL_MS = 100
# A folder is selected with one click, so ask before a run gets large.
ASK_ABOVE_TESTS = 20
MB_PER_TEST = 25
MB_PER_TEST_COVERAGE = 70


class TestsTab(ttk.Frame):
    def __init__(self, parent, config, on_run):
        super().__init__(parent, padding=8)
        self.config_data = config
        self.on_run = on_run  # called with plan file, test keys, coverage
        self.run_active = False
        self.tests = []
        self.selected = set()  # keys of checked tests, also when filtered out
        self.nodes = ()  # top level of the whole tree
        self.shown = set()  # keys of the tests that match the search
        self.rows = {}  # tree row id -> Node, only for shown nodes
        self.opened = set()  # paths of folders the user has opened
        self.platforms = []  # everything Zephyr supports
        self.checker = Checker(config)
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
        top.columnconfigure(5, weight=1)

        ttk.Label(top, text="Platform:").grid(row=0, column=0, padx=(0, 4))
        self.platform = tk.StringVar(value=self.config_data.default_platform)
        self.platform_box = ttk.Combobox(top, textvariable=self.platform, width=30)
        self.platform_box.grid(row=0, column=1)
        self.platform_box.bind("<Return>", lambda _event: self.load_platform())
        self.platform_box.bind(
            "<<ComboboxSelected>>", lambda _event: self.load_platform()
        )
        self.browse_button = ttk.Button(top, text="Browse", command=self.browse)
        self.browse_button.grid(row=0, column=2, padx=4)
        self.refresh_button = ttk.Button(top, text="Refresh", command=self.refresh)
        self.refresh_button.grid(row=0, column=3, padx=(0, 24))

        ttk.Label(top, text="Search tests:").grid(row=0, column=4, padx=(0, 4))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_args: self.show_tests())
        ttk.Entry(top, textvariable=self.search).grid(row=0, column=5, sticky="ew")
        self.note = tk.StringVar()  # what to know about the platform
        self.note_label = ttk.Label(top, textvariable=self.note)

        middle = ttk.Frame(self)
        middle.grid(row=1, column=0, sticky="nsew")
        middle.columnconfigure(0, weight=1)
        middle.rowconfigure(0, weight=1)

        self.images = create_images(self)
        columns = ("tests", "runnable", "platform", "path")
        self.tree = ttk.Treeview(middle, columns=columns, selectmode="browse")
        for column, text, width, stretch in (
            ("#0", "Test", 460, True),
            ("tests", "Selected", 90, False),
            ("runnable", "Can run", 80, False),
            ("platform", "Platform", 130, False),
            ("path", "Folder", 300, True),
        ):
            self.tree.heading(column, text=text, anchor="w")
            self.tree.column(column, width=width, stretch=stretch, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(middle, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<Double-1>", self._on_click)
        self.tree.bind("<<TreeviewOpen>>", lambda _event: self._remember_open(True))
        self.tree.bind("<<TreeviewClose>>", lambda _event: self._remember_open(False))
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
        if not self.platforms:
            self._load_platforms()
        known = find_platform(self.platforms, platform)
        if known is not None:
            platform = known.name
        if self.platforms and cached_plan(platform).is_file():
            self._show_plan(platform)
        else:
            self.refresh()

    def _load_platforms(self):
        try:
            self.platforms = read_platforms(platforms_file())
        except (OSError, ValueError, KeyError):
            self.platforms = []  # not listed yet

    def browse(self):
        """Choose one of all platforms."""
        dialog = PlatformDialog(self, self.platforms, self.checker, self.platform.get())
        self.wait_window(dialog)
        if dialog.result is not None:
            self.platform.set(dialog.result)
            self.load_platform()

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
        self._load_platforms()
        self._set_loading(False)
        if error is None:
            self._show_plan(platform)
        else:
            self._show_error(f"Twister could not list the tests.\n\n{error}")

    def _set_loading(self, loading):
        state = "disabled" if loading else "normal"
        self.refresh_button.configure(state=state)
        self.platform_box.configure(state=state)
        self.browse_button.configure(state=state)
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
        self.nodes = build_tree(tests)
        self.listed_platform = platform
        self.listed_at = listed_at.strftime("%Y-%m-%d %H:%M")
        self.selected &= {test.key for test in tests}
        self.platform.set(platform)
        self.platform_box.configure(values=cached_platforms())
        self.error_text.grid_remove()
        self._update_note()
        self.show_tests()
        if not tests:
            reasons = "".join(f"\n\n{p.summary}.\n{p.solution}" for p in self._problems())
            self._show_message(f"Twister has no tests for {platform}.{reasons}")

    def _show_error(self, message):
        """Replace the list, which would belong to another platform."""
        self.tests = []
        self.nodes = ()
        self.selected.clear()
        self.listed_platform = None
        self._update_note()
        self.show_tests()
        self._show_message(message)

    def _show_message(self, message):
        self.error_text.configure(state="normal")
        self.error_text.delete("1.0", "end")
        self.error_text.insert("1.0", message)
        self.error_text.configure(state="disabled")
        self.error_text.grid(row=0, column=0, columnspan=2, sticky="nsew")

    def _problems(self):
        platform = find_platform(self.platforms, self.listed_platform)
        return [] if platform is None else self.checker.problems(platform)

    def _update_note(self):
        platform = find_platform(self.platforms, self.listed_platform)
        problems = self._problems()
        if problems:
            text = ". ".join(problem.summary for problem in problems)
            hint = " Select a test and press Run to see how to fix it." if self.tests else ""
            self.note.set(f"{text}.{hint}")
        elif platform and (reason := self.checker.build_only_reason(platform)):
            self.note.set(f"The tests are built but not run: {platform.name} {reason}.")
        else:
            self.note_label.grid_remove()
            return
        self.note_label.configure(style="Error.TLabel" if problems else "Muted.TLabel")
        self.note_label.grid(row=1, column=0, columnspan=6, sticky="w", pady=(6, 0))

    # Tree

    def show_tests(self):
        """Fill the tree. A search hides other tests and opens all folders."""
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        query = self.search.get()
        self.shown = {test.key for test in filter_tests(self.tests, query)}
        for node in self.nodes:
            self._insert("", node, open_all=bool(query.strip()))
        self._update_checks()

    def _insert(self, parent, node, open_all):
        if not any(test.key in self.shown for test in node.tests):
            return
        test = node.test
        row = self.tree.insert(
            parent,
            "end",
            text=f" {node.name}",
            open=open_all or node.path in self.opened,
            tags=("muted",) if test is not None and not test.runnable else (),
        )
        if test is not None:
            self.tree.set(row, "runnable", "yes" if test.runnable else "build only")
            self.tree.set(row, "platform", test.platform)
            self.tree.set(row, "path", test.path)
        self.rows[row] = node
        for child in node.children:
            self._insert(row, child, open_all)

    def _shown_keys(self, node):
        return {test.key for test in node.tests} & self.shown

    def _update_checks(self):
        for row, node in self.rows.items():
            keys = self._shown_keys(node)
            count = len(keys & self.selected)
            state = "all" if count == len(keys) else "some" if count else "none"
            self.tree.item(row, image=self.images[state])
            if node.test is None:
                self.tree.set(row, "tests", f"{count} / {len(keys)}")
        self._update_status()

    def set_run_active(self, active):
        self.run_active = active
        self._update_run_button()

    def _update_run_button(self):
        ready = self.selected and self._job is None and not self.run_active
        self.run_button.configure(state="normal" if ready else "disabled")

    def _run(self):
        # The tools may have been installed since the last check.
        self.checker = Checker(self.config_data)
        self._update_note()
        if problems := self._problems():
            text = "\n\n".join(f"{p.summary}.\n{p.solution}" for p in problems)
            messagebox.showerror(
                f"Cannot run tests on {self.listed_platform}", text, parent=self
            )
            return
        count = len(self.selected)
        if count > ASK_ABOVE_TESTS:
            size = MB_PER_TEST_COVERAGE if self.coverage.get() else MB_PER_TEST
            if not messagebox.askokcancel(
                "Large run",
                f"Run {count} tests? They may need about "
                f"{count * size / 1000:.1f} GB on disk.",
                parent=self,
            ):
                return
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
            f"{len(self.selected)} selected, {len(self.shown)} of "
            f"{len(self.tests)} shown. Listed {self.listed_at}"
        )

    def toggle(self, row):
        """Select all shown tests of a row, or none if all are selected."""
        keys = self._shown_keys(self.rows[row])
        if keys <= self.selected:
            self.selected -= keys
        else:
            self.selected |= keys
        self._update_checks()

    def clear_selection(self):
        self.selected.clear()
        self._update_checks()

    def _on_click(self, event):
        """Box: select. Folder name: open or close. Test: select."""
        row = self.tree.identify_row(event.y)
        region = self.tree.identify_region(event.x, event.y)
        element = self.tree.identify_element(event.x, event.y)
        if not row or region not in ("tree", "cell") or "indicator" in element:
            return None  # Tk handles headings and the open/close arrow
        self.tree.focus_set()
        self.tree.focus(row)
        self.tree.selection_set(row)
        if "image" in element or self.rows[row].test is not None:
            self.toggle(row)
        else:
            is_open = not self.tree.item(row, "open")
            self.tree.item(row, open=is_open)
            self._remember_open(is_open)
        return "break"

    def _remember_open(self, is_open):
        # A search opens every folder, which is not the user's choice.
        node = self.rows.get(self.tree.focus())
        if node is None or self.search.get().strip():
            return
        if is_open:
            self.opened.add(node.path)
        else:
            self.opened.discard(node.path)

    def _on_space(self, _event):
        for row in self.tree.selection():
            self.toggle(row)
        return "break"

    def shutdown(self):
        """Stop a running listing so that no process is left behind."""
        if self._job is not None:
            self._job.cancel()
            self._thread.join(timeout=5)
