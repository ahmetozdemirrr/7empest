"""Live log of the current run and the Stop button."""

import tkinter as tk
from tkinter import ttk

from ..logs import RunLogs
from ..runner import RunJob

POLL_MS = 250
MAX_LINES = 20000  # older lines leave the window but stay in the log files


class RunTab(ttk.Frame):
    def __init__(self, parent, config, on_state):
        super().__init__(parent, padding=8)
        self.config_data = config
        self.on_state = on_state  # called with True on start, False at the end
        self.job = None
        self._logs = None
        self._last_title = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.status = tk.StringVar(value="No run yet. Select tests and press Run.")
        ttk.Label(self, textvariable=self.status).grid(row=0, column=0, sticky="w")
        self.stop_button = ttk.Button(
            self, text="Stop", command=self.stop, state="disabled"
        )
        self.stop_button.grid(row=0, column=1, columnspan=2, pady=(0, 8))
        self.log = tk.Text(self, wrap="none", state="disabled", font="TkFixedFont")
        self.log.grid(row=1, column=0, columnspan=2, sticky="nsew")
        vertical = ttk.Scrollbar(self, command=self.log.yview)
        vertical.grid(row=1, column=2, sticky="ns")
        horizontal = ttk.Scrollbar(
            self, orient="horizontal", command=self.log.xview
        )
        horizontal.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.log.configure(
            yscrollcommand=vertical.set, xscrollcommand=horizontal.set
        )

    @property
    def running(self):
        return self.job is not None and self.job.info["state"] == "running"

    def start(self, plan_file, keys, coverage):
        """Start a run. Errors from RunJob are left to the caller."""
        self.job = RunJob(self.config_data, plan_file, keys, coverage)
        self._logs = RunLogs(self.job.folder)
        self._last_title = None
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.on_state(True)
        self._poll()

    def stop(self):
        if self.running:
            self.job.stop()
            self.stop_button.configure(state="disabled")
            self._show_status()

    def _poll(self):
        over = self.job.poll()
        self._append(self._logs.read_new(final=over))
        self._show_status()
        if not over:
            self.after(POLL_MS, self._poll)
            return
        # One call reads a limited amount, so fetch what is left.
        while chunks := self._logs.read_new(final=True):
            self._append(chunks)
        self.stop_button.configure(state="disabled")
        self.on_state(False)

    def _show_status(self):
        info = self.job.info
        seconds = int(self.job.seconds if self.running else info["seconds"])
        clock = f"{seconds // 60:02}:{seconds % 60:02}"
        if self.running:
            word = "Stopping" if self.job.stopping else "Running"
            tests = "1 test" if info["tests"] == 1 else f"{info['tests']} tests"
            self.status.set(f"{word} {tests}  {clock}")
        else:
            self.status.set(
                f"{info['state'].capitalize()}  {clock}  "
                f"(exit code {info['exit_code']})"
            )

    def _append(self, chunks):
        if not chunks:
            return
        at_end = self.log.yview()[1] >= 0.999
        self.log.configure(state="normal")
        for title, text in chunks:
            if title != self._last_title:
                self.log.insert("end", f"--- {title} ---\n", "title")
                self._last_title = title
            self.log.insert("end", text if text.endswith("\n") else text + "\n")
        extra = int(self.log.index("end-1c").split(".")[0]) - MAX_LINES
        if extra > 0:
            self.log.delete("1.0", f"{extra + 1}.0")
        self.log.configure(state="disabled")
        if at_end:  # do not move the view while the user reads older lines
            self.log.see("end")
