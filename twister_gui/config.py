"""Load config.json and derive the paths the app uses."""

import json
from dataclasses import dataclass
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = PROJECT_DIR / "cache"
RUNS_DIR = PROJECT_DIR / "runs"
EXAMPLES_DIR = PROJECT_DIR / "examples"
ICON_FILE = PROJECT_DIR / "assets" / "icon.png"
SETTINGS_FILE = PROJECT_DIR / "settings.json"


class ConfigError(Exception):
    """config.json is missing, malformed or points to a missing folder."""


@dataclass(frozen=True)
class Config:
    zephyr_base: Path
    venv: Path
    toolchain_variant: str
    sdk_dir: Path
    test_roots: tuple[str, ...]  # relative paths are relative to zephyr_base
    default_platform: str


def load_config(path=PROJECT_DIR / "config.json"):
    if not Path(path).is_file():
        raise ConfigError("not found, copy config.example.json and edit the paths")
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        config = Config(
            zephyr_base=Path(raw["zephyr_base"]),
            venv=Path(raw["venv"]),
            toolchain_variant=raw["toolchain_variant"],
            sdk_dir=Path(raw["sdk_dir"]),
            test_roots=tuple(raw["test_roots"]),
            default_platform=raw["default_platform"],
        )
    except (OSError, ValueError) as err:
        raise ConfigError(str(err)) from err
    except KeyError as err:
        raise ConfigError(f"missing key {err}") from err

    for folder in (config.zephyr_base, config.venv, config.sdk_dir):
        if not folder.is_dir():
            raise ConfigError(f"folder not found: {folder}")
    return config
