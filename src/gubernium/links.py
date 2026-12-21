"""Wi-Fi and Bluetooth: turning them on and off, the networks and the paired devices, connecting.

The radios are turned on and off through Windows' radio interface, the networks are listed with wlanapi, and a paired
headset is connected with one command to its sound driver. How Windows is asked follows YASB (see THIRD_PARTY.md); the
code is ours. A Wi-Fi password is handed to Windows only: it is not kept here and never written to the log.

Everything that talks to Windows runs on a thread of its own with an asyncio loop. While the panel is open it reads every
1.5 s; while it is closed only what the bar shows (the radios, the network's name and signal, how many devices are
connected), every few seconds.
"""

import asyncio
import ctypes
import logging
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Property, QObject, Signal, Slot

from .rows import Rows
from .system import Audio, com

log = logging.getLogger("gubernium")
WINDOWS = sys.platform == "win32"
ENTERPRISE = {3, 6, 8, 11}  # networks that ask for a user name (WPA, WPA2 and WPA3 enterprise)
OWE = 10                    # encrypted but asks for no password
HEADPHONES, SPEAKER, PHONE, COMPUTER = "\ue7f6", "\ue7f5", "\ue8ea", "\ue7f8"   # Segoe Fluent Icons
KEYBOARD, MOUSE, GAME, WATCH, GENERIC = "\ue765", "\ue962", "\ue7fc", "\ue916", "\ue702"
NETWORK_ROLES = ("key", "strength", "locked", "connected", "saved", "enterprise", "least", "busy", "note", "failed")
DEVICE_ROLES = ("key", "name", "glyph", "connected", "audio", "output", "mic", "unknown", "battery", "busy", "note", "failed")


class Refused(Exception):
    """A short text for the user."""


def device_glyph(major: int, minor: int) -> str:
    """The icon of a classic Bluetooth device, from its device class."""
    if major == 4:
        return HEADPHONES if minor in (1, 2, 6) else SPEAKER
    if major == 5:
        return {1: KEYBOARD, 2: MOUSE}.get(minor >> 4 & 3) or (GAME if minor & 15 in (1, 2) else GENERIC)
    return {1: COMPUTER, 2: PHONE, 7: WATCH}.get(major, GENERIC)


def le_glyph(category: int, sub: int) -> str:
    """The icon of a Bluetooth LE device, from its appearance."""
    if category == 15:
        return {1: KEYBOARD, 2: MOUSE, 3: GAME, 4: GAME}.get(sub, GENERIC)
    return {1: PHONE, 2: COMPUTER, 3: WATCH}.get(category, GENERIC)


