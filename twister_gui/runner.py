"""Build Twister commands and run them. No GUI code here."""

import os
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote, unquote

from .config import CACHE_DIR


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
    )
    return env


def list_command(config, platform, plan_file, outdir):
    command = [str(config.venv / "bin" / "west"), "twister"]
    for root in config.test_roots:
        command += ["-T", str(config.zephyr_base / root)]
    # "--platform=X" keeps a value that starts with "-" from being an option.
    command += [f"--platform={platform}"]
    command += ["--save-tests", str(plan_file), "-O", str(outdir)]
    return command


def cached_plan(platform, cache_dir=CACHE_DIR):
    """Path of the saved test list of a platform. The file may not exist."""
    return Path(cache_dir) / f"plan-{quote(platform, safe='')}.json"


def cached_platforms(cache_dir=CACHE_DIR):
    return sorted(
        unquote(file.stem.removeprefix("plan-"))
        for file in Path(cache_dir).glob("plan-*.json")
    )


class ListJob:
    """Ask Twister for the tests of one platform and cache the answer."""

    def __init__(self, config, platform, cache_dir=CACHE_DIR):
        self.config = config
        self.platform = platform
        self.cache_dir = Path(cache_dir)
        self._process = None
        self._cancelled = False

    def run(self):
        """Block until Twister is done and return the plan file."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        target = cached_plan(self.platform, self.cache_dir)
        with tempfile.TemporaryDirectory(dir=self.cache_dir, prefix="list-") as tmp:
            plan_file = Path(tmp) / "plan.json"
            command = list_command(
                self.config, self.platform, plan_file, Path(tmp) / "out"
            )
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
            if self._process.returncode != 0 or not plan_file.is_file():
                raise TwisterError(
                    f"{output.strip()}\n\nexit code: {self._process.returncode}"
                )
            # Replace the old list only once the new one is complete.
            os.replace(plan_file, target)
        return target

    def cancel(self):
        self._cancelled = True
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
