"""Read the JSON files Twister writes. No GUI code here."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PlannedTest:
    """One scenario on one platform, as listed in a test plan."""

    path: str
    name: str
    platform: str
    runnable: bool  # False: Twister can build it here but not execute it

    @property
    def key(self):
        return (self.path, self.name, self.platform)


def read_plan(path):
    """Return the tests in a testplan.json file, sorted by folder and name."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tests = [
        PlannedTest(
            path=suite["path"],
            name=suite["name"],
            platform=suite["platform"],
            runnable=suite.get("runnable", False),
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
        if (suite["path"], suite["name"], suite["platform"]) in keys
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
        if all(word in " ".join(test.key).lower() for word in words)
    ]