def strength(signal: int) -> int:
    """wlanapi's 0-100 as 0-4 bars."""
    return max(0, min(4, (signal + 12) // 25))


class Wlan:
    """wlanapi.dll: the networks, scanning, connecting to a saved network, disconnecting, forgetting."""

    def __init__(self) -> None:
        from ctypes import POINTER, c_void_p
        from ctypes import wintypes as w

        class GUID(ctypes.Structure):
            _fields_ = [("b", ctypes.c_ubyte * 16)]

        class SSID(ctypes.Structure):
            _fields_ = [("n", w.ULONG), ("b", ctypes.c_ubyte * 32)]

        class INTERFACE(ctypes.Structure):
            _fields_ = [("guid", GUID), ("name", w.WCHAR * 256), ("state", ctypes.c_int)]

        class NETWORK(ctypes.Structure):
            _fields_ = [("profile", w.WCHAR * 256), ("ssid", SSID), ("kind", ctypes.c_int), ("bssids", w.ULONG), ("connectable", w.BOOL),
                        ("reason", w.DWORD), ("nphy", w.ULONG), ("phy", ctypes.c_int * 8), ("more", w.BOOL), ("signal", w.ULONG),
                        ("secure", w.BOOL), ("auth", ctypes.c_int), ("cipher", ctypes.c_int), ("flags", w.DWORD), ("reserved", w.DWORD)]

        class LIST(ctypes.Structure):
            _fields_ = [("n", w.DWORD), ("i", w.DWORD)]

        class CONNECT(ctypes.Structure):
            _fields_ = [("mode", ctypes.c_int), ("profile", w.LPCWSTR), ("ssid", c_void_p), ("bssid", c_void_p), ("kind", ctypes.c_int), ("flags", w.DWORD)]

        self.INTERFACE, self.NETWORK, self.LIST, self.CONNECT = INTERFACE, NETWORK, LIST, CONNECT
        d = self.dll = ctypes.WinDLL("wlanapi")
        H, G = w.HANDLE, POINTER(GUID)
        for name, args in (("OpenHandle", [w.DWORD, c_void_p, POINTER(w.DWORD), POINTER(H)]), ("EnumInterfaces", [H, c_void_p, POINTER(c_void_p)]),
                           ("Scan", [H, G, c_void_p, c_void_p, c_void_p]), ("GetAvailableNetworkList", [H, G, w.DWORD, c_void_p, POINTER(c_void_p)]),
                           ("Connect", [H, G, POINTER(CONNECT), c_void_p]), ("Disconnect", [H, G, c_void_p]), ("DeleteProfile", [H, G, w.LPCWSTR, c_void_p])):
            f = getattr(d, "Wlan" + name)
            f.argtypes, f.restype = args, w.DWORD
        d.WlanFreeMemory.argtypes, d.WlanFreeMemory.restype = [c_void_p], None
        self.handle, version = H(), w.DWORD()
        code = d.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(self.handle))
        if code:
            raise OSError(code, "The wireless service could not be opened")

    def _items(self, pointer, kind) -> list:
        """Copies Windows' list and gives its memory back."""
        try:
            n, start, size = self.LIST.from_address(pointer.value).n, pointer.value + ctypes.sizeof(self.LIST), ctypes.sizeof(kind)
            return [kind.from_buffer_copy(ctypes.string_at(start + i * size, size)) for i in range(n)]
        finally:
            self.dll.WlanFreeMemory(pointer)

    def interfaces(self) -> list:
        p = ctypes.c_void_p()
        code = self.dll.WlanEnumInterfaces(self.handle, None, ctypes.byref(p))
        if code:
            raise OSError(code, "The wireless card could not be read")
        return self._items(p, self.INTERFACE)

    def scan(self) -> None:
        for card in self.interfaces():
            self.dll.WlanScan(self.handle, ctypes.byref(card.guid), None, None, None)

    def networks(self) -> list[dict]:
        found: dict[str, dict] = {}
        for card in self.interfaces():
            p = ctypes.c_void_p()
            code = self.dll.WlanGetAvailableNetworkList(self.handle, ctypes.byref(card.guid), 0, None, ctypes.byref(p))
            if code == 5:
                raise PermissionError("Windows wants the location permission for the list of networks")
            if code:  # no list while the card is off or just turning on
                continue
            for n in self._items(p, self.NETWORK):
                name = bytes(n.ssid.b[:n.ssid.n]).decode("utf-8", errors="replace").strip("\0 ")
                if not name:
                    continue  # a hidden network
                row = {"ssid": name, "signal": int(n.signal), "secure": bool(n.secure) and n.auth != OWE, "enterprise": n.auth in ENTERPRISE,
                       "wep": n.auth in (1, 2), "connected": bool(n.flags & 1), "profile": n.profile if n.flags & 2 else "", "card": card.guid}
                had = found.get(name)
                if had is None:
                    found[name] = row
                else:  # one name may come twice, saved and not saved
                    better = row if (row["connected"], bool(row["profile"])) > (had["connected"], bool(had["profile"])) else had
                    found[name] = {**better, "signal": max(had["signal"], row["signal"])}
        return list(found.values())

    def connect(self, network: dict) -> None:
        code = self.dll.WlanConnect(self.handle, ctypes.byref(network["card"]), ctypes.byref(self.CONNECT(0, network["profile"], None, None, 1, 0)), None)
        if code:
            raise OSError(code, "Windows did not take the request to connect")

    def disconnect(self, network: dict) -> None:
        code = self.dll.WlanDisconnect(self.handle, ctypes.byref(network["card"]), None)
        if code:
            raise OSError(code, "The connection could not be cut")

    def forget(self, card, profile: str) -> int:
        return self.dll.WlanDeleteProfile(self.handle, ctypes.byref(card), profile, None)


class AudioLink:
    """Connects and separates a paired Bluetooth headset or speaker. On a thread of its own."""

    def __init__(self) -> None:
        from ctypes import POINTER, c_ulong, c_void_p, c_wchar_p
        from typing import ClassVar

        from comtypes import GUID, HRESULT, STDMETHOD, IUnknown

        class KSPROPERTY(ctypes.Structure):
            _fields_ = [("set", GUID), ("id", c_ulong), ("flags", c_ulong)]

        class IDeviceTopology(IUnknown):
            _iid_ = GUID("{2A07407E-6497-4A18-9787-32F79BD0D98F}")
            _methods_: ClassVar[list] = [STDMETHOD(HRESULT, "GetConnectorCount", [POINTER(c_ulong)]),
                                         STDMETHOD(HRESULT, "GetConnector", [c_ulong, POINTER(POINTER(IUnknown))])]

        class IConnector(IUnknown):
            _iid_ = GUID("{9C2C4058-23F5-41DE-877A-DF3AF236A09E}")
            _methods_: ClassVar[list] = [STDMETHOD(HRESULT, "GetType", [POINTER(c_ulong)]), STDMETHOD(HRESULT, "GetDataFlow", [POINTER(c_ulong)]),
                                         STDMETHOD(HRESULT, "ConnectTo", [c_void_p]), STDMETHOD(HRESULT, "Disconnect", []),
                                         STDMETHOD(HRESULT, "IsConnected", [POINTER(c_ulong)]), STDMETHOD(HRESULT, "GetConnectedTo", [POINTER(c_void_p)]),
                                         STDMETHOD(HRESULT, "GetConnectorIdConnectedTo", [POINTER(c_wchar_p)]),
                                         STDMETHOD(HRESULT, "GetDeviceIdConnectedTo", [POINTER(c_wchar_p)])]

        class IKsControl(IUnknown):
            _iid_ = GUID("{28F54685-06FD-11D2-B27A-00A0C9223196}")
            _methods_: ClassVar[list] = [STDMETHOD(HRESULT, "KsProperty", [POINTER(KSPROPERTY), c_ulong, c_void_p, c_ulong, POINTER(c_ulong)])]

        self.KSPROPERTY, self.IDeviceTopology, self.IConnector, self.IKsControl = KSPROPERTY, IDeviceTopology, IConnector, IKsControl
        self.one_shot = GUID("{7FA06C40-B8F6-4C7E-8556-E8C33A12E54D}")  # KSPROPSETID_BtAudio: 0 connect, 1 disconnect
        self.audio = Audio()
        self._known: dict = {}

    def _text(self, call) -> str:
        text = ctypes.c_wchar_p()
        call(ctypes.byref(text))
        value = text.value or ""
        ctypes.windll.ole32.CoTaskMemFree(ctypes.cast(text, ctypes.c_void_p))
        return value

    def _name(self, device) -> str:
        i = self.audio.i
        store = ctypes.POINTER(i["IPropertyStore"])()
        device.OpenPropertyStore(0, ctypes.byref(store))
        fmtid, pid = i["FRIENDLY_NAME"]
        value, wanted = i["PROPVARIANT"](), i["PROPERTYKEY"](fmtid, pid)
        store.GetValue(ctypes.byref(wanted), ctypes.byref(value))
        name = ctypes.wstring_at(value.value) if value.vt == 31 and value.value else ""
        ctypes.windll.ole32.PropVariantClear(ctypes.byref(value))
        return name

    def _ends(self):
        """Sound ends: (microphone?, active?, the drivers they lead to, their name in lower case)."""
        i = self.audio.i
        for flow in (0, 1):
            collection = ctypes.POINTER(i["IMMDeviceCollection"])()
            self.audio.enumerator.EnumAudioEndpoints(flow, 15, ctypes.byref(collection))  # every state
            count = ctypes.c_uint32()
            collection.GetCount(ctypes.byref(count))
            for n in range(count.value):
                try:
                    device = ctypes.POINTER(i["IMMDevice"])()
                    collection.Item(n, ctypes.byref(device))
                    state = ctypes.wintypes.DWORD()
                    device.GetState(ctypes.byref(state))
                    key = (self._text(device.GetId), state.value)
                    if key not in self._known:  # a name and its drivers do not change: read once
                        name = self._name(device).casefold()
                        try:
                            topology = self.audio.activate(device, self.IDeviceTopology)
                            many = ctypes.c_ulong()
                            topology.GetConnectorCount(ctypes.byref(many))
                            drivers = []
                            for c in range(many.value):
                                unknown = ctypes.POINTER(i["IUnknown"])()
                                topology.GetConnector(c, ctypes.byref(unknown))
                                drivers.append(self._text(unknown.QueryInterface(self.IConnector).GetDeviceIdConnectedTo))
                        except Exception:  # noqa: BLE001  (an end with no topology)
                            drivers = []
                        self._known[key] = (drivers, name)
                    yield flow == 1, key[1] == 1, *self._known[key]
                except Exception as error:  # noqa: BLE001  (an end that went away while being read)
                    log.debug("A sound end was skipped: %s", error)
                    continue

    @staticmethod
    def belongs(address: int, name: str, drivers: list, end_name: str) -> bool:
        """Is this sound end the device's? By its Bluetooth address first, else by its name."""
        return any(f"{address:012X}" in d.upper().replace(":", "").replace("_", "") for d in drivers) or bool(name) and name in end_name

    def state(self, devices: list[tuple[int, str]]) -> dict[int, tuple[bool, bool]]:
        """{address: (sound connected, microphone connected)}. A device with no sound end is left out."""
        found: dict[int, tuple[bool, bool]] = {}
        for mic, active, drivers, end_name in self._ends():
            for address, name in devices:
                if self.belongs(address, name.casefold().strip(), drivers, end_name):
                    out, inn = found.get(address, (False, False))
                    found[address] = (out or active and not mic, inn or active and mic)
        return found

    def link(self, address: int, name: str, on: bool) -> bool:
        """True when the command reached at least one sound end."""
        seen, done = set(), False
        for _mic, _active, drivers, end_name in self._ends():
            if not self.belongs(address, name.casefold().strip(), drivers, end_name):
                continue
            for driver in drivers:
                if driver in seen or "BTH" not in driver.upper():
                    continue
                seen.add(driver)
                try:
                    device = ctypes.POINTER(self.audio.i["IMMDevice"])()
                    self.audio.enumerator.GetDevice(driver, ctypes.byref(device))
                    control = self.audio.activate(device, self.IKsControl)
                    prop = self.KSPROPERTY(self.one_shot, 0 if on else 1, 1)  # KSPROPERTY_TYPE_GET
                    back = ctypes.c_ulong()
                    control.KsProperty(ctypes.byref(prop), ctypes.sizeof(prop), None, 0, ctypes.byref(back))
                    done = True
                except Exception as error:  # noqa: BLE001
                    log.info("A sound end did not answer: %s", error)
        return done


class Batteries:
    """The battery a device tells Windows about. Not every device does."""

    def __init__(self) -> None:
        import uuid
        from ctypes import POINTER, c_void_p
        from ctypes import wintypes as w

        class DEVPROPKEY(ctypes.Structure):
            _fields_ = [("g", ctypes.c_ubyte * 16), ("n", w.ULONG)]

        self.key = DEVPROPKEY((ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID("104EA319-6EE2-4701-BD47-8DDBF425BBE5").bytes_le), 2)  # DEVPKEY_Bluetooth_Battery
        d = self.dll = ctypes.WinDLL("cfgmgr32")
        for name, args in (("CM_Get_Device_ID_List_SizeW", [POINTER(w.ULONG), w.LPCWSTR, w.ULONG]), ("CM_Get_Device_ID_ListW", [w.LPCWSTR, c_void_p, w.ULONG, w.ULONG]),
                           ("CM_Locate_DevNodeW", [POINTER(w.DWORD), w.LPCWSTR, w.ULONG]),
                           ("CM_Get_DevNode_PropertyW", [w.DWORD, POINTER(DEVPROPKEY), POINTER(w.ULONG), c_void_p, POINTER(w.ULONG), w.ULONG])):
            f = getattr(d, name)
            f.argtypes, f.restype = args, w.DWORD

    def read(self, addresses: list[int]) -> dict[int, int]:
        from ctypes import byref
        from ctypes import wintypes as w

        found: dict[int, int] = {}
        for enumerator in ("BthHFEnum", "BTHENUM", "BTHLE"):
            n = w.ULONG()
            if self.dll.CM_Get_Device_ID_List_SizeW(byref(n), enumerator, 0x101) or not 1 < n.value < 262144:
                continue
            text = ctypes.create_unicode_buffer(n.value)
            if self.dll.CM_Get_Device_ID_ListW(enumerator, text, n.value, 0x101):
                continue
            for instance in filter(None, ctypes.wstring_at(ctypes.addressof(text), n.value).split("\0")):
                address = next((a for a in addresses if f"{a:012X}" in instance.upper()), None)
                if address is None or address in found:
                    continue
                node, kind, size, value = w.DWORD(), w.ULONG(), w.ULONG(1), ctypes.c_ubyte()
                if self.dll.CM_Locate_DevNodeW(byref(node), instance, 0):
                    continue
                if not self.dll.CM_Get_DevNode_PropertyW(node, byref(self.key), byref(kind), byref(value), byref(size), 0) and kind.value & 0xFFF == 3 and value.value <= 100:
                    found[address] = value.value
        return found


class Radios:
    """Windows' side of Wi-Fi and Bluetooth, used on the links thread."""

    def __init__(self, words) -> None:
        com()
        import winrt.windows.devices.bluetooth
        import winrt.windows.devices.enumeration
        import winrt.windows.devices.wifi
        import winrt.windows.foundation.collections
        import winrt.windows.networking.connectivity
        import winrt.windows.security.credentials  # noqa: F401
        from winrt.windows.devices import radios

        self.r = radios
        self.t = words
        self._wlan: Wlan | None = None
        self._batteries = Batteries()
        self._audio: AudioLink | None = None
        self._audio_failed = False
        self._audio_thread = ThreadPoolExecutor(1, "Gubernium headset", com)
        self._devices: dict[str, object] = {}  # Windows' id -> the opened device

    @property
    def wlan(self) -> Wlan:
        if self._wlan is None:
            self._wlan = Wlan()
        return self._wlan

    def _kind(self, wifi: bool):
        return self.r.RadioKind.WI_FI if wifi else self.r.RadioKind.BLUETOOTH

    async def radios(self) -> dict:
        """{"wifi": on?, "bt": on?}; None where there is no such radio."""
        found: dict = {"wifi": None, "bt": None}
        for radio in await self.r.Radio.get_radios_async():
            for name, was in found.items():
                if radio.kind == self._kind(name == "wifi"):
                    found[name] = bool(was) or radio.state == self.r.RadioState.ON
        return found

    async def turn(self, which: str, on: bool) -> None:
        if await self.r.Radio.request_access_async() != self.r.RadioAccessStatus.ALLOWED:
            raise Refused(self.t("denied"))
        state = self.r.RadioState.ON if on else self.r.RadioState.OFF
        for radio in await self.r.Radio.get_radios_async():
            if radio.kind == self._kind(which == "wifi") and await radio.set_state_async(state) != self.r.RadioAccessStatus.ALLOWED:
                raise Refused(self.t("denied"))

    async def connection(self) -> dict:
        """What the bar shows: {"name": the Wi-Fi network, "bars": 0-4 or -1, "wired": bool}. The connection to the internet first;
        without one, a Wi-Fi network that is joined but has no internet."""
        from winrt.windows.networking.connectivity import NetworkInformation

        out = {"name": "", "bars": -1, "wired": False}
        profile = NetworkInformation.get_internet_connection_profile()
        if profile is None:  # Windows keeps a profile for every network ever joined: looked through only now
            profile = next((p for p in NetworkInformation.get_connection_profiles() if p.is_wlan_connection_profile and int(p.get_network_connectivity_level()) > 0), None)
        if profile is None:
            return out
        if profile.is_wlan_connection_profile:
            bars = profile.get_signal_bars()
            out.update(name=profile.profile_name, bars=-1 if bars is None else min(4, round(int(bars) * 4 / 5)))
        elif profile.network_adapter is not None and int(profile.network_adapter.iana_interface_type) == 6:
            out["wired"] = True  # an Ethernet cable
        return out

    def scan(self) -> None:
        self.wlan.scan()

    async def networks(self) -> list[dict]:
        return self.wlan.networks()

    async def connect_saved(self, network: dict) -> None:
        self.wlan.connect(network)

    async def connect_new(self, network: dict, password: str) -> None:
        from winrt.windows.devices.wifi import WiFiAdapter, WiFiReconnectionKind
        from winrt.windows.security.credentials import PasswordCredential

        for card in await WiFiAdapter.find_all_adapters_async():
            target = None
            for attempt in range(2):
                target = next((n for n in card.network_report.available_networks if n.ssid == network["ssid"]), None)
                if target is not None or attempt:
                    break
                await card.scan_async()
            if target is None:
                continue
            if password:
                credential = PasswordCredential()
                credential.password = password
                result = await card.connect_with_password_credential_async(target, WiFiReconnectionKind.AUTOMATIC, credential)
            else:
                result = await card.connect_async(target, WiFiReconnectionKind.AUTOMATIC)
            code = int(result.connection_status)
            if code == 1:
                return
            if not network["profile"]:  # a failed attempt leaves no profile behind
                self.wlan.forget(network["card"], network["ssid"])
            raise Refused({2: self.t("denied"), 3: self.t("wrong_password"), 4: self.t("network_gone"), 5: self.t("no_answer")}.get(
                code, self.t("check_password") if password else self.t("could_not_connect")))
        raise Refused(self.t("network_gone"))

    async def disconnect(self, network: dict) -> None:
        self.wlan.disconnect(network)

    async def forget(self, network: dict) -> None:
        if self.wlan.forget(network["card"], network["profile"]):
            raise Refused(self.t("could_not_forget"))

    # --- bluetooth ---
    async def devices(self) -> list[dict]:
        from winrt.windows.devices.bluetooth import BluetoothDevice, BluetoothLEDevice
        from winrt.windows.devices.enumeration import DeviceInformation

        found: dict[int, dict] = {}
        seen = set()
        for kind, le in ((BluetoothDevice, False), (BluetoothLEDevice, True)):
            for info in await DeviceInformation.find_all_async_aqs_filter(kind.get_device_selector_from_pairing_state(True)):
                seen.add(info.id)
                device = self._devices.get(info.id)
                if device is None:
                    try:
                        device = await kind.from_id_async(info.id)
                    except OSError:
                        device = None
                    if device is None:
                        continue
                    self._devices[info.id] = device
                address, connected = int(device.bluetooth_address), int(device.connection_status) == 1
                if address in found:  # one device seen both as classic and as LE is one row
                    found[address]["connected"] = found[address]["connected"] or connected
                    continue
                if le:
                    look = device.appearance
                    glyph, audio = le_glyph(int(look.category), int(look.sub_category)) if look is not None else GENERIC, False
                else:
                    kind_of = device.class_of_device
                    major = int(kind_of.major_class) if kind_of is not None else 0
                    glyph, audio = device_glyph(major, int(kind_of.minor_class) if kind_of is not None else 0), major == 4
                found[address] = {"address": address, "name": info.name or device.name or self.t("unnamed"), "connected": connected, "glyph": glyph, "audio": audio}
        for key in set(self._devices) - seen:
            del self._devices[key]
        battery = self._batteries.read([a for a, d in found.items() if d["connected"]]) if any(d["connected"] for d in found.values()) else {}
        ends = {}
        if audio := [(a, d["name"]) for a, d in found.items() if d["audio"] and d["connected"]]:
            try:
                ends = await self._on_audio(lambda link: link.state(audio))
            except Exception as error:  # noqa: BLE001
                if not self._audio_failed:
                    self._audio_failed = True
                    log.warning("The sound and microphone state could not be read: %s: %s", type(error).__name__, error)
        # output and mic: connected?; None: not known
        return [{**d, "battery": battery.get(a, -1), "output": ends.get(a, (None, None))[0], "mic": ends.get(a, (None, None))[1]} for a, d in found.items()]

    async def _on_audio(self, work):
        def run():
            if self._audio is None:
                self._audio = AudioLink()
            return work(self._audio)

        return await asyncio.get_running_loop().run_in_executor(self._audio_thread, run)

    async def link(self, device: dict, on: bool) -> None:
        if not await self._on_audio(lambda link: link.link(device["address"], device["name"], on)):
            raise Refused(self.t("no_command"))

    def settings(self, page: str) -> None:
        os.startfile(page)


class Links(QObject):
    """What QML sees of Wi-Fi and Bluetooth. Windows is asked on the links thread's loop."""

    changed = Signal()
    connected = Signal(str)      # this network is connected: the password box may close
    askPassword = Signal(str)    # the saved password did not work
    _do = Signal(object)

    def __init__(self, words, make=None) -> None:
        super().__init__()
        self.t = words.text
        self._make = make or (lambda: Radios(self.t))
        self.networks_, self.devices_ = Rows(NETWORK_ROLES), Rows(DEVICE_ROLES)
        empty = {"has": True, "on": False, "name": "", "busy": False, "read": False}
        self._d = {"wifi": dict(empty), "bt": dict(empty), "message": "", "location": False, "scanning": False, "networksRead": False, "devicesRead": False,
                   "bars": -1, "wired": False, "linked": 0}
        self._notes: dict = {}  # row key -> {"busy", "note", "failed"}
        self._raw_networks: list[dict] = []
        self._raw_devices: list[dict] = []
        self._open, self._page = False, ""
        self.w = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None
        self._ready = threading.Event()
        self._failed: set[str] = set()
        self._scanned = self._devices_at = 0.0
        self._stopped = False
        self._do.connect(lambda work: work())
        threading.Thread(target=self._run, daemon=True, name="Gubernium links").start()
        self._ready.wait(2)

    # --- the links thread ---
    def _run(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._main())

    def _warn(self, what: str, error: Exception) -> None:
        if what not in self._failed:
            self._failed.add(what)
            log.warning("%s could not be read: %s: %s", what, type(error).__name__, error)

    async def _main(self) -> None:
        self._wake = asyncio.Event()
        self._ready.set()
        while not self._stopped:
            self._wake.clear()
            try:
                if self.w is None:
                    self.w = self._make()
                await self._read()
            except ImportError:
                self._spread(message=self.t("missing_package"))
                self._no_radios()
            except Exception as error:  # noqa: BLE001
                self._warn("The links", error)
            try:
                await asyncio.wait_for(self._wake.wait(), 1.5 if self._open else 5.0)
            except TimeoutError:
                pass

    def _no_radios(self) -> None:
        self._do.emit(lambda: self._put({**self._d, "wifi": {**self._d["wifi"], "has": False, "read": True}, "bt": {**self._d["bt"], "has": False, "read": True}}))

    async def _read(self) -> None:
        r = await self.w.radios()
        try:
            line = await self.w.connection()
        except Exception as error:  # noqa: BLE001
            self._warn("The connection", error)
            line = {"name": "", "bars": -1, "wired": False}
        devices = None
        if r["bt"]:
            if self._page == "bt" or time.monotonic() - self._devices_at > (5 if self._open else 20):  # seldom unless the page is open
                self._devices_at = time.monotonic()
                try:
                    devices = await self.w.devices()
                except Exception as error:  # noqa: BLE001
                    self._warn("The Bluetooth devices", error)
        else:
            devices, self._devices_at = [], 0.0
        self._do.emit(lambda: self._took_radios(r, line, devices))
        if self._page != "wifi" or not r["wifi"]:
            return
        try:
            if time.monotonic() - self._scanned > 12:
                self._scanned = time.monotonic()
                self.w.scan()
                self._spread(scanning=True)
                self.loop.call_later(4, lambda: self._spread(scanning=False))
            networks = await self.w.networks()
            self._do.emit(lambda: self._took_networks(networks))
        except PermissionError:
            self._spread(location=True, networksRead=True)
            self._do.emit(lambda: self._took_networks([], True))
        except Exception as error:  # noqa: BLE001
            self._warn("The networks", error)
            self._spread(networksRead=True)

    def _spread(self, **values) -> None:
        self._do.emit(lambda: self._put({**self._d, **values}))

    # --- Qt's thread ---
    def _put(self, new: dict) -> None:
        if new != self._d:
            self._d = new
            self.changed.emit()

    def _took_radios(self, r: dict, line: dict, devices: list | None) -> None:
        if devices is not None:
            self._raw_devices = devices
        linked = [d["name"] for d in self._raw_devices if d["connected"]]
        new = {**self._d, "message": "", "devicesRead": True, "bars": line["bars"] if r["wifi"] else -1, "wired": line["wired"], "linked": len(linked)}
        for which, name in (("wifi", line["name"]), ("bt", linked[0] if len(linked) == 1 else self.t("devices_connected", n=len(linked)) if linked else "")):
            had = self._d[which]
            if had["busy"]:  # while turning on or off, an older reading does not flip the tile back
                new[which] = had
            else:
                new[which] = {"has": r[which] is not None, "on": bool(r[which]), "name": name if r[which] else "", "busy": False, "read": True}
        if not r["wifi"]:
            self._raw_networks = []
            new["networksRead"] = False
        self._put(new)
        self._lay()

    def _took_networks(self, networks: list, refused: bool = False) -> None:
        self._raw_networks = networks
        self._put({**self._d, "location": refused, "networksRead": True})
        self._lay()

    def _lay(self) -> None:
        empty = {"busy": False, "note": "", "failed": False}
        ordered = sorted(self._raw_networks, key=lambda n: (not n["connected"], not n["profile"], -(n["signal"] // 25), n["ssid"].casefold()))
        self.networks_.apply([{"key": n["ssid"], "strength": strength(n["signal"]), "locked": n["secure"], "connected": n["connected"], "saved": bool(n["profile"]),
                               "enterprise": n["enterprise"], "least": 1 if n["wep"] else 8, **empty, **self._notes.get(n["ssid"], {})} for n in ordered])
        ordered = sorted(self._raw_devices, key=lambda d: (not d["connected"], not d["audio"], d["name"].casefold()))
        self.devices_.apply([{"key": f"{d['address']:012X}", "name": d["name"], "glyph": d["glyph"], "connected": d["connected"], "audio": d["audio"],
                              "output": bool(d["output"]), "mic": bool(d["mic"]), "unknown": d["output"] is None, "battery": d["battery"],
                              **empty, **self._notes.get(f"{d['address']:012X}", {})} for d in ordered])

    def _note(self, key: str, note: str = "", busy: bool = False, failed: bool = False) -> None:
        def work() -> None:
            if note or busy:
                self._notes[key] = {"note": note, "busy": busy, "failed": failed}
            else:
                self._notes.pop(key, None)
            self._lay()

        self._do.emit(work)

    def _send(self, key: str, note: str, work) -> None:
        """Does a row's work on the loop; while it runs, and when it fails, says so under the row."""
        if self.w is None or self._notes.get(key, {}).get("busy"):
            return
        self._notes[key] = {"note": note, "busy": True, "failed": False}
        self._lay()

        async def run() -> None:
            said = ""
            try:
                await work()
            except Refused as refused:
                said = str(refused)
            except Exception as error:  # noqa: BLE001
                said = self.t("try_again")
                log.warning("A link did not work: %s: %s", type(error).__name__, error)
            self._devices_at = 0.0  # the devices may have changed: read them now, not in a few seconds
            try:
                await self._read()  # the list first, so the row does not flick back to how it was
            except Exception as error:  # noqa: BLE001
                self._warn("The links", error)
            self._note(key, said, failed=bool(said))
            if said:
                self.loop.call_later(6, lambda: self._do.emit(lambda: self._unsay(key, said)))

        asyncio.run_coroutine_threadsafe(run(), self.loop)

    def _unsay(self, key: str, text: str) -> None:
        if self._notes.get(key, {}).get("note") == text:
            self._notes.pop(key)
            self._lay()

    async def _until(self, done, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            await asyncio.sleep(0.4)
            if await done():
                return True
        return False

    def _poke(self) -> None:
        if self.loop is not None and self._wake is not None:
            self.loop.call_soon_threadsafe(self._wake.set)

    # --- for QML ---
    state = Property("QVariantMap", lambda self: self._d, notify=changed)
    networks = Property(QObject, lambda self: self.networks_, constant=True)
    devices = Property(QObject, lambda self: self.devices_, constant=True)

    def set_open(self, on: bool) -> None:
        self._open = on
        if not on:
            self._page = ""
        self._poke()

    @Slot(str)
    def page(self, name: str) -> None:
        self._page = name
        self._scanned = 0.0
        self._poke()

    @Slot()
    def scan(self) -> None:
        self.page(self._page)

    @Slot(str, bool)
    def turn(self, which: str, on: bool) -> None:
        had = self._d[which]
        if self.w is None or not had["has"] or had["busy"]:
            return
        self._put({**self._d, which: {**had, "on": on, "name": "", "busy": True}})

        async def run() -> None:
            said = ""
            try:
                await self.w.turn(which, on)

                async def done() -> bool:
                    return bool((await self.w.radios())[which]) == on

                if not await self._until(done, 6):
                    said = self.t("did_not_change")
            except Exception as error:  # noqa: BLE001
                said = str(error) if isinstance(error, Refused) else self.t("could_not_turn_on" if on else "could_not_turn_off")
                log.warning("%s could not be turned %s: %s: %s", which, "on" if on else "off", type(error).__name__, error)
            self._do.emit(lambda: self._put({**self._d, which: {**self._d[which], "busy": False, "name": said, "on": on != bool(said)}}))
            if said:
                await asyncio.sleep(3)
            self._scanned = 0.0
            self._wake.set()

        asyncio.run_coroutine_threadsafe(run(), self.loop)

    def _network(self, ssid: str) -> dict | None:
        return next((n for n in self._raw_networks if n["ssid"] == ssid), None)

    @Slot(str, str)
    def connect(self, ssid: str, password: str) -> None:
        network = self._network(ssid)
        if network is None:
            return

        async def run() -> None:
            if network["profile"] and not password:
                await self.w.connect_saved(network)
            else:
                await self.w.connect_new(network, password)

            async def done() -> bool:
                return any(n["ssid"] == ssid and n["connected"] for n in await self.w.networks())

            if not await self._until(done, 14):
                if network["secure"] and not network["enterprise"]:
                    self.askPassword.emit(ssid)
                raise Refused(self.t("could_not_connect"))
            self.connected.emit(ssid)

        self._send(ssid, self.t("connecting"), run)

    @Slot(str)
    def disconnect(self, ssid: str) -> None:
        if network := self._network(ssid):
            self._send(ssid, self.t("disconnecting"), lambda: self.w.disconnect(network))

    @Slot(str)
    def forget(self, ssid: str) -> None:
        if network := self._network(ssid):
            self._send(ssid, self.t("forgetting"), lambda: self.w.forget(network))

    @staticmethod
    def _in_use(d: dict) -> bool:
        """Is a sound device really in use? A headset whose radio alone is connected does not count."""
        return d["connected"] and (d["output"] is None or d["output"] or d["mic"])

    @Slot(str)
    def device(self, key: str) -> None:
        """Connects or separates a sound device; the others connect by themselves."""
        d = next((x for x in self._raw_devices if f"{x['address']:012X}" == key), None)
        if d is None:
            return
        if not d["audio"]:
            text = self.t("turn_off_to_separate" if d["connected"] else "turns_on_itself")
            self._notes[key] = {"note": text, "busy": False, "failed": False}
            self._lay()
            self.loop.call_soon_threadsafe(self.loop.call_later, 4, lambda: self._do.emit(lambda: self._unsay(key, text)))
            return
        on = not self._in_use(d)

        async def run() -> None:
            await self.w.link(d, on)

            async def done() -> bool:
                return any(x["address"] == d["address"] and self._in_use(x) == on for x in await self.w.devices())

            if not await self._until(done, 12):
                raise Refused(self.t("device_did_not_connect" if on else "could_not_separate"))

        self._send(key, self.t("connecting") if on else self.t("separating"), run)

    @Slot(str)
    def settings(self, which: str) -> None:
        page = {"wifi": "ms-settings:network-wifi", "bt": "ms-settings:bluetooth", "location": "ms-settings:privacy-location"}[which]
        if self.w is not None:
            self.w.settings(page)

    def stop(self) -> None:
        self._stopped = True
        self._poke()
