"""Gubernium's panel and bar button inside a host, on Qt's offscreen platform, with a made-up Windows: nothing real is read or changed."""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

from iumkit.manifest import Manifest

from gubernium.main import HERE

SCRIPT = """
    import json, sys, time
    from pathlib import Path
    import iumkit
    import iumkit.outside
    from PySide6.QtCore import Property, QObject, QPointF, Qt, QUrl, qInstallMessageHandler
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlContext, QQmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest
    app = QGuiApplication([])
    warnings = []
    qInstallMessageHandler(lambda kind, where, text: warnings.append(text))
    sys.path.insert(0, sys.argv[1])
    iumkit.outside.OutsideClicks.start = lambda self: None  # it reads the real mouse: a click on the real screen would close this window
    from fake import Bars, FakeMachine, FakeMedia, FakeRadios
    from iumkit.theme import Theme
    from gubernium.main import HERE, Gubernium

    class Vitalium:
        def __init__(self): self.done = []
        def handle(self, command): self.done.append(command)

    vitalium = Vitalium()

    class Host:
        theme = Theme()
        def neighbour(self, module_id):
            return vitalium if module_id == "vitalium" else None

    class Bar(QObject):
        height = Property(int, lambda self: 28, constant=True)

    def events(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)

    def tree(item):
        yield item
        for child in item.childItems():
            yield from tree(child)

    def named(root, name):
        return next(i for i in tree(root) if i.objectName() == name)

    def click(window, item, x=None, y=None, button=Qt.MouseButton.LeftButton):
        point = item.mapToScene(QPointF(item.width() / 2 if x is None else x, item.height() / 2 if y is None else y)).toPoint()
        QTest.mouseClick(window, button, Qt.KeyboardModifier.NoModifier, point)
        events(0.3)

    machine, radios, bars, powered = FakeMachine(), FakeRadios(), Bars(shown=False), []
    module = Gubernium(app, host=Host(), machine=lambda: machine, radios=lambda: radios, media=FakeMedia, meter=lambda: 0.5,
                       taskbar=(bars.read, bars.write), power=powered.append)
    module.settings.set("language", "tr")
    events(0.4)
"""


def run(tmp_path, body: str, tall: int = 1060) -> dict:
    script = tmp_path / "offscreen.py"
    script.write_text(textwrap.dedent(SCRIPT) + textwrap.dedent(body), encoding="utf-8")
    # as tall as a usual screen: on a shorter one the player has no room and hides
    (tmp_path / "screen.json").write_text('{"screens": [{"name": "one", "x": 0, "y": 0, "width": 1700, "height": 1060, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}'.replace("1060", str(tall)))
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen:configfile=screen.json", "QT_QPA_FONTDIR": "C:/Windows/Fonts", "IUM_HOME": str(tmp_path / "ium"), "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, str(script), str(Path(__file__).parent), *sys.argv[1:2] * 0], cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert result.pop("warnings") == [], done.stdout
    return result


def test_manifest_brings_the_button_between_the_rings_and_the_speaker():
    manifest = Manifest.load(HERE / "module.json")
    assert [(p.id, p.capsule, p.order) for p in manifest.bar] == [("links", "right", 22)]
    assert all((HERE / p.qml).is_file() for p in manifest.bar)


