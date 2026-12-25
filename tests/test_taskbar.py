"""The helper that keeps Windows' taskbar closed: its rules with a made-up Windows, then the real helper in processes of its own
against a stand-in for Explorer with windows of another class. Explorer's own taskbar is never touched, and nothing is seen: the
stand-in's windows have no size.
"""

import collections
import ctypes
import os
import subprocess
import sys
import textwrap
import threading
import time
import uuid
from ctypes import wintypes as w
from pathlib import Path

import pytest

from gubernium import taskbar
from gubernium.keeper import Keeper
from gubernium.taskbar import TAKEN, Holder, Taskbar

SCRIPT = Path(taskbar.__file__)
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

EXPLORER, OTHER = 10, 20  # processes


class Desktop(Taskbar):
    """Windows as the helper sees it, made up: a list of [window, class, process, visible], the front one first."""

    def __init__(self, *rows) -> None:
        self.classes, self.owner, self._owners = taskbar.CLASSES, "explorer.exe", {}
        self.rows, self.done = [list(row) for row in rows], []

    def named(self, name):
        return [row[0] for row in self.rows if row[1] == name]

    def _row(self, window):
        return next(row for row in self.rows if row[0] == window)

    def process(self, window):
        return self._row(window)[2]

    def program(self, pid):
        return {EXPLORER: "explorer.exe", EXPLORER + 1: "explorer.exe"}.get(pid, "corium.exe")

    def visible(self, window):
        return self._row(window)[3]

    def set(self, window, on):
        self.done.append((window, on))
        self._row(window)[3] = on


class FakeWatch:
    """What happens, one step for every wait."""

    def __init__(self, *steps) -> None:
        self.steps, self.words, self.taken, self.followed, self.waits = list(steps), collections.deque(), False, [], []

    def take_over(self):
        pass

    def follow(self, pid):
        self.followed.append(pid)

    def leave(self):
        pass

    def wait(self, seconds):
        self.waits.append(seconds)
        return bool(self.steps.pop(0)()) if self.steps else pytest.fail("nothing more happens, but the helper still waits")


MAIN, SECOND = "Shell_TrayWnd", "Shell_SecondaryTrayWnd"


def test_trayiums_window_in_front_is_not_taken_for_the_taskbar():
    """As it was on a real desktop: Trayium's hidden window first, Explorer's behind it and visible. Asking only the first one said
    "hidden", and the taskbar stayed on the screen for hours."""
    desktop = Desktop((1, MAIN, OTHER, False), (2, MAIN, EXPLORER, True))
    assert desktop.windows() == [2] and desktop.shown()
    desktop.show(False)
    assert desktop.done == [(2, False)] and not desktop.shown()
    desktop.rows[0][3] = True  # Trayium's is visible: nothing of the taskbar's shows for that
    assert not desktop.shown()
    desktop.show(True)
    assert desktop.done[1:] == [(2, True)]


def test_every_screen_counts():
    desktop = Desktop((2, MAIN, EXPLORER, False), (3, SECOND, EXPLORER, True), (4, SECOND, OTHER, True))
    assert desktop.shown()
    desktop.show(False)
    assert desktop.done == [(3, False)]


def test_it_hides_at_once_and_gives_back_when_told():
    desktop = Desktop((1, MAIN, OTHER, False), (2, MAIN, EXPLORER, True), (3, SECOND, EXPLORER, True))
    watch = FakeWatch(lambda: holder.shown(2), lambda: watch.words.append("open"))
    holder = Holder(desktop, watch)
    assert holder.run() == 0
    assert watch.followed == [EXPLORER]
    assert desktop.done == [(2, False), (3, False), (2, False), (2, True), (3, True)]


def test_a_new_explorer_is_followed_and_awaited_closely():
    desktop = Desktop((2, MAIN, EXPLORER, True))

    def gone():
        desktop.rows.clear()
        return True

    watch = FakeWatch(gone, lambda: desktop.rows.append([9, MAIN, EXPLORER + 1, True]), lambda: watch.words.append("open"))
    holder = Holder(desktop, watch)
    assert holder.run() == 0
    assert watch.followed == [EXPLORER, 0, EXPLORER + 1]
    assert watch.waits == [taskbar.LOOK, taskbar.WAIT, taskbar.LOOK]
    assert desktop.done == [(2, False), (9, False), (9, True)]


