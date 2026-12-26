"""Line and branch coverage of a run, file by file."""

import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from ..results import coverage_report, read_coverage

COLUMNS = (
    ("path", "File", 480, True),
    ("line_percent", "Line %", 90, False),
    ("line_covered", "Lines", 110, False),
    ("branch_percent", "Branch %", 90, False),
    ("branch_covered", "Branches", 110, False),
)


def percent(value):
    return "-" if value is None else f"{value:.1f}%"


class CoverageView(ttk.Frame):
    def __init__(self, parent, run_folder):
        super().__init__(parent, padding=(0, 8, 0, 0))
        self.report = coverage_report(run_folder)
        self.files = []
        self._sort_column = "path"
        self._descending = False

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        top = ttk.Frame(self)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Search:").grid(row=0, column=0, padx=(0, 4))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_args: self._show_files())
        ttk.Entry(top, textvariable=self.search).grid(row=0, column=1, sticky="ew")
        self.report_button = ttk.Button(
            top,
            text="Open HTML report",
            command=self._open_report,
            style="Accent.TButton",
            state="normal" if self.report.is_file() else "disabled",
        )
        self.report_button.grid(row=0, column=2, padx=(8, 0))

        self.tree = ttk.Treeview(
            self,
            columns=[column for column, *_ in COLUMNS],
            show="headings",
            selectmode="browse",
        )
        for column, _text, width, stretch in COLUMNS:
            anchor = "w" if column == "path" else "e"
            self.tree.heading(
                column, anchor=anchor, command=lambda c=column: self.sort_by(c)
            )
            self.tree.column(column, width=width, stretch=stretch, anchor=anchor)
        self.tree.grid(row=1, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(self, command=self.tree.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status).grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )
        self._load(run_folder)

    def _load(self, run_folder):
        try:
            coverage = read_coverage(run_folder)
        except (OSError, ValueError, KeyError) as err:
            self.status.set(f"Cannot read the coverage data: {err!r}")
            return
        if coverage is None:
            self.status.set("No coverage data. The run may have been stopped or failed.")
            return
        self.total, self.files = coverage
        self._show_files()

    def sort_by(self, column):
        """Sort by a column, or reverse the order if it is the current one."""
        self._descending = column == self._sort_column and not self._descending
        self._sort_column = column
        self._show_files()

    def _show_files(self):
        if not self.files:
            return
        for column, text, *_ in COLUMNS:
            arrow = ""
            if column == self._sort_column:
                arrow = " \u25bc" if self._descending else " \u25b2"
            self.tree.heading(column, text=text + arrow)

        words = self.search.get().lower().split()
        shown = [f for f in self.files if all(w in f.path.lower() for w in words)]
        # Files without a percentage come last in both directions.
        known = [f for f in shown if getattr(f, self._sort_column) is not None]
        known.sort(
            key=lambda f: getattr(f, self._sort_column), reverse=self._descending
        )
        unknown = [f for f in shown if getattr(f, self._sort_column) is None]

        self.tree.delete(*self.tree.get_children())
        for file in known + unknown:
            self.tree.insert(
                "",
                "end",
                values=(
                    file.path,
                    percent(file.line_percent),
                    f"{file.line_covered} / {file.line_total}",
                    percent(file.branch_percent),
                    f"{file.branch_covered} / {file.branch_total}",
                ),
                tags=() if file.line_covered else ("muted",),
            )
        self.status.set(
            f"{len(shown)} of {len(self.files)} files shown. All files together: "
            f"line {percent(self.total.line_percent)}, "
            f"branch {percent(self.total.branch_percent)}"
        )

    def _open_report(self):
        if not webbrowser.open(self.report.as_uri()):
            messagebox.showerror(
                "Cannot open a browser", f"Open this file yourself:\n{self.report}",
                parent=self,
            )  # fmt: skip
