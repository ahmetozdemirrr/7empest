"""Results of one run: every test with its reason and logs, and coverage."""

import re
import tkinter as tk
from tkinter import ttk

from ..logs import read_log
from ..results import count_statuses, find_reason, read_run, unique_names
from .coverage_view import CoverageView

LOGS = (("Test output", "handler.log"), ("Build log", "build.log"))
PROBLEM = re.compile(r"Assertion failed at|ZEPHYR FATAL ERROR|\berror:|CMake Error")
STATUS_TAGS = {
    "PASSED": "passed",
    "FAILED": "failed",
    "ERROR": "failed",
    "SKIPPED": "skipped",
    "BLOCKED": "skipped",
}


class ResultsWindow(tk.Toplevel):
    def __init__(self, parent, run):
        super().__init__(parent)
        self.run = run
        self.results = {}  # tree row id -> SuiteResult, also for its test cases
        self.title(f"Results of {run.started:%Y-%m-%d %H:%M}")
        self.geometry("1100x720")
        self.minsize(700, 450)

        body = ttk.Frame(self, padding=8)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)
        self.summary = tk.StringVar()
        ttk.Label(body, textvariable=self.summary).grid(
            row=0, column=0, sticky="w", pady=(0, 8)
        )
        panes = ttk.PanedWindow(body, orient="vertical")
        self.coverage = None
        if run.coverage:
            self.tabs = ttk.Notebook(body)
            self.tabs.grid(row=1, column=0, sticky="nsew")
            self.tabs.add(panes, text="Tests")
            self.coverage = CoverageView(self.tabs, run.folder)
            self.tabs.add(self.coverage, text="Coverage")
        else:
            panes.grid(row=1, column=0, sticky="nsew")
        panes.add(self._build_table(panes), weight=2)
        panes.add(self._build_details(panes), weight=3)

    def _build_table(self, parent):
        frame = ttk.Frame(parent)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            frame,
            columns=("status", "platform", "time", "build", "path"),
            selectmode="browse",
            height=8,
        )
        for column, text, width, stretch in (
            ("#0", "Test", 380, True),
            ("status", "Result", 100, False),
            ("platform", "Platform", 130, False),
            ("time", "Run time", 80, False),
            ("build", "Build time", 90, False),
            ("path", "Folder", 300, True),
        ):
            self.tree.heading(column, text=text, anchor="w")
            self.tree.column(column, width=width, stretch=stretch, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(frame, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._show_details())
        return frame

    def _build_details(self, parent):
        frame = ttk.Frame(parent, padding=(0, 8, 0, 0))
        frame.columnconfigure(2, weight=1)
        frame.rowconfigure(1, weight=1)
        self.reason = tk.Text(frame, height=4, wrap="word", state="disabled")
        self.log_name = tk.StringVar(value=LOGS[0][1])
        self.log_buttons = {}
        for column, (text, name) in enumerate(LOGS):
            button = ttk.Radiobutton(
                frame,
                text=text,
                value=name,
                variable=self.log_name,
                command=self._show_log,
            )
            button.grid(row=3, column=column, sticky="w", padx=(0, 16), pady=(4, 0))
            self.log_buttons[name] = button
        self.log = tk.Text(frame, wrap="none", state="disabled", font="TkFixedFont")
        self.log.grid(row=1, column=0, columnspan=3, sticky="nsew")
        vertical = ttk.Scrollbar(frame, command=self.log.yview)
        vertical.grid(row=1, column=3, sticky="ns")
        horizontal = ttk.Scrollbar(
            frame, orient="horizontal", command=self.log.xview
        )
        horizontal.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.log.configure(
            yscrollcommand=vertical.set, xscrollcommand=horizontal.set
        )
        return frame

    def load(self):
        """Read the run and fill the table. Errors are left to the caller."""
        results = read_run(self.run.folder)
        self.summary.set(f"{count_statuses(results)}  (run {self.run.state})")
        for name, result in zip(unique_names(results), results, strict=True):
            row = self.tree.insert(
                "",
                "end",
                text=name,
                values=(
                    result.status,
                    result.platform,
                    f"{result.seconds:.2f} s",
                    f"{result.build_seconds:.2f} s",
                    result.path,
                ),
                tags=(STATUS_TAGS.get(result.status, "muted"),),
                # Show at once which test function has failed.
                open=result.status == "FAILED",
            )
            self.results[row] = result
            for case in result.cases:
                child = self.tree.insert(
                    row,
                    "end",
                    text=case.name,
                    values=(case.status, "", f"{case.seconds:.2f} s", "", case.reason),
                    tags=(STATUS_TAGS.get(case.status, "muted"),),
                )
                self.results[child] = result
        rows = self.tree.get_children()
        if rows:
            self.tree.selection_set(rows[0])
            self.tree.focus(rows[0])

    def _show_details(self):
        rows = self.tree.selection()
        if not rows:
            return
        result = self.results[rows[0]]
        try:
            handler_log = read_log(result.build_dir / "handler.log")
        except OSError:
            handler_log = ""
        reason = find_reason(result, handler_log)
        if reason:
            self._set_text(self.reason, reason)
            self.reason.configure(height=min(8, reason.count("\n") + 1))
            self.reason.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        else:
            self.reason.grid_remove()

        existing = [n for _, n in LOGS if (result.build_dir / n).is_file()]
        for name, button in self.log_buttons.items():
            button.configure(state="normal" if name in existing else "disabled")
        # A test that did not build has no output of its own.
        self.log_name.set(existing[0] if existing else LOGS[0][1])
        self._show_log()

    def _show_log(self):
        rows = self.tree.selection()
        if not rows:
            return
        result = self.results[rows[0]]
        try:
            text = read_log(result.build_dir / self.log_name.get())
        except FileNotFoundError:
            text = "No log. The test was not started."
        except OSError as err:
            text = f"Cannot read the log: {err}"
        self._set_text(self.log, text)
        first = None
        for number, line in enumerate(text.split("\n"), start=1):
            if PROBLEM.search(line):
                self.log.tag_add("problem", f"{number}.0", f"{number}.end")
                first = first or number
        if first is not None:
            self.log.see(f"{first}.0")

    @staticmethod
    def _set_text(widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")