def test_the_panel(tmp_path):
    result = run(tmp_path, """
        module.handle("show")
        events(1.6)
        root = module.window.root()
        window = root.window()
        result = {"title": named(root, "songTitle").property("text"), "taskbar tile": named(root, "tile taskbar").property("status")}
        click(window, named(named(root, "tile quiet"), "tileArea"))
        click(window, named(named(root, "tile taskbar"), "tileArea"))
        volume = named(root, "fill volume")
        click(window, named(volume, "fillArea"), volume.width() * 0.75)
        click(window, named(volume, "fillArea"), 20)
        click(window, named(root, "playButton"))
        click(window, named(root, "box cpu"))
        events(1.0)
        result["machine"] = machine.done
        result["bars"] = bars.done
        result["taskbar tile after"] = named(root, "tile taskbar").property("status")
        result["taskbar setting"] = module.settings.get("taskbar")
        result["media"] = module.music.media.done
        result["vitalium"] = vitalium.done
        result["active after the box"] = root.property("active")
        module.handle("show")
        events(1.4)
        click(window, named(named(root, "tile wifi"), "tileArea"), button=Qt.MouseButton.RightButton)
        events(1.5)
        result["networks"] = [i.objectName() for i in tree(root) if i.objectName().startswith("line ")]
        click(window, named(root, "line Home"))
        events(1.2)
        click(window, named(root, "line Neighbour"))
        password = named(named(root, "line Neighbour").parentItem(), "password")  # every network's row has one
        password.setProperty("text", "rightpass")
        click(window, next(i for i in tree(root) if i.objectName() == "button Bağlan" and i.isVisible()))
        events(1.5)
        result["radios"] = radios.done
        click(window, named(root, "linksBack"))
        events(0.5)
        result["page after back"] = root.property("page")
        click(window, named(root, "power lock"))
        events(0.8)
        result["powered"] = powered
        module.handle("settings")
        events(1.0)
        result["settings"] = named(root, "backButton").isVisible()
        root.dismiss()
        events(0.6)
        result["reading after"] = module.panel._open
        result["warnings"] = [w for w in warnings if "qml" in w.lower()]
        module.stop()
        result["bars after stop"] = bars.done
        print(json.dumps(result, ensure_ascii=False))
    """)
    assert result["title"] == "Song"
    assert result["taskbar tile"] == "Açık"  # a mode: the made-up taskbar is not showing, but nobody has closed it
    assert ["quiet", True] in result["machine"]
    assert result["bars"][:1] == [False] and result["taskbar tile after"] == "Kapalı" and result["taskbar setting"] == "closed"
    volume = [d for d in result["machine"] if d[0] == "sound" and d[1] is False]
    assert volume and 65 <= volume[-1][2] <= 80
    assert ["mute", False, True] in result["machine"]
    assert result["media"][0][0] == "toggle"
    assert result["vitalium"] == ["show"] and result["active after the box"] is False
    assert result["networks"][:2] == ["line Home_5G", "line Home"]
    assert ["connect", "Home"] in result["radios"] and ["connect new", "Neighbour", True] in result["radios"]
    assert result["page after back"] == ""
    assert result["powered"] == ["lock"]
    assert result["settings"]
    assert result["reading after"] is False
    assert result["bars after stop"] == [False, True]  # given back when Gubernium closes


def test_a_short_screen_scrolls_and_nothing_lies_over_the_power_buttons(tmp_path):
    result = run(tmp_path, """
        module.handle("show")
        events(1.6)
        root = module.window.root()
        window = root.window()
        upper, power, memory = named(root, "upper"), named(root, "power lock"), named(root, "box memory")
        def edge(item, y): return item.mapToScene(QPointF(0, y)).y()
        result = {"room": edge(power, 0) - edge(upper, upper.height()), "hidden at first": edge(memory, memory.height()) - edge(upper, upper.height())}
        upper.setProperty("contentY", upper.property("contentHeight") - upper.height())
        events(0.3)
        result["reached"] = edge(upper, upper.height()) - edge(memory, memory.height())
        click(window, named(root, "box memory"))
        events(0.3)
        result["vitalium"] = vitalium.done
        result["warnings"] = [w for w in warnings if "qml" in w.lower()]
        module.stop()
        print(json.dumps(result))
    """, tall=650)
    assert result["room"] >= 12
    assert result["hidden at first"] > 0 and 0 <= result["reached"] < 2
    assert result["vitalium"] == ["show"]


