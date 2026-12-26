"""Table of old runs."""

import tkinter as tk
from tkinter import messagebox, ttk

from ..history import delete_run, list_runs
from ..results import count_statuses, read_run


class HistoryTab(ttk.Frame):
    def __init__(self, parent, on_open):
        super().__init__(parent, padding=8)
        self.on_open = on_open  # called with a Run
        self.runs = {}  # tree row id -> Run
        self._texts = {}  # folder -> (tests, result), old runs do not change

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        columns = ("started", "tests", "result", "state", "coverage", "time")
        self.tree = ttk.Treeview(
            self, columns=columns, show="headings", selectmode="browse"
        )
        for column, text, width, stretch in (
            ("started", "Started", 150, False),
            ("tests", "Tests", 330, True),
            ("result", "Result", 240, True),
            ("state", "State", 100, False),
            ("coverage", "Coverage", 90, False),
            ("time", "Time", 80, False),
        ):
            self.tree.heading(column, text=text, anchor="w")
            self.tree.column(column, width=width, stretch=stretch, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(self, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._update_buttons())
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Return>", lambda _event: self.open_selected())
        self.tree.bind("<Delete>", lambda _event: self.delete_selected())

        bottom = ttk.Frame(self)
        bottom.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        bottom.columnconfigure(0, weight=1)
        self.status = tk.StringVar()
        ttk.Label(bottom, textvariable=self.status).grid(row=0, column=0, sticky="w")
        self.delete_button = ttk.Button(
            bottom, text="Delete", command=self.delete_selected
        )
        self.delete_button.grid(row=0, column=1, padx=(0, 8))
        self.open_button = ttk.Button(
            bottom, text="Open", command=self.open_selected, style="Accent.TButton"
        )
        self.open_button.grid(row=0, column=2)
        self.reload()

    def reload(self):
        selected = self.selected_run()
        self.tree.delete(*self.tree.get_children())
        self.runs.clear()
        for run in list_runs():
            tests, result = self._describe(run)
            row = self.tree.insert(
                "",
                "end",
                values=(
                    run.started.strftime("%Y-%m-%d %H:%M"),
                    tests,
                    result,
                    run.state,
                    "yes" if run.coverage else "",
                    "" if run.seconds is None else f"{run.seconds:.0f} s",
                ),
                tags=("failed",) if "failed" in result or "error" in result else (),
            )
            self.runs[row] = run
            if selected is not None and run.folder == selected.folder:
                self.tree.selection_set(row)
        self.status.set("1 run" if len(self.runs) == 1 else f"{len(self.runs)} runs")
        self._update_buttons()

    def _describe(self, run):
        if run.state == "running":
            return "", ""
        if run.folder not in self._texts:
            try:
                results = read_run(run.folder)
            except (OSError, ValueError, KeyError) as err:
                return "", f"cannot read: {err}"
            names = sorted(result.name for result in results)
            tests = names[0] if names else ""
            if len(names) > 1:
                tests += f" and {len(names) - 1} more"
            self._texts[run.folder] = (tests, count_statuses(results))
        return self._texts[run.folder]

    def selected_run(self):
        rows = self.tree.selection()
        return self.runs.get(rows[0]) if rows else None

    def _update_buttons(self):
        run = self.selected_run()
        state = "disabled" if run is None or run.state == "running" else "normal"
        self.open_button.configure(state=state)
        self.delete_button.configure(state=state)

    def _on_double_click(self, event):
        if self.tree.identify_region(event.x, event.y) == "cell":
            self.open_selected()

    def open_selected(self):
        run = self.selected_run()
        if run is not None and run.state != "running":
            self.on_open(run)

    def delete_selected(self):
        run = self.selected_run()
        if run is None or run.state == "running":
            return
        question = f"Delete the run of {run.started:%Y-%m-%d %H:%M} and its logs?"
        if not messagebox.askokcancel("Delete run", question, parent=self):
            return
        try:
            delete_run(run.folder)
        except (OSError, ValueError) as err:
            messagebox.showerror("Cannot delete the run", str(err), parent=self)
        self._texts.pop(run.folder, None)
        self.reload()
