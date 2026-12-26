"""Follow the log files of a run while they grow. No GUI code here."""

import codecs
import os
import re
from pathlib import Path

TEST_LOGS = ("build.log", "handler.log")
MAX_READ = 256 * 1024  # per file and call, keeps the GUI responsive

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def clean(text):
    """Remove colors and control characters a text widget cannot show."""
    text = _ANSI.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL.sub("", text)


class _File:
    def __init__(self, path):
        self.path = path
        self.offset = 0
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def read_new(self, final):
        """Return new complete lines, or everything if final."""
        try:
            with open(self.path, "rb") as file:
                file.seek(self.offset)
                data = file.read(MAX_READ)
        except OSError:
            return ""
        if not final and len(data) < MAX_READ:
            data = data[: data.rfind(b"\n") + 1]
        self.offset += len(data)
        return clean(self.decoder.decode(data))


class RunLogs:
    """New text from Twister's console and from each test's logs."""

    def __init__(self, run_folder):
        self.outdir = Path(run_folder) / "out"
        self.files = {}
        self._add(Path(run_folder) / "console.log")

    def _add(self, path):
        if path not in self.files:
            self.files[path] = _File(path)

    def _find_test_logs(self):
        for folder, subfolders, names in os.walk(self.outdir):
            found = [name for name in TEST_LOGS if name in names]
            for name in found:
                self._add(Path(folder) / name)
            # A build folder is large and has no other test inside.
            if found or "CMakeCache.txt" in names or "CMakeFiles" in subfolders:
                subfolders.clear()

    def read_new(self, final=False):
        """Return a list of (title, text) for files that have grown."""
        self._find_test_logs()
        chunks = []
        for path, file in self.files.items():
            text = file.read_new(final)
            if text:
                title = path.name
                if path.name in TEST_LOGS:
                    title = f"{path.parent.name}: {path.name}"
                chunks.append((title, text))
        return chunks


def read_log(path, max_bytes=2 * 1024 * 1024):
    """Return the cleaned text of a log, only its end if it is very long."""
    with open(path, "rb") as file:
        size = file.seek(0, os.SEEK_END)
        file.seek(max(0, size - max_bytes))
        text = clean(file.read().decode("utf-8", "replace"))
    if size > max_bytes:
        text = f"[only the last part, full log: {path}]\n{text}"
    return text
