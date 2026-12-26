"""Write every platform Twister knows to a JSON file.

This runs as its own process, inside Zephyr's virtual environment:

    python list_platforms.py OUTPUT_FILE

Twister has no option for this, so the script calls Twister's own code.
"""

import json
import os
import sys
from pathlib import Path

ZEPHYR_BASE = Path(os.environ["ZEPHYR_BASE"])
sys.path[:0] = [
    str(ZEPHYR_BASE / "scripts"),
    str(ZEPHYR_BASE / "scripts/pylib/twister"),
]

from twisterlib.environment import add_parse_arguments  # noqa: E402
from twisterlib.platform import generate_platforms  # noqa: E402


def main():
    # The defaults include the boards of additional Zephyr modules.
    options = add_parse_arguments().parse_args([])
    platforms = generate_platforms(
        [Path(root).parent for root in options.board_root],
        [ZEPHYR_BASE, ZEPHYR_BASE / "subsys/testsuite"],
        [ZEPHYR_BASE],
    )
    data = [
        {
            "name": platform.name,
            "aliases": [name for name in platform.aliases if name != platform.name],
            "arch": platform.arch or "",
            "type": platform.type,
            "simulators": [[sim.name, sim.exec or ""] for sim in platform.simulators],
            "toolchains": list(platform.supported_toolchains),
            "env": list(platform.env),
        }
        for platform in platforms
    ]
    Path(sys.argv[1]).write_text(json.dumps(data), encoding="utf-8")


if __name__ == "__main__":
    main()
