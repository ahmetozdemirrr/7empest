"""Tests for reading Twister's JSON files. They need neither Zephyr nor a GUI."""

import json
import tempfile
import unittest
from pathlib import Path

from tempest import results

PLATFORM = "mps2/an385"


def suite(name, path="tests/kernel/demo", status="None", cases=(), **extra):
    """One entry of "testsuites" as Twister writes it. Times are strings."""
    return {
        "name": name,
        "arch": "arm",
        "platform": PLATFORM,
        "path": path,
        "runnable": True,
        "toolchain": "zephyr/gnu",
        "status": status,
        "build_time": "0.00",
        "testcases": [
            {"identifier": f"{name}.{case}", "status": case_status}
            for case, case_status in cases
        ],
        **extra,
    }


class FolderTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def write(self, name, data):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data))
        return path


class PlanTest(FolderTest):
    def setUp(self):
        super().setUp()
        self.plan = self.write(
            "plan.json",
            {
                "environment": {"os": "Linux"},
                "testsuites": [
                    suite("kernel.semaphore", "tests/kernel/semaphore"),
                    suite("kernel.fifo", "tests/kernel/fifo", runnable=False),
                ],
            },
        )

    def test_read_plan_sorts_by_folder(self):
        tests = results.read_plan(self.plan)
        self.assertEqual(
            [(t.path, t.name, t.platform, t.runnable) for t in tests],
            [
                ("tests/kernel/fifo", "kernel.fifo", PLATFORM, False),
                ("tests/kernel/semaphore", "kernel.semaphore", PLATFORM, True),
            ],
        )

    def test_search_needs_every_word_in_any_field(self):
        tests = results.read_plan(self.plan)

        def names(query):
            return [test.name for test in results.filter_tests(tests, query)]

        self.assertEqual(names("SEMA an385"), ["kernel.semaphore"])
        self.assertEqual(names("semaphore fifo"), [])
        self.assertEqual(len(names("")), 2)

    def test_selection_keeps_the_rest_of_the_plan(self):
        key = ("tests/kernel/fifo", "kernel.fifo", PLATFORM, "zephyr/gnu")
        data = results.select_from_plan(self.plan, {key})
        self.assertEqual([s["name"] for s in data["testsuites"]], ["kernel.fifo"])
        self.assertEqual(data["environment"], {"os": "Linux"})

    def test_selection_of_a_vanished_test_is_an_error(self):
        with self.assertRaises(ValueError):
            results.select_from_plan(self.plan, {("gone", "gone", PLATFORM, "zephyr/gnu")})


class ToolchainTest(FolderTest):
    def test_same_test_with_two_toolchains(self):
        both = [suite("sca"), suite("sca", toolchain="zephyr/llvm")]
        plan = self.write("plan.json", {"testsuites": both})
        tests = results.read_plan(plan)
        self.assertEqual(len({test.key for test in tests}), 2)
        self.assertEqual(
            results.unique_names(tests), ["sca (zephyr/gnu)", "sca (zephyr/llvm)"]
        )
        data = results.select_from_plan(plan, {tests[1].key})
        self.assertEqual(data["testsuites"], [both[1]])


