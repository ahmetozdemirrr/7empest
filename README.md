# 7empest

![7empest: a tornado with a green check mark](assets/cover.png)

A small desktop app for running [Zephyr](https://www.zephyrproject.org/) tests.
Pick tests from a list, press Run, and see the results and the code coverage.

The app does not run tests by itself. It calls Twister, Zephyr's own test
runner, in the background and reads the JSON files Twister writes.

## Features

- Browse the tests of a platform as a tree of modules and folders, or search
- Select a single test, a folder or a whole module such as `kernel`
- Run the selected tests, watch the log live, stop the run
- See the result, times, failure reason and logs of every test
- See line and branch coverage per file and open the detailed HTML report
- Open or delete old runs
- Choose any platform Zephyr supports, and see what is missing to use it
- Light and dark mode

## Requirements

- Linux
- A Zephyr workspace with a Python virtual environment and the Zephyr SDK, see
  the [Getting Started Guide](https://docs.zephyrproject.org/latest/develop/getting_started/index.html)
- The Python packages Twister needs. If `west twister --help` fails with
  `ModuleNotFoundError`, install them into the virtual environment:

  ```
  pip install -r zephyr/scripts/requirements.txt
  ```

- `tkinter`. It is part of Python, but Ubuntu ships it separately:
  `sudo apt install python3-tk`
- An emulator for the platform, for example `qemu-system-arm` for `mps2/an385`

The app itself needs no further packages and has no build step.

## Setup

```
git clone https://github.com/ahmetozdemirrr/7empest.git
cd 7empest
cp config.example.json config.json
```

Edit `config.json`:

| Key | Meaning |
|---|---|
| `zephyr_base` | The `zephyr` folder of the workspace |
| `venv` | Virtual environment in which `west` is installed |
| `toolchain_variant` | Value for `ZEPHYR_TOOLCHAIN_VARIANT`, usually `zephyr` |
| `sdk_dir` | Folder of the Zephyr SDK |
| `test_roots` | Folders to search for tests, relative to `zephyr_base` or absolute |
| `default_platform` | Platform to show at start |

Start the app with the Python of the virtual environment:

```
/path/to/zephyrproject/.venv/bin/python main.py
```

## First run

1. Search for `kernel.semaphore` in the **Tests** tab and check the test.
2. Check **Coverage** if you want it, then press **Run**.
3. The results open when the run is over. Search for `kernel/sem.c` in the
   **Coverage** tab.

`7empest.example.failing` fails on purpose. Run it to see how a failure
looks. If you add or remove tests, press **Refresh** to update the list.

## Platforms

A platform is the board, real or emulated, that the tests are built for. Type its
name and press Enter, or press **Browse** to search all platforms.

| Status in the Browse window | Meaning |
|---|---|
| ready | The tests can run on this computer |
| build only | The tests are only built. Running them takes a real board or another simulator |
| Toolchain, emulator or environment variable missing | The tests cannot run yet. Select a test and press **Run** to see what to install |

Some platforms have a short name: `qemu_x86` stands for `qemu_x86/atom`.

## Selecting tests

The tree follows the folders below Zephyr's `tests/`. Click a box to select
everything below it, click a folder name to open it. A dash in the box means that
only some of the tests are selected. A folder with a single test is shown as that
test.

During a search, a box selects only the tests that match. Tests selected earlier
stay selected, the line at the bottom shows how many there are.

## Results

| Result | Meaning |
|---|---|
| PASSED, FAILED | The test ran |
| ERROR | The test could not run properly, most often because it did not build |
| SKIPPED | The test does not apply, or all of its test functions were skipped |
| BLOCKED | A test function could not run, for example after a build error |
| BUILT ONLY | Twister can build the test for this platform but not run it |
| NOT RUN | The run was stopped before the test had a result |

Twister counts a test as passed even if all of its test functions were skipped,
so its own summary can differ from the app in this case.

## Files

| Path | Content |
|---|---|
| `tempest/runner.py` | Builds the Twister commands, starts and stops them |
| `tempest/results.py` | Reads Twister's JSON files |
| `tempest/tree.py` | Groups the tests by folder |
| `tempest/platforms.py` | Checks what a platform needs |
| `tempest/list_platforms.py` | Asks Twister's code for all platforms |
| `tempest/history.py`, `logs.py` | Run folders and log files |
| `tempest/ui/` | The windows |
| `examples/failing/` | The test that fails on purpose |
| `cache/` | Saved lists of tests and platforms |
| `runs/<date-time>/` | One folder per run. `out/` is Twister's output folder |

The Python package is called `tempest` because a module name cannot start with a
digit.

A run of one kernel test takes about 25 MB on disk, or 70 MB with coverage.
Delete old runs in the **History** tab.

## Limits

- One run at a time.
- Twister writes the build log in blocks, so the live log can pause for some
  seconds during a build.

## Tests

```
python3 -m unittest discover tests
```

They cover the reading of the JSON files, the test tree, the platform check, and
starting and stopping a run. They need neither Zephyr nor a display. GitHub runs
them on every push to `main` and on every pull request.

## License

Copyright 2026 Ahmet Özdemir

Licensed under the [Apache License 2.0](LICENSE). This is an independent
project, not part of the Zephyr Project.
