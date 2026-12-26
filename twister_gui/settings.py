"""Remember the user's display choices between starts."""

import json

from .config import SETTINGS_FILE


def load_dark_mode(path=SETTINGS_FILE):
    try:
        return json.loads(path.read_text(encoding="utf-8"))["dark_mode"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def save_dark_mode(dark, path=SETTINGS_FILE):
    path.write_text(json.dumps({"dark_mode": dark}) + "\n", encoding="utf-8")
