"""Group tests by their folders. No GUI code here."""

from dataclasses import dataclass, field

from .results import PlannedTest, unique_names


@dataclass(frozen=True)
class Node:
    """A folder, or a single test if "test" is set."""

    name: str
    path: str  # unique, stays the same when the list is loaded again
    tests: tuple[PlannedTest, ...]  # every test at or below this node
    children: tuple["Node", ...] = ()
    test: PlannedTest | None = None


@dataclass
class _Folder:
    folders: dict[str, "_Folder"] = field(default_factory=dict)
    tests: list[PlannedTest] = field(default_factory=list)


def build_tree(tests):
    """Return the top-level nodes, for example arch, drivers and kernel."""
    root = _Folder()
    for test in tests:
        parts = [part for part in test.path.split("/") if part != ".."]
        if parts[0] == "tests":  # almost all tests are below it
            parts = parts[1:]
        folder = root
        for part in parts:
            folder = folder.folders.setdefault(part, _Folder())
        folder.tests.append(test)
    nodes = []
    for name, folder in sorted(root.folders.items()):
        node = _node(name, folder, f"/{name}")
        if node.test is not None:  # the top level shows modules, never tests
            node = Node(name, f"/{name}", node.tests, (node,))
        nodes.append(node)
    return (*nodes, *_leaves(root))


def _children(folder, path):
    nodes = [
        _node(name, sub, f"{path}/{name}")
        for name, sub in sorted(folder.folders.items())
    ]
    return (*nodes, *_leaves(folder))


def _leaves(folder):
    tests = sorted(folder.tests, key=lambda test: (test.name, test.toolchain))
    return [
        Node(name, "/".join(test.key), (test,), test=test)
        for name, test in zip(unique_names(tests), tests, strict=True)
    ]


def _node(name, folder, path):
    children = _children(folder, path)
    if len(children) == 1:
        only = children[0]
        if only.test is not None:
            return only  # a folder around a single test says nothing new
        return Node(f"{name}/{only.name}", only.path, only.tests, only.children)
    tests = tuple(test for child in children for test in child.tests)
    return Node(name, path, tests, children)
