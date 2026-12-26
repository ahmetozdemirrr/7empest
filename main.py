#!/usr/bin/env python3
"""Start the Twister GUI."""

import signal
import sys

from twister_gui.config import ConfigError, load_config
from twister_gui.ui.app import App


def main():
    try:
        config = load_config()
    except ConfigError as err:
        sys.exit(f"config.json: {err}")
    # A shell may start us with SIGINT ignored. Twister would inherit that and
    # could not be stopped cleanly.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    App(config).mainloop()


if __name__ == "__main__":
    main()
