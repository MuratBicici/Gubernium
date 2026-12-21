"""What QML sees of the machine: the sound and microphone, brightness, do not disturb, the dark theme, the taskbar, the
processor and memory; and what QML asks.

Windows is asked on one worker thread (system.py's Machine), only while the panel is open: everything every 0.4 s, the
processor and memory once a second. What the user changes is shown at once and written on the worker; a slider that is
still moving is written first, before anything is read again.
"""

import logging
import threading
import time

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import system

log = logging.getLogger("gubernium")
HISTORY = 40


class Panel(QObject):
    changed = Signal()
    _from_worker = Signal(dict)

    def __init__(self, make=None, taskbar=None, power=None) -> None:
        super().__init__()
        self._state = {"volume": -1, "volumeMuted": False, "mic": -1, "micMuted": False, "brightness": -1, "quiet": False, "dark": True, "taskbar": True,
                       "cpu": 0.0, "memory": 0.0, "used": 0.0, "total": 0.0, "history": [0.0] * HISTORY}
        self._make = make or system.Machine
        self._taskbar = taskbar or (system.taskbar_shown, system.show_taskbar)   # (read, write)
        self._power = power or system.power
        self._asked: dict = {}
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._open = False
        self._failed: set[str] = set()
        self._stopped = False
        self.machine = None
        self._from_worker.connect(self._took)
        self.worker = threading.Thread(target=self._run, daemon=True, name="Gubernium panel")
        self.worker.start()

    # --- the worker ---
    def _try(self, what: str, work, otherwise=None):
        try:
            value = work()
            self._failed.discard(what)
            return value
        except Exception as error:  # noqa: BLE001  (the same failure is written to the log once, not at every reading)
            if what not in self._failed:
                self._failed.add(what)
                log.warning("%s: %s: %s", what, type(error).__name__, error)
            return otherwise

    def _writers(self, m) -> dict:
        return {
            "volume": lambda v: m.set_sound(False, int(v)), "mic": lambda v: m.set_sound(True, int(v)),
            "volumeMuted": lambda v: m.set_mute(False, bool(v)), "micMuted": lambda v: m.set_mute(True, bool(v)),
            "brightness": lambda v: m.set_brightness(int(v)), "quiet": lambda v: m.set_quiet(bool(v)), "dark": lambda v: m.set_dark(bool(v)),
            "keyboard": lambda _v: m.keyboard(),
        }

    def _run(self) -> None:
        try:
            m = self.machine = self._make()
        except Exception:
            log.exception("The panel's Windows side could not start")
            return
        writers = self._writers(m)
        measured = 0.0
        while not self._stopped:
            self._wake.wait(0.4 if self._open else None)
            self._wake.clear()
            with self._lock:
                asked, self._asked = self._asked, {}
            for name, value in asked.items():
                self._try(f"{name} could not be set", lambda n=name, v=value: writers[n](v))
            if asked:
                with self._lock:
                    if self._asked:
                        continue  # a slider is still moving: write it first
            if not self._open or self._stopped:
                continue
            got: dict = {}
            got["volume"], got["volumeMuted"] = self._try("The volume could not be read", lambda: m.sound(False), (-1, False))
            got["mic"], got["micMuted"] = self._try("The microphone could not be read", lambda: m.sound(True), (-1, False))
            got["brightness"] = self._try("The brightness could not be read", m.brightness, -1)
            got["quiet"] = self._try("Do not disturb could not be read", m.quiet, False)
            got["dark"] = self._try("The theme could not be read", m.dark, True)
            got["taskbar"] = self._try("The taskbar could not be read", self._taskbar[0], True)
            if time.monotonic() - measured > 0.95:
                measured = time.monotonic()
                got["cpu"] = self._try("The processor could not be read", m.cpu, -1)
                got["memory"], got["used"], got["total"] = self._try("The memory could not be read", m.memory, (0.0, 0.0, 0.0))
            self._from_worker.emit(got)

    # --- Qt's thread ---
    def _took(self, got: dict) -> None:
        with self._lock:
            waiting = set(self._asked)
        got = {k: v for k, v in got.items() if k not in waiting}  # a reading older than what the user just asked is not shown
        cpu = got.pop("cpu", None)
        new = {**self._state, **got}
        if cpu is not None and cpu >= 0:
            new["cpu"] = cpu
            history = self._state["history"] if any(self._state["history"]) else [cpu] * HISTORY
            new["history"] = [*history[1:], cpu]
        if new != self._state:
            self._state = new
            self.changed.emit()

    state = Property("QVariantMap", lambda self: self._state, notify=changed)

    @Slot(str, "QVariant")
    def set(self, name: str, value) -> None:
        if name == "taskbar":  # on Qt's thread: main.py keeps it so
            self._taskbar[1](bool(value))
        else:
            with self._lock:
                self._asked.pop(name, None)
                self._asked[name] = value
            self._wake.set()
        if name in self._state:  # shown at once; Windows' own answer comes with the next reading
            self._state = {**self._state, name: value}
            self.changed.emit()

    @Slot(str)
    def flip(self, name: str) -> None:
        self.set(name, not self._state[name])

    @Slot(str)
    def later(self, what: str) -> None:
        """After the panel has slid away: the touch keyboard, the lock, sleep, restart, shutdown or Windows' settings."""
        if what == "keyboard":
            QTimer.singleShot(330, lambda: self.set("keyboard", True))
        else:
            QTimer.singleShot(330, lambda: self._power(what))

    def set_open(self, on: bool) -> None:
        self._open = on
        self._wake.set()

    def stop(self) -> None:
        self._stopped = True
        self._wake.set()