@pytest.mark.parametrize(("word", "seconds"), [(None, taskbar.AFTER_CRASH), ("keep 20", 20)])
def test_left_alone_it_stays_closed_for_a_while_and_comes_back(word, seconds):
    now = [100.0]
    desktop = Desktop((2, MAIN, EXPLORER, True))

    def later(by):
        now[0] += by

    watch = FakeWatch(lambda: watch.words.extend([word, None][:1 if word is None else 2]), lambda: later(seconds - 0.1), lambda: later(0.2))
    assert Holder(desktop, watch, clock=lambda: now[0]).run() == 0
    assert desktop.done == [(2, False), (2, True)] and now[0] == pytest.approx(100 + seconds + 0.1)


def test_a_newer_helper_takes_over_without_a_flash():
    desktop = Desktop((2, MAIN, EXPLORER, True))
    watch = FakeWatch(lambda: setattr(watch, "taken", True))
    assert Holder(desktop, watch).run() == TAKEN
    assert desktop.done == [(2, False)]


# --- Gubernium's side ---
class FakeProcess:
    def __init__(self, bars):
        self.bars, self.said, self.code, self.stdin = bars, [], None, self

    def write(self, line):
        self.said.append(line.strip())

    def flush(self):
        pass

    def close(self):
        self.code = 0 if self.code is None else self.code

    def poll(self):
        return self.code

    def wait(self, _seconds=None):
        return self.code


def test_the_keeper_starts_the_helper_and_stands_behind_it(qt):
    from fake import Bars

    bars, made = Bars(), []
    keeper = Keeper(bars.read, bars.write, lambda: made.append(FakeProcess(bars)) or made[-1])
    keeper.close()
    keeper._join()
    assert bars.done == [False] and len(made) == 1
    bars.shown = True
    keeper._look()  # the helper missed it
    assert bars.done == [False, False]
    made[0].code, keeper._next = 1, 0  # it broke: another one
    keeper._look()
    keeper._join()
    assert len(made) == 2
    made[1].code = TAKEN  # another Gubernium keeps it closed: ours waits until it shows again
    keeper._look()
    keeper._look()
    assert len(made) == 2
    bars.shown = True
    keeper._look()
    keeper._join()
    assert len(made) == 3
    keeper.leave(20)
    assert made[2].said == ["keep 20"] and bars.shown is False  # nothing shows while the next one is on its way
    keeper.open()
    assert made[2].said == ["keep 20", "open"] and bars.shown is True and not keeper._timer.isActive()


# --- the real helper against a stand-in for Explorer ---
EXPLORER_SCRIPT = """
    import ctypes, sys, time
    from ctypes import wintypes as w
    u = ctypes.WinDLL("user32")
    L, P = ctypes.c_ssize_t, ctypes.c_size_t
    PROC = ctypes.WINFUNCTYPE(L, w.HWND, w.UINT, P, L)
    u.DefWindowProcW.argtypes, u.DefWindowProcW.restype = [w.HWND, w.UINT, P, L], L
    u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4 + [w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    u.CreateWindowExW.restype = w.HWND
    u.SetTimer.argtypes = [w.HWND, P, w.UINT, ctypes.c_void_p]
    class WndClass(ctypes.Structure):
        _fields_ = [("style", w.UINT), ("proc", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("instance", w.HINSTANCE), ("icon", w.HICON),
                    ("cursor", w.HANDLE), ("background", w.HBRUSH), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]
    name, shows, every = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    since, left = {}, [shows]
    def proc(hwnd, message, wparam, lparam):
        if message == 0x18:  # WM_SHOWWINDOW
            now = time.perf_counter()
            if wparam:
                since[hwnd] = now
            elif hwnd in since:
                print(f"{(now - since.pop(hwnd)) * 1000:.3f}", flush=True)
        elif message == 0x113 and hwnd == bars[0]:  # the taskbar shows itself again and again
            if left[0]:
                left[0] -= 1
                for bar in bars:
                    u.ShowWindow(w.HWND(bar), 8)
        return u.DefWindowProcW(hwnd, message, wparam, lparam)
    keep = PROC(proc)
    bars = []
    for cls in (name, name + "2"):
        u.RegisterClassW(ctypes.byref(WndClass(proc=keep, name=cls)))
        bars.append(u.CreateWindowExW(0x08000080, cls, "", 0x80000000, 0, 0, 0, 0, None, None, None, None))  # no size, not on any taskbar
    for bar in bars:
        u.ShowWindow(w.HWND(bar), 8)
    u.SetTimer(bars[0], 1, every, None)
    message = w.MSG()
    while u.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        u.DispatchMessageW(ctypes.byref(message))
"""


