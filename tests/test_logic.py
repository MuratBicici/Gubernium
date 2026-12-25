"""Gubernium's logic with a made-up Windows: nothing real is read or changed."""

import time

from fake import Bars, FakeMachine, FakeMedia, FakeRadios, Words

from gubernium.links import HEADPHONES, KEYBOARD, MOUSE, PHONE, SPEAKER, Links, device_glyph, strength
from gubernium.main import place
from gubernium.media import Media
from gubernium.music import Level, Music
from gubernium.panel import Panel


def events(qt, seconds: float, until=None) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qt.processEvents()
        if until is not None and until():
            return
        time.sleep(0.01)


def test_signal_bars_and_device_icons():
    assert [strength(s) for s in (0, 12, 13, 40, 63, 88, 100)] == [0, 0, 1, 2, 3, 4, 4]
    assert device_glyph(4, 1) == HEADPHONES and device_glyph(4, 5) == SPEAKER
    assert device_glyph(5, 0x10) == KEYBOARD and device_glyph(5, 0x20) == MOUSE
    assert device_glyph(2, 0) == PHONE


def test_the_panel_sits_at_the_right_edge(qt):
    from PySide6.QtCore import QRect

    area, _ = place(QRect(0, 36, 1707, 1031))
    assert (area.x(), area.y(), area.width(), area.height()) == (1707 - 440, 36, 440, 1031)


def test_the_panel_goes_to_the_side_of_its_gear(qt):
    from PySide6.QtCore import QRect

    screen = QRect(1707, 36, 1707, 1031)  # a second screen, to the right of the first
    sides = {x: place(screen, QRect(1707 + x, 4, 28, 28)) for x in (60, 800, 850, 1500)}
    assert {x: more["fromLeft"] for x, (_, more) in sides.items()} == {60: True, 800: True, 850: False, 1500: False}
    assert sides[60][0] == QRect(1707, 36, 440, 1031) and sides[1500][0] == QRect(3414 - 440, 36, 440, 1031)
    assert place(screen)[1] == {"fromLeft": False}  # by the shortcut


def test_the_level_swells_fast_and_falls_slowly():
    level = Level()
    for peak in (0.2, 0.8) * 50:  # it learns how loud this song is
        level.of(peak)
    assert level.of(0.0) == 0.0  # silence is silence
    assert level.of(0.8) == 1.0 and 0.0 < level.of(0.5) < 1.0


def test_the_panel_reads_and_writes_only_while_open(qt):
    machine, bars, powered = FakeMachine(), Bars(shown=False), []
    panel = Panel(make=lambda: machine, taskbar=(bars.read, bars.write), power=powered.append)
    try:
        events(qt, 0.6)
        assert panel.state["volume"] == -1  # closed: nothing read
        panel.set_open(True)
        events(qt, 3, until=lambda: panel.state["volume"] == 38 and panel.state["memory"] > 0)
        assert panel.state["dark"] is True and panel.state["memory"] == 45.0 and len(panel.state["history"]) == 40
        panel.set("volume", 55)
        panel.flip("quiet")
        panel.flip("micMuted")
        panel.set("taskbar", True)
        events(qt, 2, until=lambda: len(machine.done) >= 3)
        assert ("sound", False, 55) in machine.done and ("quiet", True) in machine.done and ("mute", True, True) in machine.done
        assert bars.done == [True]
        panel.later("lock")
        panel.later("keyboard")
        events(qt, 1.0, until=lambda: powered and ("keyboard",) in machine.done)
        assert powered == ["lock"] and ("keyboard",) in machine.done
        panel.set_open(False)
        events(qt, 0.5)
        before = machine.turn
        events(qt, 1.5)
        assert machine.turn == before  # no more readings while closed
    finally:
        panel.stop()


def test_the_links(qt):
    radios = FakeRadios()
    links = Links(Words(), make=lambda: radios)
    try:
        links.set_open(True)
        links.page("wifi")
        events(qt, 3, until=lambda: links.networks.rowCount() == 5 and links.devices.rowCount() == 3)
        s = links.state
        assert s["wifi"]["on"] and s["wifi"]["name"] == "Home_5G" and s["bars"] == 3 and s["linked"] == 2
        assert [links.networks.rows[i]["key"] for i in range(5)][:2] == ["Home_5G", "Home"]  # connected, then saved
        assert links.devices.rows[0]["name"] == "Buds Pro" and links.devices.rows[0]["battery"] == 80
        links.connect("Neighbour", "wrong")
        events(qt, 3, until=lambda: any(r["key"] == "Neighbour" and r["failed"] for r in links.networks.rows))
        row = next(r for r in links.networks.rows if r["key"] == "Neighbour")
        assert row["failed"] and row["note"] == "Wrong password"
        links.connect("Neighbour", "rightpass")
        events(qt, 4, until=lambda: links.state["wifi"]["name"] == "Neighbour")
        assert links.state["wifi"]["name"] == "Neighbour"
        links.forget("Home")
        events(qt, 3, until=lambda: not next(r for r in links.networks.rows if r["key"] == "Home")["saved"])
        assert ("forget", "Home") in radios.done
        living = next(r["key"] for r in links.devices.rows if r["name"] == "Living room")
        links.device(living)
        events(qt, 4, until=lambda: next(r for r in links.devices.rows if r["name"] == "Living room")["connected"])
        assert ("link", "Living room", True) in radios.done and links.state["linked"] == 3
        mouse = next(r["key"] for r in links.devices.rows if r["name"] == "Mouse")
        links.device(mouse)  # not a sound device: it only says how to separate it
        events(qt, 0.3)
        assert next(r for r in links.devices.rows if r["name"] == "Mouse")["note"] == "turn_off_to_separate"
        links.turn("bt", False)
        events(qt, 4, until=lambda: not links.state["bt"]["on"] and not links.state["bt"]["busy"])
        assert ("turn", "bt", False) in radios.done and links.state["linked"] == 0
        links.settings("wifi")
        assert ("settings", "ms-settings:network-wifi") in radios.done
    finally:
        links.stop()


def test_music_keeps_the_cover_and_steers(qt, tmp_path):
    music = Music(tmp_path, media=FakeMedia, meter=lambda: 0.4)
    try:
        music.media.state["cover"] = b"\x89PNG fake"
        music.watch(True)
        events(qt, 1, until=lambda: music.state.get("title") == "Song")
        assert music.state["coverUrl"].startswith("file:") and len(list((tmp_path / "covers").glob("cover-*"))) == 1
        levels = []
        music.pulse.connect(levels.append)
        events(qt, 0.5)
        assert levels and max(levels) > 0  # the halos move only while it plays and the panel is open
        music.toggle()
        music.next()
        music.seek(30.0)
        assert [d[0] for d in music.media.done] == ["toggle", "next", "seek"]
        music.watch(False)
        events(qt, 0.3)
        levels.clear()
        events(qt, 0.4)
        assert not levels
    finally:
        music.stop()


def test_stopping_the_media_thread_is_not_an_error(monkeypatch, caplog):
    async def forever(self):
        await self._wake.wait()

    monkeypatch.setattr(Media, "_run", forever)
    media = Media(lambda state: None)
    media.start()
    deadline = time.monotonic() + 5
    while not (media.loop and media.loop.is_running()) and time.monotonic() < deadline:
        time.sleep(0.01)
    media.stop()
    media.join(5)
    assert not media.is_alive() and not caplog.records
