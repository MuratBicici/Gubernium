"""Keeps Windows' taskbar closed for Gubernium: the helper process (taskbar.py) does it, and a slow look of our own stands behind it."""

import logging
import subprocess
import threading
import time
from pathlib import Path

from iumkit.launch import helper_command
from PySide6.QtCore import QObject, QTimer

from .taskbar import TAKEN

log = logging.getLogger("gubernium")
TRIES, REST = 3, 60  # a helper that keeps stopping is started again only once a minute


def holder():
    return subprocess.Popen(helper_command(Path(__file__).with_name("taskbar.py")), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


class Keeper(QObject):
    """`read()` and `write(shown)` are the taskbar, `start()` gives the helper's process; None: without a helper, only our own look."""

    def __init__(self, read, write, start=None) -> None:
        super().__init__()
        self._read, self._write, self._start = read, write, start
        self._closed = False
        self._process = None
        self._starting: threading.Thread | None = None
        self._tries, self._next = 0, 0.0
        self._timer = QTimer(self, interval=750)
        self._timer.timeout.connect(self._look)

    def close(self) -> None:
        self._closed, self._tries = True, 0
        self._write(False)  # at once, the helper takes a moment to start
        self._begin()
        self._timer.start()

    def open(self) -> None:
        """Gives it back. The helper stops first, or it would hide what we show."""
        self._closed = False
        self._timer.stop()
        process = self._end("open")
        if process is not None:
            try:
                process.wait(1.5)
            except subprocess.TimeoutExpired:
                process.kill()
        self._write(True)

    def leave(self, seconds: float) -> None:
        """We go and somebody else comes: the helper stays so long. `open` may still be called after this."""
        self._timer.stop()
        self._join()
        if self._process is None or self._process.poll() is not None or not self._say(f"keep {seconds}"):
            self.open()

    # --- the helper ---
    def _begin(self) -> None:
        if self._start is None:
            return
        self._tries += 1
        self._next = time.monotonic() + (1 if self._tries < TRIES else REST)
        self._starting = threading.Thread(target=self._run, daemon=True, name="Gubernium taskbar")  # starting a process takes a while
        self._starting.start()

    def _run(self) -> None:
        try:
            self._process = self._start()
        except OSError as error:
            log.warning("The taskbar's helper could not be started: %s", error)

    def _join(self) -> None:
        if self._starting is not None:
            self._starting.join(5)
            self._starting = None

    def _say(self, word: str) -> bool:
        try:
            self._process.stdin.write(word + "\n")
            self._process.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def _end(self, word: str):
        self._join()
        process = self._process
        if process is not None:
            self._say(word)
            self._process = None
            try:
                process.stdin.close()
            except OSError:
                pass
        return process

    def _look(self) -> None:
        shown = self._read()
        if shown:
            self._write(False)
        if self._starting is not None and self._starting.is_alive() or self._start is None:
            return
        if self._process is not None:
            code = self._process.poll()
            if code is None:
                return
            log.log(logging.INFO if code == TAKEN else logging.WARNING, "The taskbar's helper stopped: %s", code)
            self._process = None
            if code == TAKEN:
                self._next = float("inf")  # another Gubernium keeps it closed; ours comes back once that one has given it back
        if shown and self._next == float("inf"):
            self._next, self._tries = 0.0, 0
        if time.monotonic() >= self._next:
            self._begin()
