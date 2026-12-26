"""Tests for starting and stopping Twister. A small script stands in for west."""

import json
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tempest import runner
from tempest.config import Config
from tempest.history import is_run_active

PLATFORM = "mps2/an385"
TIMEOUT = 10  # seconds, only reached if something is broken

FAKE_WEST = """\
#!{python}
import signal, subprocess, sys, time
from pathlib import Path

folder = Path({folder!r})
outdir = Path(sys.argv[sys.argv.index("-O") + 1])

def finish(exit_code):
    outdir.mkdir(parents=True)
    (outdir / "twister.json").write_text('{{"testsuites": []}}')
    sys.exit(exit_code)

def hang(on_interrupt):
    signal.signal(signal.SIGINT, on_interrupt)
    # Like ninja, start the child in a process group of its own.
    subprocess.Popen(["sleep", "60"], process_group=0)
    (folder / "ready").touch()
    time.sleep(60)

print("hello from west", flush=True)
{action}
"""


def suite(name):
    return {
        "name": name,
        "path": "tests/kernel/demo",
        "platform": PLATFORM,
        "toolchain": "zephyr/gnu",
    }


def key(name):
    return ("tests/kernel/demo", name, PLATFORM, "zephyr/gnu")


def wait_until(condition):
    end = time.monotonic() + TIMEOUT
    while not condition():
        if time.monotonic() > end:
            raise AssertionError("timed out")
        time.sleep(0.02)


class RunJobTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.runs = self.folder / "runs"
        self.plan = self.folder / "plan.json"
        self.plan.write_text(json.dumps({"testsuites": [suite("a"), suite("b")]}))
        self.config = Config(
            zephyr_base=self.folder,
            venv=self.folder / "venv",
            toolchain_variant="zephyr",
            sdk_dir=self.folder,
            test_roots=("tests",),
            default_platform=PLATFORM,
        )

    def start(self, action, coverage=False):
        """Start a run in which west does the given action."""
        west = self.config.venv / "bin" / "west"
        west.parent.mkdir(parents=True, exist_ok=True)
        west.write_text(
            FAKE_WEST.format(
                python=sys.executable, folder=str(self.folder), action=action
            )
        )
        west.chmod(0o755)
        job = runner.RunJob(
            self.config, self.plan, {key("a")}, coverage, runs_dir=self.runs
        )
        self.addCleanup(self.clean_up, job)
        return job

    def clean_up(self, job):
        """Leave no process behind, even if a test fails."""
        job._kill_session()
        job._process.wait(TIMEOUT)
        job._lock.close()

    def start_hanging(self, on_interrupt):
        job = self.start(f"hang({on_interrupt})")
        wait_until((self.folder / "ready").exists)
        self.assertEqual(len(runner.session_pids(job._process.pid)), 2)
        return job

    def saved_info(self, job):
        return json.loads((job.folder / "run.json").read_text())

    def test_finished_run(self):
        job = self.start("finish(0)")
        self.assertEqual(self.saved_info(job)["state"], "running")
        wait_until(job.poll)
        info = self.saved_info(job)
        self.assertEqual((info["state"], info["exit_code"]), ("finished", 0))
        self.assertEqual((job.folder / "console.log").read_text(), "hello from west\n")

    def test_only_selected_tests_are_passed_on(self):
        job = self.start("finish(0)")
        wait_until(job.poll)
        command = self.saved_info(job)["command"]
        tests_file = Path(command[command.index("--load-tests") + 1])
        selected = json.loads(tests_file.read_text())["testsuites"]
        self.assertEqual([entry["name"] for entry in selected], ["a"])
        self.assertNotIn("--coverage", command)

    def test_coverage_names_the_platform(self):
        job = self.start("finish(0)", coverage=True)
        wait_until(job.poll)
        command = self.saved_info(job)["command"]
        self.assertIn("--coverage", command)
        self.assertIn(f"--coverage-platform={PLATFORM}", command)

    def test_failed_tests_still_finish_the_run(self):
        # Twister exits with an error code if a test has failed.
        job = self.start("finish(1)")
        wait_until(job.poll)
        self.assertEqual(self.saved_info(job)["state"], "finished")

    def test_run_without_results_is_an_error(self):
        job = self.start("sys.exit(2)")
        wait_until(job.poll)
        info = self.saved_info(job)
        self.assertEqual((info["state"], info["exit_code"]), ("error", 2))

    def test_stop_ends_all_processes(self):
        job = self.start_hanging("lambda *_: sys.exit(1)")
        self.assertFalse(job.poll())
        job.stop()
        wait_until(job.poll)
        self.assertEqual(self.saved_info(job)["state"], "stopped")
        wait_until(lambda: not runner.session_pids(job._process.pid))

    def test_stop_kills_twister_if_it_does_not_react(self):
        job = self.start_hanging("signal.SIG_IGN")
        with mock.patch.object(runner, "STOP_GRACE_SECONDS", 0.2):
            job.stop()
            wait_until(job.poll)
        info = self.saved_info(job)
        self.assertEqual(info["state"], "stopped")
        self.assertEqual(info["exit_code"], -signal.SIGKILL)
        wait_until(lambda: not runner.session_pids(job._process.pid))

    def test_only_one_run_at_a_time(self):
        job = self.start_hanging("lambda *_: sys.exit(1)")
        self.assertTrue(is_run_active(self.runs))
        with self.assertRaisesRegex(RuntimeError, "still active"):
            self.start("finish(0)")
        self.assertEqual(len(list(self.runs.glob("*/run.json"))), 1)
        job.stop()
        wait_until(job.poll)
        wait_until(lambda: not is_run_active(self.runs))


if __name__ == "__main__":
    unittest.main()
