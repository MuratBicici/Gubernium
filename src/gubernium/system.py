"""Gubernium's Windows side, apart from the radios (links.py) and what plays (music.py): the sound and the microphone,
the screen's brightness, do not disturb, the dark theme, the taskbar, the touch keyboard, the processor and memory, and
the power buttons.

The audio objects belong to the thread that made them: a Machine is made and used on the panel's worker thread (panel.py),
never on Qt's. The audio interfaces are declared from Windows' own headers (mmdeviceapi.h, endpointvolume.h, propsys.h).
How do not disturb, the brightness and the touch keyboard are asked follows YASB (see THIRD_PARTY.md); the code is ours.
"""

import ctypes
import ctypes.wintypes
import logging
import os
import subprocess
import sys
import threading
import uuid
from typing import ClassVar

log = logging.getLogger("gubernium")
WINDOWS = sys.platform == "win32"
_com_lock = threading.Lock()


def com(sta: bool = False) -> None:
    """Opens COM on the calling thread. comtypes sets up only the thread that imports it first, with the flags it finds then."""
    with _com_lock:
        first = "comtypes" not in sys.modules
        if first:
            sys.coinit_flags = 2 if sta else 0
        import comtypes

        if not first:
            try:
                comtypes.CoInitializeEx(2 if sta else 0)
            except OSError:  # already open on this thread in the other mode: the objects work there too
                pass


