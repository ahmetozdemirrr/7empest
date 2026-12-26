"""Read the JSON files Twister writes. No GUI code here."""

import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PlannedTest:
    """One scenario on one platform, as listed in a test plan."""

    path: str
    name: str
    platform: str
    runnable: bool  # False: Twister can build it here but not execute it
    toolchain: str = ""  # Twister can plan a test once per toolchain

    @property
    def key(self):
        return (self.path, self.name, self.platform, self.toolchain)


def read_plan(path):
    """Return the tests in a testplan.json file, sorted by folder and name."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tests = [
        PlannedTest(
            path=suite["path"],
            name=suite["name"],
            platform=suite["platform"],
            runnable=suite.get("runnable", False),
            toolchain=suite.get("toolchain", ""),
        )
        for suite in data["testsuites"]
    ]
    return sorted(tests, key=lambda test: test.key)


def select_from_plan(plan_file, keys):
    """Return the content of a plan file reduced to the tests in keys."""
    data = json.loads(Path(plan_file).read_text(encoding="utf-8"))
    data["testsuites"] = [
        suite
        for suite in data["testsuites"]
        if _suite_key(suite) in keys
    ]
    if len(data["testsuites"]) != len(keys):
        raise ValueError("the saved test list has changed, press Refresh")
    return data


def filter_tests(tests, query):
    """Keep tests that contain every word of the query in any visible field."""
    words = query.lower().split()
    return [
        test
        for test in tests
        if all(
            word in f"{test.path} {test.name} {test.platform}".lower()
            for word in words
        )
    ]


# Twister's status words. "filtered" means that a test does not apply to the
# platform, "not run" that it was only built.
STATUS_LABELS = {
    "passed": "PASSED",
    "failed": "FAILED",
    "error": "ERROR",
    "skipped": "SKIPPED",
    "filtered": "SKIPPED",
    "blocked": "BLOCKED",
    "not run": "BUILT ONLY",
    "None": "NOT RUN",
}


@dataclass(frozen=True)
class CaseResult:
    """One ZTEST function."""

    name: str
    status: str
    seconds: float
    reason: str


@dataclass(frozen=True)
class SuiteResult:
    """One scenario on one platform."""

    path: str
    name: str
    platform: str
    status: str
    seconds: float
    build_seconds: float
    reason: str
    cases: tuple[CaseResult, ...]
    build_dir: Path
    toolchain: str


def read_run(folder):
    """Return the results of a run folder, problems first.

    A test without a result, for example in a stopped run, is NOT RUN.
    """
    folder = Path(folder)
    planned = _read_suites(folder / "selected.json")
    try:
        finished = _read_suites(folder / "out" / "twister.json")
    except (OSError, ValueError):
        finished = []  # stopped before Twister could write it
    suites = {_suite_key(suite): suite for suite in planned + finished}
    results = [_suite_result(suite, folder / "out") for suite in suites.values()]
    order = {"FAILED": 0, "ERROR": 1}
    return sorted(results, key=lambda r: (order.get(r.status, 2), r.path, r.name))


def unique_names(tests):
    """Return the display names, with the toolchain where names repeat."""
    names = [test.name for test in tests]
    return [
        f"{test.name} ({test.toolchain})" if names.count(test.name) > 1 else test.name
        for test in tests
    ]


def count_statuses(results):
    """Return text like "3 passed, 1 failed"."""
    counts = {}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    known = list(dict.fromkeys(STATUS_LABELS.values()))
    labels = sorted(counts, key=lambda x: known.index(x) if x in known else len(known))
    return ", ".join(f"{counts[label]} {label.lower()}" for label in labels)


def find_reason(result, handler_log):
    """Explain a failure with the assert messages from the test's output.

    Twister itself often only says "Testsuite failed".
    """
    found = []
    inside = False
    for line in handler_log.splitlines():
        if "Assertion failed at" in line or "ZEPHYR FATAL ERROR" in line:
            inside = True
        elif re.match(r"\s*(PASS|FAIL|SKIP|START) - |=====", line):
            inside = False
        if inside and line.strip():
            found.append(line.strip())
    if result.status not in ("FAILED", "ERROR") or not found:
        return result.reason
    return "\n".join([result.reason, *found]).strip()


def _read_suites(path):
    return json.loads(path.read_text(encoding="utf-8"))["testsuites"]


def _suite_key(suite):
    return (
        suite["path"],
        suite["name"],
        suite["platform"],
        suite.get("toolchain", ""),
    )


def _label(status):
    return STATUS_LABELS.get(str(status), str(status).upper())


def _suite_result(suite, outdir):
    prefix = suite["name"] + "."
    cases = tuple(
        CaseResult(
            name=case["identifier"].removeprefix(prefix),
            status=_label(case.get("status")),
            seconds=float(case.get("execution_time", 0)),
            reason=case.get("reason") or "",
        )
        for case in suite.get("testcases", [])
    )
    status = _label(suite.get("status"))
    # Twister calls a suite "passed" even if every test in it was skipped.
    if status == "PASSED" and cases and all(c.status == "SKIPPED" for c in cases):
        status = "SKIPPED"
    return SuiteResult(
        path=suite["path"],
        name=suite["name"],
        platform=suite["platform"],
        status=status,
        seconds=float(suite.get("execution_time", 0)),
        build_seconds=float(suite.get("build_time", 0)),
        reason=suite.get("reason") or "",
        cases=cases,
        build_dir=_build_dir(suite, outdir),
        toolchain=suite.get("toolchain", ""),
    )


def _build_dir(suite, outdir):
    """Same rule as TestInstance in Twister's testinstance.py."""
    path = suite["path"].rsplit("../", 1)[-1].lstrip("/")
    return Path(
        outdir,
        suite["platform"].replace("/", "_"),
        suite.get("toolchain", "").replace("/", "_"),
        path,
        suite["name"],
    )


@dataclass(frozen=True)
class FileCoverage:
    """Coverage of one source file, or of all files together."""

    path: str
    line_covered: int
    line_total: int
    line_percent: float | None  # None: the file has no countable lines
    branch_covered: int
    branch_total: int
    branch_percent: float | None


def read_coverage(run_folder):
    """Return (total, files) of a run, or None if it has no coverage data.

    The percentages are gcovr's own. Counting coverage.json by hand gives
    other numbers, as it includes branches that Twister excludes.
    """
    try:
        text = coverage_file(run_folder).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    data = json.loads(text)
    if not data["files"]:
        return None
    files = [_file_coverage(item, item["filename"]) for item in data["files"]]
    return _file_coverage(data, "Total"), sorted(files, key=lambda file: file.path)


def coverage_file(run_folder):
    return Path(run_folder) / "out" / "coverage_summary.json"


def coverage_report(run_folder):
    """Path of the detailed HTML report. The file may not exist."""
    return Path(run_folder) / "out" / "coverage" / "index.html"


def _file_coverage(item, path):
    fields = {}
    for kind in ("line", "branch"):
        for value in ("covered", "total", "percent"):
            fields[f"{kind}_{value}"] = item[f"{kind}_{value}"]
    return FileCoverage(path=path, **fields)
