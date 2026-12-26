"""The platforms Zephyr supports, and what this computer lacks for them."""

import difflib
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

# qemu-system-<name> per architecture, see cmake/emu/qemu/binary.cmake in
# Zephyr. An architecture that is not listed uses its own name.
QEMU_NAMES = {
    "arm64": ("aarch64",),
    "x86": ("i386", "x86_64"),
    "mips": ("mips", "mipsel"),
    "openrisc": ("or1k",),
    "riscv": ("riscv32", "riscv64"),
    "arc": ("arc", "arc64"),
}
UBUNTU_PACKAGES = {
    "arm": "qemu-system-arm",
    "arm64": "qemu-system-arm",
    "x86": "qemu-system-x86",
    "mips": "qemu-system-mips",
    "sparc": "qemu-system-sparc",
    "openrisc": "qemu-system-misc",
    "riscv": "qemu-system-misc",
    "rx": "qemu-system-misc",
    "tricore": "qemu-system-misc",
    "xtensa": "qemu-system-misc",
}


@dataclass(frozen=True)
class Platform:
    name: str
    aliases: tuple[str, ...]  # short names, for example qemu_x86
    arch: str
    type: str
    simulators: tuple[tuple[str, str], ...]  # name and program, best one first
    toolchains: tuple[str, ...]
    env: tuple[str, ...] = ()  # environment variables that must be set

    @property
    def runs_on(self):
        """What executes the tests, or "" if that takes a real board."""
        if self.type in ("native", "unit"):
            return "this computer"
        return self.simulators[0][0] if self.simulators else ""


@dataclass(frozen=True)
class Problem:
    summary: str
    solution: str


def read_platforms(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [
        Platform(
            name=item["name"],
            aliases=tuple(item["aliases"]),
            arch=item["arch"],
            type=item["type"],
            simulators=tuple((name, program) for name, program in item["simulators"]),
            toolchains=tuple(item["toolchains"]),
            env=tuple(item["env"]),
        )
        for item in data
    ]


def find_platform(platforms, name):
    """Find a platform by its name or short name."""
    for platform in platforms:
        if name == platform.name or name in platform.aliases:
            return platform
    return None


def similar_names(platforms, name):
    known = {n: p for p in platforms for n in (p.name, *p.aliases)}
    best = {}  # suggest a platform once, by the name that is closest
    for match in difflib.get_close_matches(name, known, n=8, cutoff=0.6):
        best.setdefault(known[match].name, match)
    return list(best.values())[:4]


class Checker:
    """Find out what is missing on this computer.

    Only certain problems are reported. What cannot be told in advance is left
    to Twister.
    """

    def __init__(self, config):
        self.config = config
        self._compilers = self._read_compilers()
        self._cache = {}

    def _read_compilers(self):
        """Map each architecture to the SDK compilers it may use."""
        if self.config.toolchain_variant not in ("zephyr", "zephyr/gnu"):
            return {}
        file = self.config.sdk_dir / "cmake/zephyr/gnu/target.cmake"
        try:
            text = file.read_text(encoding="utf-8")
        except OSError:
            return {}
        compilers = {}
        for arch, name in re.findall(
            r"set\(CROSS_COMPILE_TARGET_(\w+)\s+([^\s)]+)\)", text
        ):
            # Xtensa has one compiler per chip: xtensa-${...}_zephyr-elf
            name = re.sub(r"\$\{\w+\}", "*", name)
            compilers.setdefault(arch, []).append(name)
        return compilers

    def build_only_reason(self, platform):
        """Return why Twister builds tests but does not run them, or ""."""
        if not platform.runs_on:
            return "needs a real board"
        program = platform.simulators[0][1] if platform.simulators else ""
        if program and not shutil.which(program):
            return f"needs the simulator {program}"
        return ""

    def problems(self, platform):
        """Return what prevents the tests of a platform from running."""
        key = (platform.arch, platform.toolchains, platform.simulators, platform.env)
        if key not in self._cache:
            found = [
                self._env_problem(platform),
                self._compiler_problem(platform),
                self._qemu_problem(platform),
            ]
            self._cache[key] = [problem for problem in found if problem]
        return self._cache[key]

    def _env_problem(self, platform):
        missing = [name for name in platform.env if name not in os.environ]
        if not missing:
            return None
        return Problem(
            f"Environment variable {', '.join(missing)} is not set",
            "The platform needs additional software. See the page of the board in\n"
            "Zephyr's documentation, then start the app with the variable set.",
        )

    def _compiler_problem(self, platform):
        if "host" in platform.toolchains or "zephyr" not in platform.toolchains:
            return None
        names = self._compilers.get(platform.arch, [])
        folder = self.config.sdk_dir / "gnu"
        if not names or any(any(folder.glob(f"{n}/bin/*-gcc")) for n in names):
            return None
        if len(names) == 1 and "*" not in names[0]:
            name = names[0]
            solution = f"Add it to the Zephyr SDK with:\n{self.config.sdk_dir}/setup.sh -t {name}"
        else:
            name = " or ".join(names)
            solution = f"See the names and options with:\n{self.config.sdk_dir}/setup.sh '-?'"
        return Problem(f"Toolchain {name} is not installed", solution)

    def _qemu_problem(self, platform):
        if platform.runs_on != "qemu" or platform.simulators[0][1]:
            return None
        names = QEMU_NAMES.get(platform.arch, (platform.arch,))
        path = os.pathsep.join(
            [
                os.environ.get("QEMU_BIN_PATH", ""),
                os.environ.get("PATH", os.defpath),
                *map(str, self.config.sdk_dir.glob("hosttools/sysroots/*/usr/bin")),
            ]
        )
        if any(shutil.which(f"qemu-system-{name}", path=path) for name in names):
            return None
        solution = "Install QEMU for this architecture."
        if platform.arch in UBUNTU_PACKAGES:
            package = UBUNTU_PACKAGES[platform.arch]
            solution = f"On Ubuntu, install it with:\nsudo apt install {package}"
        return Problem(f"Emulator qemu-system-{names[0]} is not installed", solution)