def _interfaces():
    from ctypes import POINTER, c_float, c_int, c_uint32, c_ushort, c_void_p, c_wchar_p
    from ctypes.wintypes import BOOL, DWORD

    import comtypes
    from comtypes import GUID, HRESULT, STDMETHOD, IUnknown

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = (("fmtid", GUID), ("pid", DWORD))

    class PROPVARIANT(ctypes.Structure):
        _fields_ = (("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort), ("value", c_void_p), ("more", c_void_p))

    class IPropertyStore(IUnknown):
        _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
        _methods_: ClassVar[list] = [
            STDMETHOD(HRESULT, "GetCount", [POINTER(DWORD)]),
            STDMETHOD(HRESULT, "GetAt", [DWORD, POINTER(PROPERTYKEY)]),
            STDMETHOD(HRESULT, "GetValue", [POINTER(PROPERTYKEY), POINTER(PROPVARIANT)]),
        ]

    class IMMDevice(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_: ClassVar[list] = [
            STDMETHOD(HRESULT, "Activate", [POINTER(GUID), DWORD, c_void_p, POINTER(POINTER(IUnknown))]),
            STDMETHOD(HRESULT, "OpenPropertyStore", [DWORD, POINTER(POINTER(IPropertyStore))]),
            STDMETHOD(HRESULT, "GetId", [POINTER(c_wchar_p)]),
            STDMETHOD(HRESULT, "GetState", [POINTER(DWORD)]),
        ]

    class IMMDeviceCollection(IUnknown):
        _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
        _methods_: ClassVar[list] = [
            STDMETHOD(HRESULT, "GetCount", [POINTER(c_uint32)]),
            STDMETHOD(HRESULT, "Item", [c_uint32, POINTER(POINTER(IMMDevice))]),
        ]

    class IMMDeviceEnumerator(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_: ClassVar[list] = [
            STDMETHOD(HRESULT, "EnumAudioEndpoints", [c_int, DWORD, POINTER(POINTER(IMMDeviceCollection))]),
            STDMETHOD(HRESULT, "GetDefaultAudioEndpoint", [c_int, c_int, POINTER(POINTER(IMMDevice))]),
            STDMETHOD(HRESULT, "GetDevice", [c_wchar_p, POINTER(POINTER(IMMDevice))]),
        ]

    class IAudioEndpointVolume(IUnknown):
        _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
        _methods_: ClassVar[list] = [
            STDMETHOD(HRESULT, "RegisterControlChangeNotify", [c_void_p]),
            STDMETHOD(HRESULT, "UnregisterControlChangeNotify", [c_void_p]),
            STDMETHOD(HRESULT, "GetChannelCount", [POINTER(c_uint32)]),
            STDMETHOD(HRESULT, "SetMasterVolumeLevel", [c_float, POINTER(GUID)]),
            STDMETHOD(HRESULT, "SetMasterVolumeLevelScalar", [c_float, POINTER(GUID)]),
            STDMETHOD(HRESULT, "GetMasterVolumeLevel", [POINTER(c_float)]),
            STDMETHOD(HRESULT, "GetMasterVolumeLevelScalar", [POINTER(c_float)]),
            STDMETHOD(HRESULT, "SetChannelVolumeLevel", [c_uint32, c_float, POINTER(GUID)]),
            STDMETHOD(HRESULT, "SetChannelVolumeLevelScalar", [c_uint32, c_float, POINTER(GUID)]),
            STDMETHOD(HRESULT, "GetChannelVolumeLevel", [c_uint32, POINTER(c_float)]),
            STDMETHOD(HRESULT, "GetChannelVolumeLevelScalar", [c_uint32, POINTER(c_float)]),
            STDMETHOD(HRESULT, "SetMute", [BOOL, POINTER(GUID)]),
            STDMETHOD(HRESULT, "GetMute", [POINTER(BOOL)]),
        ]

    class IAudioMeterInformation(IUnknown):
        _iid_ = GUID("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
        _methods_: ClassVar[list] = [STDMETHOD(HRESULT, "GetPeakValue", [POINTER(c_float)])]

    class IQuietHoursSettings(IUnknown):  # do not disturb's profile; not in the public headers
        _iid_ = GUID("{6BFF4732-81EC-4FFB-AE67-B6C1BC29631F}")
        _methods_: ClassVar[list] = [
            STDMETHOD(HRESULT, "get_UserSelectedProfile", [POINTER(c_void_p)]),
            STDMETHOD(HRESULT, "put_UserSelectedProfile", [c_wchar_p]),
        ]

    class ITipInvocation(IUnknown):  # the touch keyboard
        _iid_ = GUID("{37C994E7-432B-4834-A2F7-DCE1F13B834B}")
        _methods_: ClassVar[list] = [STDMETHOD(HRESULT, "Toggle", [ctypes.wintypes.HWND])]

    return {"comtypes": comtypes, "GUID": GUID, "IUnknown": IUnknown, "PROPERTYKEY": PROPERTYKEY, "PROPVARIANT": PROPVARIANT, "IMMDevice": IMMDevice,
            "IMMDeviceCollection": IMMDeviceCollection, "IMMDeviceEnumerator": IMMDeviceEnumerator, "IAudioEndpointVolume": IAudioEndpointVolume,
            "IAudioMeterInformation": IAudioMeterInformation, "IPropertyStore": IPropertyStore, "IQuietHoursSettings": IQuietHoursSettings,
            "ITipInvocation": ITipInvocation, "c_wchar_p": c_wchar_p,
            "CLSID_ENUMERATOR": GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), "CLSID_QUIET": GUID("{F53321FA-34F8-4B7F-B9A3-361877CB94CF}"),
            "CLSID_TIP": GUID("{4CE576FA-83DC-4F88-951C-9D0782B4E376}"), "FRIENDLY_NAME": (GUID("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14)}


class Audio:
    """The default speakers' and microphone's volume, and how loud the speakers play. On the thread that made it."""

    CLSCTX_ALL, RENDER, CAPTURE, MULTIMEDIA = 23, 0, 1, 1

    def __init__(self) -> None:
        self.i = i = _interfaces()
        self.enumerator = i["comtypes"].CoCreateInstance(i["CLSID_ENUMERATOR"], interface=i["IMMDeviceEnumerator"], clsctx=1)  # CLSCTX_INPROC_SERVER

    def _default(self, mic: bool):
        device = ctypes.POINTER(self.i["IMMDevice"])()
        self.enumerator.GetDefaultAudioEndpoint(self.CAPTURE if mic else self.RENDER, self.MULTIMEDIA, ctypes.byref(device))
        return device

    def activate(self, device, interface):
        unknown = ctypes.POINTER(self.i["IUnknown"])()
        device.Activate(ctypes.byref(interface._iid_), self.CLSCTX_ALL, None, ctypes.byref(unknown))
        return unknown.QueryInterface(interface)

    def _endpoint(self, mic: bool):
        return self.activate(self._default(mic), self.i["IAudioEndpointVolume"])

    def read(self, mic: bool) -> tuple[int, bool]:
        """(percent, muted); (-1, False) when there is no such device."""
        try:
            endpoint = self._endpoint(mic)
        except Exception:  # noqa: BLE001  (no default device: no microphone; comtypes raises COMError, ctypes OSError)
            return -1, False
        level, mute = ctypes.c_float(), ctypes.wintypes.BOOL()
        endpoint.GetMasterVolumeLevelScalar(ctypes.byref(level))
        endpoint.GetMute(ctypes.byref(mute))
        return round(level.value * 100), bool(mute.value)

    def write(self, mic: bool, percent: int) -> None:
        endpoint = self._endpoint(mic)
        endpoint.SetMasterVolumeLevelScalar(max(0.0, min(1.0, percent / 100)), None)
        mute = ctypes.wintypes.BOOL()
        endpoint.GetMute(ctypes.byref(mute))
        if percent > 0 and mute.value:
            endpoint.SetMute(0, None)

    def mute(self, mic: bool, on: bool) -> None:
        self._endpoint(mic).SetMute(1 if on else 0, None)

    def meter(self):
        """The default speakers' peak meter: meter.GetPeakValue."""
        return self.activate(self._default(False), self.i["IAudioMeterInformation"])

    def peak(self, meter) -> float:
        value = ctypes.c_float()
        meter.GetPeakValue(ctypes.byref(value))
        return value.value


class Machine:
    """Everything the panel reads and sets, apart from the radios. Made and used on one thread."""

    PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"

    def __init__(self) -> None:
        com()
        self.audio = Audio()
        self.i = self.audio.i
        self._cpu_before: tuple[int, int] | None = None
        self._power_ready()

    # --- sound ---
    def sound(self, mic: bool) -> tuple[int, bool]:
        return self.audio.read(mic)

    def set_sound(self, mic: bool, percent: int) -> None:
        self.audio.write(mic, int(percent))

    def set_mute(self, mic: bool, on: bool) -> None:
        self.audio.mute(mic, bool(on))

    # --- brightness: the laptop's own screen, through the power plan, as Windows' own slider does ---
    def _power_ready(self) -> None:
        from ctypes import POINTER, c_void_p
        from ctypes import wintypes as w

        class GUID(ctypes.Structure):
            _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]

        self._GUID = GUID
        self._video = GUID.from_buffer_copy(uuid.UUID("7516b95f-f776-4464-8c53-06167f40cc99").bytes_le)   # GUID_VIDEO_SUBGROUP
        self._bright = GUID.from_buffer_copy(uuid.UUID("aded5e82-b909-4619-9949-f5d71dac0bcb").bytes_le)  # GUID_DEVICE_POWER_POLICY_VIDEO_BRIGHTNESS
        p = self._powrprof = ctypes.WinDLL("powrprof")
        k = self._kernel = ctypes.WinDLL("kernel32")
        p.PowerGetActiveScheme.argtypes = [c_void_p, POINTER(POINTER(GUID))]
        p.PowerSetActiveScheme.argtypes = [c_void_p, POINTER(GUID)]
        for name in ("PowerReadACValueIndex", "PowerReadDCValueIndex"):
            getattr(p, name).argtypes = [c_void_p, POINTER(GUID), POINTER(GUID), POINTER(GUID), POINTER(w.DWORD)]
        for name in ("PowerWriteACValueIndex", "PowerWriteDCValueIndex"):
            getattr(p, name).argtypes = [c_void_p, POINTER(GUID), POINTER(GUID), POINTER(GUID), w.DWORD]
        for name in ("PowerGetActiveScheme", "PowerSetActiveScheme", "PowerReadACValueIndex", "PowerReadDCValueIndex", "PowerWriteACValueIndex", "PowerWriteDCValueIndex"):
            getattr(p, name).restype = w.DWORD
        k.LocalFree.argtypes, k.LocalFree.restype = [c_void_p], c_void_p

    def _with_scheme(self, work):
        scheme = ctypes.POINTER(self._GUID)()
        if self._powrprof.PowerGetActiveScheme(None, ctypes.byref(scheme)):
            raise OSError("The power plan could not be read")
        try:
            return work(scheme)
        finally:
            self._kernel.LocalFree(scheme)

    def _on_battery(self) -> bool:
        class STATUS(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                        ("life", ctypes.wintypes.DWORD), ("full", ctypes.wintypes.DWORD)]

        status = STATUS()
        self._kernel.GetSystemPowerStatus(ctypes.byref(status))
        return status.ac == 0

    def brightness(self) -> int:
        read = self._powrprof.PowerReadDCValueIndex if self._on_battery() else self._powrprof.PowerReadACValueIndex

        def work(scheme) -> int:
            value = ctypes.wintypes.DWORD()
            if read(None, scheme, ctypes.byref(self._video), ctypes.byref(self._bright), ctypes.byref(value)):
                return -1
            return max(0, min(100, int(value.value)))

        return self._with_scheme(work)

    def set_brightness(self, percent: int) -> None:
        percent = max(0, min(100, int(percent)))

        def work(scheme) -> None:
            for write in (self._powrprof.PowerWriteACValueIndex, self._powrprof.PowerWriteDCValueIndex):
                if write(None, scheme, ctypes.byref(self._video), ctypes.byref(self._bright), percent):
                    raise OSError("The brightness could not be written")
            if self._powrprof.PowerSetActiveScheme(None, scheme):
                raise OSError("The brightness could not be applied")

        self._with_scheme(work)

    # --- do not disturb ---
    def _quiet_hours(self):
        i = self.i
        return i["comtypes"].CoCreateInstance(i["CLSID_QUIET"], interface=i["IQuietHoursSettings"], clsctx=4)  # CLSCTX_LOCAL_SERVER

    def quiet(self) -> bool:
        text = ctypes.c_void_p()
        self._quiet_hours().get_UserSelectedProfile(ctypes.byref(text))
        if not text.value:
            return False
        try:
            return not ctypes.wstring_at(text.value).endswith("Unrestricted")
        finally:
            ctypes.windll.ole32.CoTaskMemFree(text)

    def set_quiet(self, on: bool) -> None:
        self._quiet_hours().put_UserSelectedProfile("Microsoft.QuietHoursProfile." + ("PriorityOnly" if on else "Unrestricted"))

    # --- the theme ---
    def dark(self) -> bool:
        return dark_now()

    def set_dark(self, on: bool) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.PERSONALIZE, access=winreg.KEY_SET_VALUE) as key:
            for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0 if on else 1)
        send = ctypes.windll.user32.SendMessageTimeoutW
        send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
        send(0xFFFF, 0x1A, None, "ImmersiveColorSet", 2, 200, None)  # WM_SETTINGCHANGE to every window; one that does not answer is waited for 200 ms at most

    # --- the touch keyboard ---
    def keyboard(self) -> None:
        i = self.i
        desktop = ctypes.windll.user32.GetDesktopWindow
        desktop.restype = ctypes.wintypes.HWND

        def toggle() -> None:
            tip = i["comtypes"].CoCreateInstance(i["CLSID_TIP"], interface=i["ITipInvocation"], clsctx=4 | 2)  # LOCAL_SERVER | INPROC_HANDLER
            try:
                tip.Toggle(desktop())
            except Exception as error:  # noqa: BLE001  (it may open and still say it failed)
                log.debug("The touch keyboard said: %s", error)

        try:
            toggle()
        except Exception:  # noqa: BLE001  (its process is not running yet)
            os.startfile(os.path.join(os.environ.get("CommonProgramFiles", r"C:\Program Files\Common Files"), r"microsoft shared\ink\TabTip.exe"))
            threading.Event().wait(0.6)
            toggle()

    # --- the processor and memory ---
    def cpu(self) -> float:
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        self._kernel.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        total = kernel.value + user.value  # kernel time counts the idle time too
        before, self._cpu_before = self._cpu_before, (idle.value, total)
        if before is None or total == before[1]:
            return -1
        return max(0.0, min(100.0, 100 * (1 - (idle.value - before[0]) / (total - before[1]))))

    def memory(self) -> tuple[float, float, float]:
        """(percent used, GB used, GB in all)."""
        class STATUS(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"v{n}", ctypes.c_ulonglong) for n in range(7)]

        status = STATUS()
        status.size = ctypes.sizeof(status)
        self._kernel.GlobalMemoryStatusEx(ctypes.byref(status))
        return float(status.load), (status.v0 - status.v1) / 2**30, status.v0 / 2**30


def dark_now() -> bool:
    """Is the dark theme on? From the registry: cheap enough for any thread."""
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, Machine.PERSONALIZE) as key:
        return not int(winreg.QueryValueEx(key, "AppsUseLightTheme")[0])


# --- the taskbar: kept hidden by Gubernium while the user wants it so (main.py asks every 0.75 s) ---
def _taskbars() -> list[int]:
    user = ctypes.windll.user32
    user.FindWindowW.restype = user.FindWindowExW.restype = ctypes.wintypes.HWND
    user.FindWindowExW.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.HWND, ctypes.c_wchar_p, ctypes.c_wchar_p]
    found = [user.FindWindowW("Shell_TrayWnd", None)]
    other = None
    while other := user.FindWindowExW(None, other, "Shell_SecondaryTrayWnd", None):
        found.append(other)
    return [h for h in found if h]


def taskbar_shown() -> bool:
    bars = _taskbars()
    return bool(bars) and bool(ctypes.windll.user32.IsWindowVisible(bars[0]))


def show_taskbar(shown: bool) -> None:
    """Shows or hides Windows' taskbars. Without waiting: Explorer answers when it can."""
    user = ctypes.windll.user32
    for handle in _taskbars():
        if bool(user.IsWindowVisible(handle)) != shown:
            user.ShowWindowAsync(ctypes.wintypes.HWND(handle), 5 if shown else 0)  # SW_SHOW, SW_HIDE


def power(kind: str) -> None:
    if kind == "lock":
        ctypes.windll.user32.LockWorkStation()
    elif kind == "sleep":
        ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
    elif kind in ("restart", "shutdown"):
        subprocess.Popen(["shutdown.exe", "/r" if kind == "restart" else "/s", "/t", "0"], creationflags=0x08000000)  # CREATE_NO_WINDOW
    elif kind == "settings":
        os.startfile("ms-settings:")
