"""Tests for grouping the test list by folders."""

import unittest

from tempest.results import PlannedTest
from tempest.tree import build_tree


def outline(nodes):
    """Folders as (name, children), tests as their name."""
    return [
        node.name if node.test is not None else (node.name, outline(node.children))
        for node in nodes
    ]


class TreeTest(unittest.TestCase):
    def build(self, *tests):
        return build_tree([PlannedTest(p, n, "mps2/an385", True) for p, n in tests])

    def test_folders_group_their_tests(self):
        tree = self.build(
            ("tests/kernel/semaphore/sys_sem", "kernel.semaphore.usage"),
            ("tests/kernel/semaphore/semaphore", "kernel.semaphore"),
            ("tests/kernel/sched/deadline", "sched.deadline.b"),
            ("tests/kernel/sched/deadline", "sched.deadline.a"),
            ("tests/kernel/sched/preempt", "sched.preempt"),
            ("tests/arch/arm/irq", "arch.irq"),
            ("tests/arch/common/gen", "arch.gen"),
        )
        self.assertEqual(
            outline(tree),
            [
                ("arch", ["arch.irq", "arch.gen"]),
                (
                    "kernel",
                    [
                        (
                            "sched",
                            [
                                ("deadline", ["sched.deadline.a", "sched.deadline.b"]),
                                "sched.preempt",
                            ],
                        ),
                        ("semaphore", ["kernel.semaphore", "kernel.semaphore.usage"]),
                    ],
                ),
            ],
        )
        self.assertEqual([len(node.tests) for node in tree], [2, 5])

    def test_folder_with_a_single_subfolder_is_joined(self):
        tree = self.build(("tests/a/b/c", "one"), ("tests/a/b/c", "two"))
        self.assertEqual(outline(tree), [("a/b/c", ["one", "two"])])

    def test_folder_outside_of_zephyr(self):
        tree = self.build(("../../app/x", "one"), ("../../app/y", "two"))
        self.assertEqual(outline(tree), [("app", ["one", "two"])])

    def test_top_level_is_always_a_folder(self):
        tree = self.build(("samples/hello_world", "hello"))
        self.assertEqual(outline(tree), [("samples", ["hello"])])

    def test_paths_are_unique(self):
        def paths(nodes):
            for node in nodes:
                yield node.path
                yield from paths(node.children)

        tree = self.build(
            ("tests/a/x", "one"), ("tests/a/x", "two"), ("tests/b/x", "three"),
            ("tests/b/x", "four"), ("tests/b", "five"),
        )  # fmt: skip
        found = list(paths(tree))
        self.assertEqual(len(found), len(set(found)))


if __name__ == "__main__":
    unittest.main()
