#!/usr/bin/env python3
"""Start the Twister GUI."""

import signal
import sys
import tkinter
from tkinter import messagebox

from twister_gui.config import ConfigError, load_config
from twister_gui.ui.app import App


def show_error(message):
    """Show an error to a user who started the app without a terminal."""
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        return  # no display either
    root.withdraw()
    messagebox.showerror("Twister GUI", message)
    root.destroy()


def main():
    try:
        config = load_config()
    except ConfigError as err:
        message = f"config.json: {err}"
        if not sys.stderr.isatty():
            show_error(message)
        sys.exit(message)
    # A shell may start us with SIGINT ignored. Twister would inherit that and
    # could not be stopped cleanly.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    App(config).mainloop()


if __name__ == "__main__":
    main()
