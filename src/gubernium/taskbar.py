"""Windows' taskbar, kept closed: which windows it is made of, and the helper that hides them the moment Explorer shows one.

The helper is a process of its own, without Qt, for two reasons. It hides within a few milliseconds however busy the program
is that draws the bar and the panels. And it outlives that program: when Gubernium stops without a word the taskbar comes back
by itself, and while Corium starts again with a new version it stays closed.

How: Windows tells it about every window Explorer shows (SetWinEventHook, no code inside Explorer), and once a second it looks
itself. When Explorer ends, it waits for the next one and is there before the new taskbar has been drawn. Only the windows'
visibility is changed; the "automatically hide the taskbar" setting stays as the user has it.

Trayium's helper has a window of the taskbar's class as well, and it is the first one Windows finds: only Explorer's count here.

Read from the input, a line each:
    open        give the taskbar back at once and stop
    keep 20     whoever started us goes and another one will come: stay for so many seconds, then give it back
    The end of the input, with nothing said before, is a crash: like "keep 2".
A newer helper takes the taskbar over from an older one, which then stops and leaves everything as it is (it returns TAKEN).

python -I taskbar.py [--class NAME[,NAME]] [--owner PROGRAM]    for tests: other windows than the taskbar's
"""

import collections
import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes as w

CLASSES = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")  # on the main screen, on the others
OWNER = "explorer.exe"
OWN_CLASS = "IumGuberniumTaskbar"
TAKEN = 3          # returned when a newer helper has taken over
LOOK = 1.0         # s: a look of its own, in case Windows did not tell
WAIT = 0.015       # s: between two looks while there is no taskbar at all; it comes any moment
WAIT_LONG = 0.5    # s: the same after a minute
AFTER_CRASH = 2.0  # s
SW_HIDE, SW_SHOWNA = 0, 8
SHOWN = 0x8002     # EVENT_OBJECT_SHOW
WM_CLOSE, WM_WORD, WM_TAKEN = 0x10, 0x8001, 0x8002  # WM_APP + 1, + 2
CALLBACK = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
EVENT = CALLBACK(None, w.HANDLE, w.DWORD, w.HWND, w.LONG, w.LONG, w.DWORD, w.DWORD)
WINDOW = CALLBACK(ctypes.c_ssize_t, w.HWND, w.UINT, ctypes.c_size_t, ctypes.c_ssize_t)


class Taskbar:
    """Explorer's taskbar windows. All of it asks or tells Windows directly, nothing is remembered but who owns a window."""

    def __init__(self, classes=CLASSES, owner: str = OWNER) -> None:
        self.classes, self.owner = tuple(classes), owner.lower()
        self._owners: dict[tuple[int, int], bool] = {}  # (window, process) -> is it Explorer's
        # Libraries of our own: the argument types set here do not reach other code in the process
        u, k = self.u, self.k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        for function, arguments, result in (
            (u.FindWindowExW, [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR], w.HWND), (u.GetWindowThreadProcessId, [w.HWND, ctypes.POINTER(w.DWORD)], w.DWORD),
            (u.IsWindowVisible, [w.HWND], w.BOOL), (u.ShowWindowAsync, [w.HWND, ctypes.c_int], w.BOOL), (u.GetClassNameW, [w.HWND, w.LPWSTR, ctypes.c_int], ctypes.c_int),
            (k.OpenProcess, [w.DWORD, w.BOOL, w.DWORD], w.HANDLE), (k.CloseHandle, [w.HANDLE], w.BOOL),
            (k.QueryFullProcessImageNameW, [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)], w.BOOL),
        ):
            function.argtypes, function.restype = arguments, result

    def named(self, name: str) -> list[int]:
        """The top-level windows of that class, the front one first."""
        found, last = [], None
        while last := self.u.FindWindowExW(None, last, name, None):
            found.append(last)
        return found

    def process(self, window: int) -> int:
        pid = w.DWORD()
        self.u.GetWindowThreadProcessId(window, ctypes.byref(pid))
        return pid.value

    def program(self, pid: int) -> str:
        handle = self.k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            text, size = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
            return os.path.basename(text.value).lower() if self.k.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size)) else ""
        finally:
            self.k.CloseHandle(handle)

    def ours(self, window: int) -> bool:
        """Is it Explorer's, and not the window of a program that stands in for the taskbar?"""
        key = (window, self.process(window))
        if key not in self._owners:
            if len(self._owners) > 50:
                self._owners.clear()
            self._owners[key] = self.program(key[1]) == self.owner
        return self._owners[key]

    def windows(self) -> list[int]:
        return [window for name in self.classes for window in self.named(name) if self.ours(window)]

    def is_one(self, window: int) -> bool:
        name = ctypes.create_unicode_buffer(64)
        return bool(self.u.GetClassNameW(window, name, 64)) and name.value in self.classes and self.ours(window)

    def visible(self, window: int) -> bool:
        return bool(self.u.IsWindowVisible(window))

    def shown(self) -> bool:
        return any(self.visible(window) for window in self.windows())

    def show(self, on: bool) -> None:
        """Without waiting: Explorer does it when it can."""
        for window in self.windows():
            if self.visible(window) != on:
                self.set(window, on)

    def set(self, window: int, on: bool) -> None:
        self.u.ShowWindowAsync(window, SW_SHOWNA if on else SW_HIDE)