class Stage:
    """A stand-in for Explorer, the helpers that watch it, and what is to be cleaned up."""

    def __init__(self, folder):
        self.name = "IumBar" + uuid.uuid4().hex[:8]
        self.bar = Taskbar((self.name, self.name + "2"), Path(sys.executable).name)
        self.script = folder / "explorer.py"
        self.script.write_text(textwrap.dedent(EXPLORER_SCRIPT), encoding="utf-8")
        self.processes = []

    def explorer(self, shows=0, every=200):
        return self._run(str(self.script), self.name, str(shows), str(every))

    def helper(self):
        return self._run("-I", str(SCRIPT), "--class", f"{self.name},{self.name}2", "--owner", Path(sys.executable).name)

    def _run(self, *arguments, env=None):
        self.processes.append(subprocess.Popen([sys.executable, *arguments], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env, creationflags=0x08000000))
        return self.processes[-1]

    def until(self, wanted, seconds=8.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if wanted():
                return True
            time.sleep(0.005)
        return False

    def close(self):
        for process in self.processes:
            process.kill()
            process.communicate()
        for window in self.bar.named(taskbar.OWN_CLASS + self.name):  # a helper that still waits for the next Gubernium
            ctypes.WinDLL("user32").PostMessageW(w.HWND(window), taskbar.WM_CLOSE, 0, 0)


@pytest.fixture
def stage(tmp_path):
    stage = Stage(tmp_path)
    yield stage
    stage.close()


@windows_only
def test_the_real_helper_hides_within_milliseconds_and_gives_back(stage):
    explorer = stage.explorer(shows=15, every=100)
    assert stage.until(lambda: len(stage.bar.windows()) == 2 and stage.bar.shown())
    helper = stage.helper()
    times = sorted(float(explorer.stdout.readline()) for _ in range(24))
    assert times[len(times) // 2] < 40, times  # ms; the median, the build server is slow now and then
    helper.stdin.write("open\n")
    helper.stdin.flush()
    assert helper.wait(5) == 0
    assert stage.until(lambda: all(map(stage.bar.visible, stage.bar.windows())))


@windows_only
def test_the_real_helper_outlives_explorer_and_its_own_program(stage):
    first = stage.explorer()
    assert stage.until(lambda: stage.bar.shown())
    helper = stage.helper()
    assert stage.until(lambda: not stage.bar.shown())
    first.kill()
    first.wait()
    stage.explorer()
    assert stage.until(lambda: len(stage.bar.windows()) == 2 and not stage.bar.shown(), 5)
    newer = stage.helper()  # the program has started again
    assert helper.wait(5) == TAKEN and not stage.bar.shown()
    newer.stdin.close()  # and now it is gone without a word
    began = time.monotonic()
    assert newer.wait(8) == 0
    assert 1.0 < time.monotonic() - began and stage.until(lambda: all(map(stage.bar.visible, stage.bar.windows())))


GUBERNIUM_SCRIPT = """
    import subprocess, sys, time
    sys.path.insert(0, sys.argv[1])
    from fake import FakeMachine, FakeMedia, FakeRadios
    from iumkit import app as engine
    from iumkit.theme import Theme
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication
    from gubernium.main import Gubernium
    from gubernium.taskbar import Taskbar
    qt = QGuiApplication([])
    name, owner, what = sys.argv[3:6]
    class Host:
        theme = Theme()
    bar = Taskbar((name, name + "2"), owner)
    started = []
    def helper():
        started.append(subprocess.Popen([sys.executable, "-I", sys.argv[2], "--class", f"{name},{name}2", "--owner", owner], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True))
        return started[-1]
    made = []
    def make():
        made.append(Gubernium(qt, host=Host(), machine=FakeMachine, radios=FakeRadios, media=FakeMedia, meter=lambda: 0.5,
                              taskbar=(bar.shown, bar.show), power=print, helper=helper))
    # Corium asks to be told of the end before it makes its modules; on its own Gubernium is there first
    if what == "alone":
        make()
        qt.aboutToQuit.connect(made[0].stop)
    else:
        qt.aboutToQuit.connect(lambda: made.pop().stop())
        make()
    def act():
        if what == "renew":  # as Corium does it
            made.pop().stop()
            make()
            QTimer.singleShot(1500, lambda: print("renewed", flush=True))
        elif what == "off":
            made.pop().stop()
            made.append(type("Nothing", (), {"stop": lambda self: None})())
            QTimer.singleShot(1500, lambda: print("off", flush=True))
        elif what == "busy":  # Qt's thread and Python's lock are both held
            print("busy", flush=True)
            sum(range(150_000_000))
        elif what == "restart":
            engine.restart(qt)
        else:
            qt.quit()
    QTimer.singleShot(1500, act)
    sys.exit(qt.exec())
"""


def gubernium(stage, folder, what):
    home = folder / what
    (home / "gubernium").mkdir(parents=True)
    (home / "gubernium" / "settings.json").write_text('{"taskbar": "closed", "welcomed": true, "shortcut": ""}', encoding="utf-8")
    script = folder / "gubernium_alone.py"
    script.write_text(textwrap.dedent(GUBERNIUM_SCRIPT), encoding="utf-8")
    return stage._run(str(script), str(Path(__file__).parent), str(SCRIPT), stage.name, Path(sys.executable).name, what,
                      env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "IUM_HOME": str(home)})


@windows_only
def test_a_renewed_gubernium_does_not_let_the_taskbar_show(stage, tmp_path):
    explorer = stage.explorer()
    assert stage.until(lambda: stage.bar.shown())
    program = gubernium(stage, tmp_path, "renew")
    explorer.stdout.readline(), explorer.stdout.readline()  # hidden for the first time
    watched = [time.monotonic() + 30, False]
    line = []
    threading.Thread(target=lambda: line.append(program.stdout.readline()), daemon=True).start()
    while not line and time.monotonic() < watched[0]:
        watched[1] = watched[1] or stage.bar.shown()
    assert line == ["renewed\n"] and not watched[1]
    program.kill()


@windows_only
def test_switched_off_or_quit_it_comes_back_soon(stage, tmp_path):
    stage.explorer()
    program = gubernium(stage, tmp_path, "off")
    assert program.stdout.readline() == "off\n" and stage.bar.shown()  # well before the helper's own patience ends
    program.kill()
    for how in ("quit", "alone"):
        program = gubernium(stage, tmp_path, how)
        assert stage.until(lambda: not stage.bar.shown())
        assert program.wait(20) == 0
        assert stage.until(stage.bar.shown, 0.5), how


@windows_only
def test_it_stays_closed_while_the_program_starts_again(stage, tmp_path):
    stage.explorer()
    program = gubernium(stage, tmp_path, "restart")
    assert stage.until(lambda: not stage.bar.shown())
    program.wait(20)
    assert not stage.until(stage.bar.shown, 3)  # longer than after a crash


@windows_only
def test_a_busy_program_does_not_hold_the_helper_up(stage, tmp_path):
    program = gubernium(stage, tmp_path, "busy")
    assert program.stdout.readline() == "busy\n"
    explorer = stage.explorer(shows=5, every=100)
    times = sorted(float(explorer.stdout.readline()) for _ in range(12))
    assert program.poll() is None and times[6] < 40, times
