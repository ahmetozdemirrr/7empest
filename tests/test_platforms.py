"""Tests for the platform list and the check for missing tools."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tempest import platforms

TARGET_CMAKE = """\
if(CONFIG_ARM64)
  set(CROSS_COMPILE_TARGET_arm         aarch64-zephyr-elf)
else()
  set(CROSS_COMPILE_TARGET_arm         arm-zephyr-eabi)
endif()
set(CROSS_COMPILE_TARGET_xtensa   xtensa-${SOC_TOOLCHAIN_NAME}_zephyr-elf)
set(CROSS_COMPILE_TARGET_x86      x86_64-zephyr-elf)
set(CROSS_COMPILE_TARGET ${CROSS_COMPILE_TARGET_${ARCH}})
"""


def platform(name="p", arch="arm", simulators=(("qemu", ""),), **changes):
    values = {
        "aliases": (), "type": "qemu", "toolchains": ("zephyr", "llvm"), **changes
    }  # fmt: skip
    return platforms.Platform(name=name, arch=arch, simulators=simulators, **values)


X86 = platform("qemu_x86/atom", "x86", aliases=("qemu_x86",))
M3 = platform("qemu_cortex_m3/ti_lm3s6965", aliases=("qemu_cortex_m3",))
BOARD = platform("nucleo_f401re/stm32f401xe", simulators=(), type="mcu")


class ListTest(unittest.TestCase):
    def test_read(self):
        item = {
            "name": "qemu_x86/atom", "aliases": ["qemu_x86"], "arch": "x86",
            "type": "qemu", "simulators": [["qemu", ""]],
            "toolchains": ["zephyr", "llvm"], "env": [],
        }  # fmt: skip
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "platforms.json")
            file.write_text(json.dumps([item]))
            self.assertEqual(platforms.read_platforms(file), [X86])

    def test_find_by_full_and_short_name(self):
        self.assertIs(platforms.find_platform([M3, X86], "qemu_x86"), X86)
        self.assertIs(platforms.find_platform([M3, X86], "qemu_x86/atom"), X86)
        self.assertIsNone(platforms.find_platform([M3, X86], "qemu_x68"))

    def test_similar_names(self):
        x86_64 = platform("qemu_x86_64/atom", "x86", aliases=("qemu_x86_64",))
        names = platforms.similar_names([BOARD, M3, x86_64, X86], "qemu_x68")
        self.assertEqual(names[:2], ["qemu_x86", "qemu_x86_64"])
        self.assertEqual(platforms.similar_names([BOARD, M3, X86], "zzzzzz"), [])


class CheckerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.sdk = self.root / "sdk"
        self.create("sdk/cmake/zephyr/gnu/target.cmake", TARGET_CMAKE)
        self.create("sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc")
        self.create("bin/qemu-system-arm")
        environment = {"PATH": str(self.root / "bin"), "QEMU_BIN_PATH": ""}
        patch = mock.patch.dict(os.environ, environment)
        patch.start()
        self.addCleanup(patch.stop)

    def create(self, name, text=""):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        file.chmod(0o755)

    def checker(self):
        return platforms.Checker(
            SimpleNamespace(toolchain_variant="zephyr", sdk_dir=self.sdk)
        )

    def summaries(self, item):
        return [problem.summary for problem in self.checker().problems(item)]

    def test_nothing_missing(self):
        self.assertEqual(self.summaries(M3), [])
        self.assertEqual(self.checker().build_only_reason(M3), "")

    def test_missing_compiler_and_emulator(self):
        self.assertEqual(
            self.summaries(X86),
            [
                "Toolchain x86_64-zephyr-elf is not installed",
                "Emulator qemu-system-i386 is not installed",
            ],
        )
        compiler, emulator = self.checker().problems(X86)
        self.assertIn("setup.sh -t x86_64-zephyr-elf", compiler.solution)
        self.assertIn("apt install qemu-system-x86", emulator.solution)
        self.create("sdk/gnu/x86_64-zephyr-elf/bin/x86_64-zephyr-elf-gcc")
        self.create("bin/qemu-system-i386")
        self.assertEqual(self.summaries(X86), [])

    def test_xtensa_compiler_depends_on_the_chip(self):
        item = platform(arch="xtensa", simulators=(), type="mcu")
        self.assertEqual(len(self.summaries(item)), 1)
        # Which one is needed is unknown, so any of them silences the check.
        self.create("sdk/gnu/xtensa-a_zephyr-elf/bin/xtensa-a_zephyr-elf-gcc")
        self.assertEqual(self.summaries(item), [])

    def test_no_claims_without_knowledge(self):
        native = platform(
            arch="posix", type="native", simulators=(("native", ""),),
            toolchains=("host", "llvm"),
        )  # fmt: skip
        self.assertEqual(self.summaries(native), [])
        self.assertEqual(self.summaries(platform(arch="new", simulators=())), [])

    def test_missing_environment_variable(self):
        item = platform(env=("BSIM_OUT_PATH",))
        self.assertEqual(
            self.summaries(item), ["Environment variable BSIM_OUT_PATH is not set"]
        )
        with mock.patch.dict(os.environ, BSIM_OUT_PATH="/bsim"):
            self.assertEqual(self.summaries(item), [])

    def test_build_only(self):
        self.assertEqual(self.checker().build_only_reason(BOARD), "needs a real board")
        fvp = platform(simulators=(("armfvp", "FVP_X"),), type="mcu")
        reason = self.checker().build_only_reason(fvp)
        self.assertEqual(reason, "needs the simulator FVP_X")
        self.create("bin/FVP_X")
        self.assertEqual(self.checker().build_only_reason(fvp), "")


if __name__ == "__main__":
    unittest.main()