class Watch:
    """What Windows has to tell: a window was shown, Explorer has ended, a line came in, a newer helper is here."""

    def __init__(self, bar: Taskbar, shown, own_class: str = OWN_CLASS) -> None:
        self.bar, self._shown, self.own_class = bar, shown, own_class
        self.words: collections.deque[str | None] = collections.deque()  # None: the input has ended
        self.taken = False
        self._hook = self._process = None
        u, k, P, L = bar.u, bar.k, ctypes.c_size_t, ctypes.c_ssize_t

        class WndClass(ctypes.Structure):
            _fields_ = [("style", w.UINT), ("proc", WINDOW), ("cls_extra", ctypes.c_int), ("wnd_extra", ctypes.c_int), ("instance", w.HINSTANCE),
                        ("icon", w.HICON), ("cursor", w.HANDLE), ("background", w.HBRUSH), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]

        for function, arguments, result in (
            (u.RegisterClassW, [ctypes.POINTER(WndClass)], w.ATOM), (u.DefWindowProcW, [w.HWND, w.UINT, P, L], L), (u.PostMessageW, [w.HWND, w.UINT, P, L], w.BOOL),
            (u.CreateWindowExW, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4 + [w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID], w.HWND),
            (u.SetWinEventHook, [w.DWORD, w.DWORD, w.HMODULE, EVENT, w.DWORD, w.DWORD, w.DWORD], w.HANDLE), (u.UnhookWinEvent, [w.HANDLE], w.BOOL),
            (u.MsgWaitForMultipleObjectsEx, [w.DWORD, ctypes.POINTER(w.HANDLE), w.DWORD, w.DWORD, w.DWORD], w.DWORD),
            (u.PeekMessageW, [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT], w.BOOL), (u.DispatchMessageW, [ctypes.POINTER(w.MSG)], L),
            (u.RegisterWindowMessageW, [w.LPCWSTR], w.UINT), (k.GetModuleHandleW, [w.LPCWSTR], w.HMODULE), (k.GetCurrentThread, [], w.HANDLE),
            (k.SetThreadPriority, [w.HANDLE, ctypes.c_int], w.BOOL),
        ):
            function.argtypes, function.restype = arguments, result
        self._keep = EVENT(self._event), WINDOW(self._message)
        instance = k.GetModuleHandleW(None)
        u.RegisterClassW(ctypes.byref(WndClass(proc=self._keep[1], instance=instance, name=own_class)))
        self.window = u.CreateWindowExW(0x80, own_class, own_class, 0x80000000, 0, 0, 0, 0, None, None, instance, None)  # never shown
        if not self.window:
            raise OSError(f"window: {ctypes.get_last_error()}")
        k.SetThreadPriority(k.GetCurrentThread(), 2)  # above whatever keeps the processor busy: there is next to nothing to do here

    def _event(self, _hook, _event, window, thing, child, _thread, _ms) -> None:
        if window and thing == 0 and child == 0 and self.bar.is_one(window):  # OBJID_WINDOW
            self._shown(window)

    def _message(self, window, message, wparam, lparam) -> int:
        if message == WM_TAKEN:
            self.taken = True
        elif message == WM_CLOSE:  # asked by Windows or a task manager
            self.words.append("open")
        else:
            return self.bar.u.DefWindowProcW(window, message, wparam, lparam)
        return 0

    def take_over(self) -> None:
        for other in self.bar.named(self.own_class):
            if other != self.window:
                self.bar.u.PostMessageW(other, WM_TAKEN, 0, 0)

    def follow(self, pid: int) -> None:
        """From now on that process is Explorer. 0: there is none, so every program's windows are heard until the next one comes."""
        self.leave()
        self._process = self.bar.k.OpenProcess(0x100000, False, pid) if pid else None  # SYNCHRONIZE: says when it ends
        self._hook = self.bar.u.SetWinEventHook(SHOWN, SHOWN, None, self._keep[0], pid, 0, 0)  # WINEVENT_OUTOFCONTEXT

    def leave(self) -> None:
        if self._hook:
            self.bar.u.UnhookWinEvent(self._hook)
        if self._process:
            self.bar.k.CloseHandle(self._process)
        self._hook = self._process = None

    def listen(self, lines) -> None:
        def read() -> None:
            for line in lines:
                self.words.append(line.strip())
                self.bar.u.PostMessageW(self.window, WM_WORD, 0, 0)
            self.words.append(None)
            self.bar.u.PostMessageW(self.window, WM_WORD, 0, 0)

        threading.Thread(target=read, daemon=True, name="input").start()

    def wait(self, seconds: float) -> bool:
        """Until something happens, at most so long. True: Explorer has ended."""
        handles = (w.HANDLE * 1)(self._process) if self._process else None
        count = 1 if handles else 0
        ended = self.bar.u.MsgWaitForMultipleObjectsEx(count, handles, max(1, int(seconds * 1000)), 0x04FF, 0x0004) == 0 and count == 1  # QS_ALLINPUT, MWMO_INPUTAVAILABLE
        message = w.MSG()
        while self.bar.u.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            self.bar.u.DispatchMessageW(ctypes.byref(message))
        return ended


