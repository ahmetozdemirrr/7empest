"""List and delete the run folders below runs/. No GUI code here."""

import fcntl
import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import RUNS_DIR


@dataclass(frozen=True)
class Run:
    folder: Path
    started: datetime
    state: str  # running, finished, stopped, error or interrupted
    seconds: float | None
    coverage: bool


def is_run_active(runs_dir=RUNS_DIR):
    """Tell whether any GUI or Twister process still holds the run lock."""
    try:
        with open(Path(runs_dir) / ".lock") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except FileNotFoundError:
        pass
    return False


def list_runs(runs_dir=RUNS_DIR):
    """Return all runs, newest first. Folders without run.json are ignored."""
    runs = []
    active = is_run_active(runs_dir)
    for file in Path(runs_dir).glob("*/run.json"):
        try:
            info = json.loads(file.read_text(encoding="utf-8"))
            state = info["state"]
            if state == "running" and not active:
                # The GUI was killed before it could save the outcome.
                done = (file.parent / "out" / "twister.json").is_file()
                state = "finished" if done else "interrupted"
            runs.append(
                Run(
                    folder=file.parent,
                    started=datetime.fromisoformat(info["started"]),
                    state=state,
                    seconds=info["seconds"],
                    coverage=info["coverage"],
                )
            )
        except (OSError, ValueError, KeyError):
            continue  # damaged or not ours
    return sorted(runs, key=lambda run: run.folder.name, reverse=True)


def delete_run(folder, runs_dir=RUNS_DIR):
    """Delete one run folder. Refuse anything else, also a running one."""
    folder = Path(folder)
    if (
        folder.is_symlink()
        or folder.resolve().parent != Path(runs_dir).resolve()
        or not (folder / "run.json").is_file()
    ):
        raise ValueError(f"not a run folder: {folder}")
    if any(r.folder == folder and r.state == "running" for r in list_runs(runs_dir)):
        raise ValueError("this run is still active")
    shutil.rmtree(folder)