class RunTest(FolderTest):
    def write_run(self, planned, finished=None):
        self.write("selected.json", {"testsuites": planned})
        if finished is not None:
            self.write("out/twister.json", {"testsuites": finished})
        return results.read_run(self.folder)

    def test_finished_run_lists_problems_first(self):
        run = self.write_run(
            [suite("a.good"), suite("b.broken"), suite("c.bad")],
            [
                suite(
                    "a.good",
                    status="passed",
                    cases=[("suite.one", "passed")],
                    execution_time="1.25",
                    build_time="23.70",
                ),
                suite("b.broken", status="error", reason="Build failure"),
                suite("c.bad", status="failed", reason="Testsuite failed"),
            ],
        )
        self.assertEqual(
            [(r.name, r.status, r.reason) for r in run],
            [
                ("c.bad", "FAILED", "Testsuite failed"),
                ("b.broken", "ERROR", "Build failure"),
                ("a.good", "PASSED", ""),
            ],
        )
        good = run[2]
        self.assertEqual((good.seconds, good.build_seconds), (1.25, 23.7))
        self.assertEqual(good.cases[0].name, "suite.one")
        self.assertEqual(results.count_statuses(run), "1 passed, 1 failed, 1 error")

    def test_suite_with_only_skipped_cases_is_skipped(self):
        # Twister itself reports "passed" for such a suite.
        all_skipped = [("s.one", "skipped"), ("s.two", "skipped")]
        one_skipped = [("s.one", "skipped"), ("s.two", "passed")]
        run = self.write_run(
            [],
            [
                suite("a", status="passed", cases=all_skipped),
                suite("b", status="passed", cases=one_skipped),
            ],
        )
        self.assertEqual([r.status for r in run], ["SKIPPED", "PASSED"])

    def test_stopped_run_shows_tests_without_result(self):
        self.assertEqual(self.write_run([suite("a")])[0].status, "NOT RUN")
        # Twister was killed while it wrote the file.
        self.write("out/twister.json", '{"testsuites": [')
        self.assertEqual(results.read_run(self.folder)[0].status, "NOT RUN")
        run = self.write_run([suite("a"), suite("b")], [suite("a", status="passed")])
        self.assertEqual([r.status for r in run], ["PASSED", "NOT RUN"])

    def test_build_folder(self):
        run = self.write_run([suite("a"), suite("b", "../../my-app/tests/x")])
        base = self.folder / "out" / "mps2_an385" / "zephyr_gnu"
        self.assertEqual(
            {r.name: r.build_dir for r in run},
            {"a": base / "tests/kernel/demo/a", "b": base / "my-app/tests/x/b"},
        )


class ReasonTest(FolderTest):
    LOG = """\
START - test_bad
    Assertion failed at src/main.c:17: bad: (add(2, 2) not equal to 5)
2 + 2 is 4, expected 5
 FAIL - test_bad in 0.002 seconds
===================================================================
START - test_good
 PASS - test_good in 0.001 seconds
"""

    def result(self, status):
        self.write("selected.json", {"testsuites": []})
        entry = suite("a", status=status, reason="Testsuite failed")
        self.write("out/twister.json", {"testsuites": [entry]})
        return results.read_run(self.folder)[0]

    def test_assert_message_is_added(self):
        self.assertEqual(
            results.find_reason(self.result("failed"), self.LOG).splitlines(),
            [
                "Testsuite failed",
                "Assertion failed at src/main.c:17: bad: (add(2, 2) not equal to 5)",
                "2 + 2 is 4, expected 5",
            ],
        )

    def test_without_assert_message_twisters_reason_stays(self):
        reason = results.find_reason(self.result("failed"), "Booting\n")
        self.assertEqual(reason, "Testsuite failed")


class CoverageTest(FolderTest):
    def write_summary(self, files):
        totals = {
            "line_total": 114, "line_covered": 67, "line_percent": 58.8,
            "branch_total": 58, "branch_covered": 48, "branch_percent": 82.8,
        }  # fmt: skip
        self.write("out/coverage_summary.json", {"files": files, **totals})

    def test_percentages(self):
        self.write_summary(
            [
                {
                    "filename": "kernel/sem.c",
                    "line_total": 67, "line_covered": 67, "line_percent": 100.0,
                    "branch_total": 58, "branch_covered": 48, "branch_percent": 82.8,
                },
                {
                    "filename": "arch/init.c",
                    "line_total": 47, "line_covered": 0, "line_percent": 0.0,
                    "branch_total": 0, "branch_covered": 0, "branch_percent": None,
                },
                {
                    # gcovr writes null for a file without any countable line.
                    "filename": "arch/no_lines.c",
                    "line_total": 0, "line_covered": 0, "line_percent": None,
                    "branch_total": 0, "branch_covered": 0, "branch_percent": None,
                },
            ]
        )  # fmt: skip
        total, files = results.read_coverage(self.folder)
        self.assertEqual((total.line_percent, total.branch_percent), (58.8, 82.8))
        # Nothing to cover (None) is not the same as 0 % covered.
        self.assertEqual(
            [(f.path, f.line_percent, f.branch_percent) for f in files],
            [
                ("arch/init.c", 0.0, None),
                ("arch/no_lines.c", None, None),
                ("kernel/sem.c", 100.0, 82.8),
            ],
        )

    def test_no_data(self):
        self.assertIsNone(results.read_coverage(self.folder))
        self.write_summary([])
        self.assertIsNone(results.read_coverage(self.folder))


if __name__ == "__main__":
    unittest.main()
