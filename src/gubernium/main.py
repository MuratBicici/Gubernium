"""Puts the engine, the machine, the radios and the song together, and keeps Windows' taskbar hidden when asked to."""

from pathlib import Path
from typing import ClassVar

from iumkit.manifest import Manifest
from iumkit.module import Module, run
from iumkit.paths import module_root
from PySide6.QtCore import Property, QRect, QTimer, Signal, Slot
from PySide6.QtGui import QCursor, QGuiApplication

from . import system
from .links import Links
from .music import Music
from .panel import Panel

HERE = Path(__file__).resolve().parent
WIDTH = 440


def place(screen: QRect) -> tuple[QRect, dict]:
    """Along the right edge of the free part of the screen, its whole height."""
    width = min(WIDTH, screen.width())
    return QRect(screen.right() + 1 - width, screen.top(), width, screen.height()), {}


class Gubernium(Module):
    defaults: ClassVar[dict] = {"shortcut": "ctrl+alt+c", "taskbar": "open", "graphs": True, "player": True, "wheel": 2}  # taskbar: "open" (left to Windows) or "closed" (kept closed)
    vitaliumChanged = Signal()

    def __init__(self, qt, manifest=None, folder=HERE, host=None, machine=None, radios=None, media=None, meter=None, taskbar=None, power=None, dark=None) -> None:
        super().__init__(qt, manifest or Manifest.load(HERE / "module.json"), folder, host=host)
        self._bars = taskbar or (system.taskbar_shown, system.show_taskbar)  # (read, write)
        self._closed = self.settings.get("taskbar") == "closed"  # a mode, as the author's taskbar script had: not whether it shows this moment
        self.panel = Panel(machine, (lambda: not self._closed, self.set_taskbar), power)
        self.links = Links(self.i18n, radios)
        self.music = Music(module_root(self.manifest.id), media, meter)
        self._vitalium = False
        self._dark = dark or system.dark_now
        self._keeper = QTimer(self, interval=750)  # Explorer shows its taskbar again now and then (the Windows key, a restart)
        self._keeper.timeout.connect(self._keep_hidden)
        if self._closed:  # closed from the start, as the script did when the session began
            self._keep_hidden()
            self._keeper.start()

    def context(self):
        return {"board": self.panel, "links": self.links, "music": self.music, "gubernium": self}

    def area(self, command: str):
        self._vitalium = self.neighbour("vitalium") is not None
        self.vitaliumChanged.emit()
        self.panel.set_open(True)
        self.links.set_open(True)
        self.music.watch(True)
        point = self.anchor.center() if self.anchor is not None else QCursor.pos()
        screen = QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
        return place(screen.availableGeometry())

    @Slot()
    def closed(self) -> None:
        super().closed()
        self.panel.set_open(False)
        self.links.set_open(False)
        self.music.watch(False)

    # --- the taskbar ---
    def set_taskbar(self, shown: bool) -> None:
        """Closes Windows' taskbar and keeps it closed while Gubernium runs, or gives it back."""
        self._closed = not shown
        self.settings.set("taskbar", "open" if shown else "closed")
        self._bars[1](shown)
        (self._keeper.stop if shown else self._keeper.start)()

    def _keep_hidden(self) -> None:
        if self._bars[0]():
            self._bars[1](False)

    # --- the processor and memory boxes open Vitalium when it runs in the same host ---
    vitaliumHere = Property(bool, lambda self: self._vitalium, notify=vitaliumChanged)

    @Slot()
    def openVitalium(self) -> None:
        vitalium = self.neighbour("vitalium")
        if vitalium is not None:
            QTimer.singleShot(0, lambda: vitalium.handle("show"))  # after the panel has started to slide away

    # --- for the other modules in the same host (Questium) ---
    def radio(self, which: str) -> dict:
        """{"has", "on", "name", "busy"} of "wifi" or "bt"; read every few seconds even while the panel is closed."""
        return dict(self.links.state[which])

    def turn_radio(self, which: str, on: bool) -> None:
        self.links.turn(which, on)

    def dark(self) -> bool:
        return self._dark()

    def set_dark(self, on: bool) -> None:
        self.panel.set("dark", on)

    def set_brightness(self, percent: int) -> None:
        self.panel.set("brightness", max(0, min(100, int(percent))))

    def stop(self) -> None:
        self._keeper.stop()
        if self._closed:
            self._bars[1](True)  # nobody keeps it closed any more: given back, the mode stays for the next start
        self.panel.stop()
        self.links.stop()
        self.music.stop()
        super().stop()


def main() -> int:
    return run(Gubernium, HERE)
