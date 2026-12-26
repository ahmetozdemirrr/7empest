"""Main window."""

import tkinter as tk
from tkinter import messagebox, ttk

from ..settings import load_dark_mode, save_dark_mode
from .run_tab import RunTab
from .tests_tab import TestsTab
from .theme import apply_theme


class App(tk.Tk):
    def __init__(self, config):
        super().__init__(className="TwisterGui")
        self.title("Twister GUI")
        self.geometry("1100x700")
        self.minsize(700, 400)
        self._closing = False

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.tests_tab = TestsTab(self.tabs, config, self.start_run)
        self.tabs.add(self.tests_tab, text="Tests")
        self.run_tab = RunTab(self.tabs, config, self._run_state_changed)
        self.tabs.add(self.run_tab, text="Run")

        self.dark = tk.BooleanVar(value=load_dark_mode())
        toggle = ttk.Checkbutton(
            self, text="Dark mode", variable=self.dark, command=self._change_theme
        )
        toggle.place(relx=1, x=-10, y=4, anchor="ne")
        apply_theme(self, self.dark.get())

        self.protocol("WM_DELETE_WINDOW", self.close)

    def start_run(self, plan_file, keys, coverage):
        try:
            self.run_tab.start(plan_file, keys, coverage)
        except (OSError, ValueError, KeyError, RuntimeError) as err:
            messagebox.showerror("Cannot start the run", str(err), parent=self)
            return
        self.tabs.select(self.run_tab)

    def _run_state_changed(self, active):
        self.tests_tab.set_run_active(active)
        if self._closing and not active:
            self.after_idle(self._quit)

    def _change_theme(self):
        apply_theme(self, self.dark.get())
        try:
            save_dark_mode(self.dark.get())
        except OSError as err:
            messagebox.showerror("Cannot save the setting", str(err), parent=self)

    def close(self):
        if self.run_tab.running:
            if not self._closing and messagebox.askokcancel(
                "Run in progress", "Stop the run and quit?", parent=self
            ):
                self._closing = True
                self.run_tab.stop()
                if not self.run_tab.running:  # it ended while the dialog was open
                    self._quit()
            return
        self._quit()

    def _quit(self):
        self.tests_tab.shutdown()
        self.destroy()