class Holder:
    """Keeps the taskbar hidden until it is told to give it back."""

    def __init__(self, bar, watch=None, clock=time.monotonic, own_class: str = OWN_CLASS) -> None:
        self.bar, self.clock = bar, clock
        self.watch = watch or Watch(bar, self.shown, own_class)
        self.pid = -1                    # Explorer, 0 while there is none; -1: not looked yet
        self.alone = clock()             # since when there has been no taskbar
        self.until: float | None = None  # until when we stay without whoever started us

    def shown(self, window: int) -> None:
        self.bar.set(window, False)

    def look(self) -> None:
        windows = self.bar.windows()
        pid = self.bar.process(windows[0]) if windows else 0
        if pid != self.pid:
            self.watch.follow(pid)  # first, so that nothing is missed between the look and the hook
            self.pid, self.alone = pid, self.clock()
        self.bar.show(False)

    def said(self) -> bool:
        """What came in. True: the taskbar is to be given back now."""
        while self.watch.words:
            word = self.watch.words.popleft()
            if word == "open":
                return True
            if word is None:
                self.until = self.until or self.clock() + AFTER_CRASH
            elif word.startswith("keep "):
                self.until = self.clock() + float(word[5:])
        return self.until is not None and self.clock() >= self.until

    def pause(self) -> float:
        pause = LOOK if self.pid else WAIT if self.clock() - self.alone < 60 else WAIT_LONG
        return pause if self.until is None else max(0.0, min(pause, self.until - self.clock()))

    def run(self) -> int:
        self.look()
        self.watch.take_over()
        while True:
            if self.watch.wait(self.pause()):
                self.watch.follow(0)
                self.pid, self.alone = 0, self.clock()
            if self.watch.taken:
                self.watch.leave()
                return TAKEN
            if self.said():
                self.watch.leave()
                self.bar.show(True)
                return 0
            self.look()


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)

    def option(name: str, default: str) -> str:
        return arguments[arguments.index(name) + 1] if name in arguments else default

    classes = tuple(option("--class", ",".join(CLASSES)).split(","))
    holder = Holder(Taskbar(classes, option("--owner", OWNER)), own_class=OWN_CLASS if classes == CLASSES else OWN_CLASS + classes[0])  # a trial never sends the real one away
    holder.watch.listen(sys.stdin)
    return holder.run()


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)  # the thread that reads the input may still be waiting for a line
