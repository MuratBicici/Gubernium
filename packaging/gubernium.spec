# pyinstaller packaging/gubernium.spec   ->   dist/Gubernium
from pathlib import Path

import iumkit
import gubernium

engine, module = Path(iumkit.__file__).parent, Path(gubernium.__file__).parent
here = Path(SPECPATH)

a = Analysis(
    [str(here / "run.py")],
    datas=[(str(module / "qml"), "gubernium/qml"), (str(module / "lang"), "gubernium/lang"), (str(module / "module.json"), "gubernium"),
           (str(module / "icon.png"), "gubernium"), (str(engine / "qml"), "iumkit/qml"), (str(engine / "lang"), "iumkit/lang"),
           (str(here.parent / "LICENSE"), "."), (str(here.parent / "THIRD_PARTY.md"), ".")],
    hiddenimports=["PySide6.QtQuick", "PySide6.QtQml", "comtypes", "comtypes.client", "winrt.windows.devices.radios", "winrt.windows.devices.wifi", "winrt.windows.devices.bluetooth", "winrt.windows.devices.enumeration", "winrt.windows.networking.connectivity", "winrt.windows.security.credentials", "winrt.windows.media.control", "winrt.windows.media", "winrt.windows.storage.streams", "winrt.windows.foundation", "winrt.windows.foundation.collections"],
    excludes=["tkinter", "PySide6.QtTest", "PySide6.QtSql", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtUiTools"],
)
# Parts of Qt that the window never loads
unused = ("QtQuick/VirtualKeyboard", "QtQuick3D", "QtTest", "QtQuick/LocalStorage", "QtQuick/Particles", "VirtualKeyboard", "Qt6Designer", "libQt6Designer", "/translations/")
keep = lambda entry: not any(part in entry[0].replace("\\", "/") for part in unused)
a.binaries = [e for e in a.binaries if keep(e)]
a.datas = [e for e in a.datas if keep(e)]

exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Gubernium", console=False, upx=False, icon=str(here / "gubernium.ico"))
COLLECT(exe, a.binaries, a.datas, name="Gubernium", upx=False)
