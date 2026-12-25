"""Puts the engine, the machine, the radios and the song together, and keeps Windows' taskbar hidden when asked to."""

from pathlib import Path
from typing import ClassVar

from iumkit import app
from iumkit.manifest import Manifest
from iumkit.module import Module, run
from iumkit.paths import module_root
from PySide6.QtCore import Property, QRect, QTimer, Signal, Slot
from PySide6.QtGui import QCursor, QGuiApplication

from . import system
from .keeper import Keeper, holder
from .links import Links
from .music import Music
from .panel import Panel

HERE = Path(__file__).resolve().parent
WIDTH = 440
HOLDS = "gubernium_holds_the_taskbar"  # on the application object: a new version of this module shares nothing else with the old one
RENEWAL, RESTART = 5, 20               # s: how long the taskbar stays closed while nobody asks for it


def place(screen: QRect, anchor: QRect | None = None) -> tuple[QRect, dict]:
    """Along the right edge of the free part of the screen, its whole height; along the left one when the bar piece that opened it is in that half."""
    width = min(WIDTH, screen.width())
    left = anchor is not None and anchor.center().x() < screen.center().x()
    return QRect(screen.left() if left else screen.right() + 1 - width, screen.top(), width, screen.height()), {"fromLeft": left}


class Gubernium(Module):
    defaults: ClassVar[dict] = {"shortcut": "ctrl+alt+c", "taskbar": "open", "graphs": True, "player": True, "wheel": 2}  # taskbar: "open" (left to Windows) or "closed" (kept closed)
    vitaliumChanged = Signal()

    def __init__(self, qt, manifest=None, folder=HERE, host=None, machine=None, radios=None, media=None, meter=None, taskbar=None, power=None, dark=None, helper=None) -> None:
        super().__init__(qt, manifest or Manifest.load(HERE / "module.json"), folder, host=host)
        # (read, write); with made-up ones there is no helper, unless it is given as well
        self.keeper = Keeper(*(taskbar or (system.taskbar_shown, system.show_taskbar)), start=helper or (None if taskbar else holder))
        self._closed = self.settings.get("taskbar") == "closed"  # a mode, as the author's taskbar script had: not whether it shows this moment
        self._left = self._ending = False
        qt.setProperty(HOLDS, self._closed)
        qt.aboutToQuit.connect(self._end)
        if self._closed:  # from the start, as the script did when the session began, and before the slower parts below
            self.keeper.close()
        try:
            self.panel = Panel(machine, (lambda: not self._closed, self.set_taskbar), power)
            self.links = Links(self.i18n, radios)
            self.music = Music(module_root(self.manifest.id), media, meter)
        except Exception:  # nobody would ever stop us, so nobody would give the taskbar back
            qt.setProperty(HOLDS, False)
            if self._closed:
                self.keeper.open()
            raise
        self._vitalium = False
        self._dark = dark or system.dark_now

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
        return place(screen.availableGeometry(), self.anchor)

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
        (self.keeper.open if shown else self.keeper.close)()

    def _let_go(self) -> None:
        """Nobody keeps it closed any more: given back, and the mode stays for the next start. But not when Gubernium or the whole
        program only starts again: the helper stays until the next one is there, and the taskbar never shows. Which of these it is
        cannot be told yet: Corium starts a new version right after it has stopped the old one, and it stops the modules to quit too."""
        self.qt.setProperty(HOLDS, False)
        self.keeper.leave(RESTART if getattr(app, "_again", "") else RENEWAL)
        self._left = True
        if self._ending:
            self._settle()
        else:
            QTimer.singleShot(0, self.qt, lambda: self._settle())  # this also keeps us alive until then: Corium has let go of us

    @Slot()
    def _end(self) -> None:
        """The program ends, no timer runs any more. On its own Gubernium hears this before it is stopped, inside Corium right after."""
        self._ending = True
        self._settle()

    def _settle(self) -> None:
        """Told apart now: a new Gubernium has said that it holds the taskbar, or the program is ending."""
        if self._left and not self.qt.property(HOLDS) and not getattr(app, "_again", ""):
            self.keeper.open()
        self._left = False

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
        if self._closed:
            self._let_go()
        self.panel.stop()
        self.links.stop()
        self.music.stop()
        super().stop()


def main() -> int:
    return run(Gubernium, HERE)