def test_the_bar_button(tmp_path):
    result = run(tmp_path, """
        opened = []
        module.open_at = lambda command, anchor: opened.append(command)
        events(0.8)
        engine = QQmlEngine()
        engine.addImportPath(str(Path(iumkit.__file__).parent / "qml"))
        context = QQmlContext(engine.rootContext())
        for name, value in {**module.piece_context(), "bar": Bar()}.items():
            context.setContextProperty(name, value)
        window = QQuickWindow()
        window.resize(200, 36)
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(HERE / module.manifest.bar[0].qml)))
        button = component.create(context)
        if button is None:
            raise SystemExit(component.errorString())
        button.setParentItem(window.contentItem())
        window.show()
        from PySide6.QtCore import QPoint
        events(0.3)  # the pointer starts on it
        QTest.mouseMove(window, QPoint(150, 30))
        events(0.5)
        gear = named(button, "gear")
        middle = lambda item: item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        a, b = middle(button), middle(gear)
        result = {"name": gear.property("name"), "painted": gear.property("painted"), "off": [abs(a.x() - b.x()), abs(a.y() - b.y())], "ink": [gear.property("color").name()]}
        QTest.mouseMove(window, a.toPoint())
        events(0.08)
        turning = gear.rotation()
        events(0.5)
        result["turn"] = [turning, gear.rotation()]
        result["ink"].append(gear.property("color").name())
        QTest.mouseMove(window, QPoint(150, 30))
        events(0.5)
        result["width"] = [button.width()]
        radios.on["wifi"] = False
        module.links._poke()
        events(1.0)
        result["width"].append(button.width())
        click(window, button)
        result["opened"] = opened
        result["warnings"] = [w for w in warnings if "qml" in w.lower()]
        module.stop()
        print(json.dumps(result, ensure_ascii=False))
    """)
    assert (result["name"], result["painted"]) == ("settings", True)  # the engine's gear, as in the windows
    assert max(result["off"]) < 0.01 and result["ink"][0] != result["ink"][1]
    assert -45 < result["turn"][0] < 0 and result["turn"][1] == 0  # by one tooth, and at rest on whole pixels
    assert result["width"] == [28, 28]  # whatever Wi-Fi does
    assert result["opened"] == ["show"]


def test_a_closed_taskbar_is_closed_at_the_start_and_kept_closed(tmp_path):
    folder = tmp_path / "ium" / "gubernium"
    folder.mkdir(parents=True)
    (folder / "settings.json").write_text(json.dumps({"taskbar": "closed", "welcomed": True}), encoding="utf-8")
    result = run(tmp_path, """
        bars2 = Bars(shown=True)
        other = Gubernium(app, host=Host(), machine=lambda: machine, radios=lambda: radios, media=FakeMedia, meter=lambda: 0.5,
                          taskbar=(bars2.read, bars2.write), power=powered.append)
        result = {"start": list(bars2.done)}
        bars2.shown = True  # Explorer brings it back
        events(1.2)
        result["kept"] = list(bars2.done)
        other.stop()
        result["stop"] = list(bars2.done)
        result["warnings"] = []
        module.stop()
        print(json.dumps(result))
    """)
    assert result["start"] == [False]
    assert result["kept"] == [False, False]
    assert result["stop"] == [False, False, True]


def test_the_panel_and_its_pages_come_from_the_side_of_the_gear(tmp_path):
    result = run(tmp_path, """
        from PySide6.QtCore import QRect
        def watched(what, seconds):
            seen, end = [], time.monotonic() + seconds
            while time.monotonic() < end:
                app.processEvents(); seen.append(what()); time.sleep(0.004)
            return seen
        def look(anchor):
            module.open_at("show", anchor) if anchor else module.handle("show")
            root = module.window.root(); window = root.window()
            card, first, page = named(root, "card"), named(root, "box cpu"), named(root, "settingsPage")
            home = lambda: first.mapToItem(card, QPointF(0, 0)).x()
            coming = watched(lambda: (card.x(), home()), 1.4)
            rest = [window.x(), window.width(), card.x(), card.width(), home()]
            root.setProperty("panel", "settings")
            sliding = watched(lambda: (page.x(), home()), 0.8)
            root.dismiss(); going = watched(lambda: card.x(), 0.2); events(0.6)
            return {"rest": rest, "card": coming[0][0] - rest[2], "box": max((h - rest[4] for _, h in coming), key=abs), "page": sliding[0][0] - 15, "page rest": sliding[-1][0], "home": sliding[-1][1] - rest[4], "going": going[-1] - rest[2]}
        result = {"left": look(QRect(60, 4, 28, 28)), "right": look(QRect(1500, 4, 28, 28)), "shortcut": look(None)}
        result["warnings"] = [w for w in warnings if "qml" in w.lower()]
        module.stop()
        print(json.dumps(result))
    """)
    left, right = result["left"], result["right"]
    assert result["shortcut"]["rest"] == right["rest"] == [1700 - 440, 440, 26, 404, right["rest"][4]]
    assert left["rest"] == [0, 440, 10, 404, right["rest"][4]]  # the same panel, 10 px from its own edge
    for name in ("card", "box", "page", "going"):
        assert left[name] < -20 and right[name] > 20, (name, left, right)
    assert left["page rest"] == right["page rest"] == 15 and left["home"] == -right["home"] == 90
