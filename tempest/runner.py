"""Build Twister commands and run them. No GUI code here."""

import fcntl
import json
import os
import signal
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, unquote

from .config import CACHE_DIR, EXAMPLES_DIR, RUNS_DIR
from .platforms import find_platform, read_platforms, similar_names
from .results import select_from_plan

STOP_GRACE_SECONDS = 10


class TwisterError(Exception):
    """Twister failed. The message holds its raw output."""


def twister_env(config):
    """Environment for Twister, equivalent to activating the venv."""
    env = os.environ.copy()
    env.update(
        ZEPHYR_BASE=str(config.zephyr_base),
        ZEPHYR_TOOLCHAIN_VARIANT=config.toolchain_variant,
        ZEPHYR_SDK_INSTALL_DIR=str(config.sdk_dir),
        VIRTUAL_ENV=str(config.venv),
        PATH=f"{config.venv / 'bin'}{os.pathsep}{env.get('PATH', os.defpath)}",
        # Keep __pycache__ folders out of the Zephyr tree.
        PYTHONDONTWRITEBYTECODE="1",
        # Write log lines at once, the GUI shows them live.
        PYTHONUNBUFFERED="1",
    )
    return env


def _base_command(config):
    command = [str(config.venv / "bin" / "west"), "twister"]
    for root in (*config.test_roots, EXAMPLES_DIR):
        command += ["-T", str(config.zephyr_base / root)]
    return command


def run_command(config, tests_file, outdir, coverage_platforms=()):
    # -v prints one line per finished test.
    command = _base_command(config)
    command += ["-v", "--load-tests", str(tests_file), "-O", str(outdir)]
    if coverage_platforms:
        command += ["--coverage", "--coverage-tool", "gcovr"]
        command += ["--coverage-formats", "html"]
        # Twister defaults to the -p platforms, which --load-tests does not
        # set. Without this the coverage report is empty.
        for platform in coverage_platforms:
            command += [f"--coverage-platform={platform}"]
    return command


def list_command(config, platform, plan_file, outdir):
    command = _base_command(config)
    # "--platform=X" keeps a value that starts with "-" from being an option.
    command += [f"--platform={platform}"]
    command += ["--save-tests", str(plan_file), "-O", str(outdir)]
    return command


def cached_plan(platform, cache_dir=CACHE_DIR):
    """Path of the saved test list of a platform. The file may not exist."""
    return Path(cache_dir) / f"plan-{quote(platform, safe='')}.json"


def platforms_file(cache_dir=CACHE_DIR):
    """Path of the saved list of all platforms. The file may not exist."""
    return Path(cache_dir) / "platforms.json"


def cached_platforms(cache_dir=CACHE_DIR):
    return sorted(
        unquote(file.stem.removeprefix("plan-"))
        for file in Path(cache_dir).glob("plan-*.json")
    )


