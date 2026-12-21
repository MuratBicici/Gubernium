"""What QML sees of the song: its name, cover and place, how loud it plays, and the buttons.

The media sessions are read on their own thread (media.py), only while the panel is open. How loud the speakers play is read
50 times a second on another thread while the panel is open and something plays: the cover's halo and the wave follow it.
"""

import logging
import threading
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from .media import Media
from .system import WINDOWS, Audio, com

log = logging.getLogger("gubernium")


class Level:
    """How loud, 0-1, against the last seconds' quietest and loudest: quiet and loud songs move alike."""

    def __init__(self) -> None:
        self.low, self.high = 0.0, 0.2

    def of(self, peak: float) -> float:
        self.high = peak if peak > self.high else self.high + (peak - self.high) * 0.008
        self.low = peak if peak < self.low else self.low + (peak - self.low) * 0.008
        return max(0.0, min(1.0, (peak - self.low) / max(0.06, self.high - self.low))) if peak > 0.0005 else 0.0


class Pulse(threading.Thread):
    """publish(0-1) 50 times a second while going is set. Nothing is recorded: only the speakers' peak meter is read."""

    def __init__(self, publish, meter=None) -> None:
        super().__init__(daemon=True, name="Gubernium pulse")
        self.publish = publish
        self.going = threading.Event()
        self._meter = meter  # a function giving the peak, for the tests
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True
        self.going.set()

    def run(self) -> None:
        if WINDOWS and self._meter is None:
            com()
        failed, level = False, Level()
        while not self._stopped:
            self.going.wait()
            if self._stopped:
                return
            try:
                if self._meter is not None:
                    peak = self._meter
                else:
                    audio = Audio()
                    meter = audio.meter()
                    peak = lambda a=audio, m=meter: a.peak(m)
                again = time.monotonic() + 3  # the output device may have changed
                while self.going.is_set() and not self._stopped and time.monotonic() < again:
                    self.publish(level.of(peak()))
                    time.sleep(0.02)
                failed = False
            except Exception as error:  # noqa: BLE001  (no output device: tried again in a moment)
                if not failed:
                    failed = True
                    log.warning("How loud it plays cannot be read: %s: %s", type(error).__name__, error)
                time.sleep(2)


class Music(QObject):
    changed = Signal()
    pulse = Signal(float)       # 0-1, 50 times a second while the panel is open and something plays
    _from_media = Signal(dict)
    _from_pulse = Signal(float)

    def __init__(self, folder: Path, media=None, meter=None) -> None:
        super().__init__()
        self.folder = folder / "covers"
        self._state: dict = {}
        self._cover = ""
        self._made = 0
        self._open = False
        self._from_media.connect(self._took)
        self._from_pulse.connect(self.pulse)
        self.media = (media or Media)(self._from_media.emit)  # media: a class taking publish, for the tests
        self._pulse = Pulse(self._from_pulse.emit, meter)
        self.media.start()
        self._pulse.start()

    def _took(self, state: dict) -> None:
        state = dict(state)
        data = state.pop("cover", None)
        if not state:
            self._cover = ""
        elif data is not None:
            self._cover = self._keep(data)
        if state:
            state["coverUrl"] = self._cover
        if state != self._state:
            self._state = state
            self.changed.emit()
        self._pace()

    def _keep(self, data: bytes) -> str:
        """The cover as a file QML can show; the last two stay, the one before is shown while the new one loads."""
        if not data:
            return ""
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            for old in sorted(self.folder.glob("cover-*"), key=lambda f: f.stat().st_mtime)[:-1]:
                old.unlink(missing_ok=True)
            self._made += 1
            path = self.folder / f"cover-{int(time.time())}-{self._made}.img"
            path.write_bytes(data)
            return path.as_uri()
        except OSError as error:
            log.warning("The cover could not be kept: %s", error)
            return ""

    def _pace(self) -> None:
        if self._open and self._state.get("playing"):
            self._pulse.going.set()
        else:
            self._pulse.going.clear()

    state = Property("QVariantMap", lambda self: self._state, notify=changed)

    @Slot()
    def toggle(self) -> None:
        self.media.command("toggle")

    @Slot()
    def previous(self) -> None:
        self.media.command("previous")

    @Slot()
    def next(self) -> None:
        self.media.command("next")

    @Slot(float)
    def seek(self, seconds: float) -> None:
        self.media.command("seek", seconds)

    def watch(self, on: bool) -> None:
        self._open = on
        self.media.watch(on)
        self._pace()

    def stop(self) -> None:
        self.media.stop()
        self._pulse.stop()
