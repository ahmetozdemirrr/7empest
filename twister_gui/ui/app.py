"""Main window."""

import tkinter as tk
from tkinter import ttk

from .tests_tab import TestsTab


class App(tk.Tk):
    def __init__(self, config):
        super().__init__(className="TwisterGui")
        self.title("Twister GUI")
        self.geometry("1100x700")
        self.minsize(700, 400)
        ttk.Style(self).theme_use("clam")

        tabs = ttk.Notebook(self)
        tabs.pack(fill="both", expand=True)
        self.tests_tab = TestsTab(tabs, config)
        tabs.add(self.tests_tab, text="Tests")

        self.protocol("WM_DELETE_WINDOW", self.close)

    def close(self):
        self.tests_tab.shutdown()
        self.destroy()