class ListJob:
    """Ask Twister for the tests of one platform and cache the answer."""

    def __init__(self, config, platform, cache_dir=CACHE_DIR):
        self.config = config
        self.platform = platform  # run() replaces a short name by the full one
        self.cache_dir = Path(cache_dir)
        self._process = None
        self._cancelled = False

    def run(self):
        """Block until both lists are saved."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.cache_dir, prefix="list-") as tmp:
            # Boards can be added too, so load the platforms again each time.
            script = Path(__file__).with_name("list_platforms.py")
            file = Path(tmp) / "platforms.json"
            python = str(self.config.venv / "bin" / "python")
            self._call([python, str(script), str(file)], file)
            os.replace(file, platforms_file(self.cache_dir))

            platforms = read_platforms(platforms_file(self.cache_dir))
            known = find_platform(platforms, self.platform)
            if known is not None:
                self.platform = known.name
            file = Path(tmp) / "plan.json"
            try:
                self._call(
                    list_command(self.config, self.platform, file, Path(tmp) / "out"),
                    file,
                )
            except TwisterError as err:
                if known is not None:
                    raise
                # Twister decides: it also accepts names that are not listed.
                message = f'Platform "{self.platform}" was not found.'
                if names := similar_names(platforms, self.platform):
                    message += f"\nDid you mean: {', '.join(names)}?"
                message += "\nPress Browse to see all platforms."
                raise TwisterError(f"{message}\n\n{err}") from err
            os.replace(file, cached_plan(self.platform, self.cache_dir))

    def _call(self, command, result_file):
        """Run a command that has to write result_file."""
        self._process = subprocess.Popen(
            command,
            cwd=self.config.zephyr_base,
            env=twister_env(self.config),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        if self._cancelled:
            self._process.terminate()
        output, _ = self._process.communicate()
        if self._process.returncode != 0 or not result_file.is_file():
            raise TwisterError(
                f"{output.strip()}\n\nexit code: {self._process.returncode}"
            )

    def cancel(self):
        self._cancelled = True
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()


def session_pids(session):
    """Return the ids of all processes in a session (Linux only)."""
    pids = []
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            # pid (name) state ppid pgrp session ... The name may have spaces.
            fields = stat.read_text(errors="replace").rpartition(")")[2].split()
        except OSError:
            continue  # the process has just ended
        if int(fields[3]) == session:
            pids.append(int(stat.parent.name))
    return pids


class RunJob:
    """One Twister run in its own folder below runs/.

    The folder holds selected.json (input), console.log (Twister's output),
    run.json (state for the history) and out/ (Twister's own files).
    """

    def __init__(self, config, plan_file, keys, coverage=False, runs_dir=RUNS_DIR):
        """Start the run. Raise RuntimeError if another one is active."""
        selected = select_from_plan(plan_file, keys)
        runs_dir = Path(runs_dir)
        runs_dir.mkdir(parents=True, exist_ok=True)
        # Twister inherits the lock, so it holds even if the GUI dies.
        lock = open(runs_dir / ".lock", "w")
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError("another run is still active") from None

            started = datetime.now()
            self.folder = runs_dir / started.strftime("%Y%m%d-%H%M%S")
            self.folder.mkdir()
            self.outdir = self.folder / "out"
            tests_file = self.folder / "selected.json"
            tests_file.write_text(json.dumps(selected, indent=2), encoding="utf-8")
            platforms = {suite["platform"] for suite in selected["testsuites"]}
            command = run_command(
                config,
                tests_file,
                self.outdir,
                coverage_platforms=sorted(platforms) if coverage else (),
            )
            self.info = {
                "state": "running",
                "started": started.isoformat(timespec="seconds"),
                "seconds": None,
                "exit_code": None,
                "coverage": coverage,
                "tests": len(keys),
                "command": command,
            }
            self._save_info()
            self._start_time = time.monotonic()
            self._stop_time = None
            with open(self.folder / "console.log", "wb") as console:
                self._process = subprocess.Popen(
                    command,
                    cwd=config.zephyr_base,
                    env=twister_env(config),
                    stdin=subprocess.DEVNULL,
                    stdout=console,
                    stderr=subprocess.STDOUT,
                    # Own session: it marks every process of this run.
                    start_new_session=True,
                    pass_fds=(lock.fileno(),),
                )
        except BaseException:
            lock.close()
            raise
        self._lock = lock

    @property
    def seconds(self):
        return time.monotonic() - self._start_time

    @property
    def stopping(self):
        return self._stop_time is not None

    def stop(self):
        """Interrupt the run like Ctrl-C does. poll() tells when it is over."""
        if not self.stopping and self._process.poll() is None:
            self._stop_time = time.monotonic()
            try:
                os.killpg(self._process.pid, signal.SIGINT)
            except ProcessLookupError:
                pass  # it ended by itself in this moment

    def poll(self):
        """Return True once the run is over. Call it regularly."""
        if self.info["state"] != "running":
            return True
        if self._process.poll() is None:
            if self.stopping and (
                time.monotonic() - self._stop_time > STOP_GRACE_SECONDS
            ):
                self._kill_session()
            return False

        # Twister is gone. Do not leave a compiler or QEMU behind.
        self._kill_session()
        if self.stopping:
            state = "stopped"
        elif (self.outdir / "twister.json").is_file():
            state = "finished"
        else:
            state = "error"
        self.info.update(
            state=state,
            seconds=round(self.seconds, 1),
            exit_code=self._process.returncode,
        )
        self._save_info()
        self._lock.close()
        return True

    def _kill_session(self):
        # Killing the process group is not enough: ninja starts every compiler
        # in a group of its own. They all stay in the session, though.
        for pid in session_pids(self._process.pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def _save_info(self):
        temporary = self.folder / "run.json.tmp"
        temporary.write_text(json.dumps(self.info, indent=2), encoding="utf-8")
        os.replace(temporary, self.folder / "run.json")
