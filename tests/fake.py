"""A made-up Windows: the tests read and change nothing real."""

import asyncio


class FakeMachine:
    def __init__(self):
        self.v = {"volume": 38, "volumeMuted": False, "mic": 70, "micMuted": False, "brightness": 60, "quiet": False, "dark": True}
        self.done = []
        self.turn = 0

    def sound(self, mic):
        return (self.v["mic"], self.v["micMuted"]) if mic else (self.v["volume"], self.v["volumeMuted"])

    def set_sound(self, mic, percent):
        self.done.append(("sound", mic, percent))
        self.v["mic" if mic else "volume"] = percent

    def set_mute(self, mic, on):
        self.done.append(("mute", mic, on))
        self.v["micMuted" if mic else "volumeMuted"] = on

    def brightness(self):
        return self.v["brightness"]

    def set_brightness(self, percent):
        self.done.append(("brightness", percent))
        self.v["brightness"] = percent

    def quiet(self):
        return self.v["quiet"]

    def set_quiet(self, on):
        self.done.append(("quiet", on))
        self.v["quiet"] = on

    def dark(self):
        return self.v["dark"]

    def set_dark(self, on):
        self.done.append(("dark", on))
        self.v["dark"] = on

    def keyboard(self):
        self.done.append(("keyboard",))

    def cpu(self):
        self.turn += 1
        return [4, 9, 6, 18, 32, 24, 12, 8][self.turn % 8]

    def memory(self):
        return 45.0, 14.3, 31.4


class FakeRadios:
    def __init__(self):
        self.on = {"wifi": True, "bt": True}
        self.done = []

        def net(ssid, signal, **more):
            return {"ssid": ssid, "signal": signal, "secure": True, "enterprise": False, "wep": False, "connected": False, "profile": "", "card": None, **more}

        def dev(address, name, glyph, **more):
            return {"address": address, "name": name, "glyph": glyph, "connected": False, "audio": False, "output": None, "mic": None, "battery": -1, **more}

        self.nets = [net("Home_5G", 92, connected=True, profile="Home_5G"), net("Home", 80, profile="Home"), net("eduroam", 55, enterprise=True),
                     net("Cafe Guest", 30, secure=False), net("Neighbour", 12)]
        self.devs = [dev(0xA1, "Buds Pro", "\ue7f6", audio=True, connected=True, output=True, mic=False, battery=80), dev(0xA2, "Living room", "\ue7f5", audio=True),
                     dev(0xA3, "Mouse", "\ue962", connected=True, battery=45)]

    async def radios(self):
        return dict(self.on)

    async def turn(self, which, on):
        self.done.append(("turn", which, on))
        self.on[which] = on

    async def connection(self):
        joined = next((n["ssid"] for n in self.nets if n["connected"]), "") if self.on["wifi"] else ""
        return {"name": joined, "bars": 3 if joined else -1, "wired": False}

    def scan(self):
        self.done.append(("scan",))

    async def networks(self):
        return [dict(n) for n in self.nets]

    def _join(self, ssid):
        for n in self.nets:
            n["connected"] = n["ssid"] == ssid

    async def connect_saved(self, network):
        self.done.append(("connect", network["ssid"]))
        self._join(network["ssid"])

    async def connect_new(self, network, password):
        from gubernium.links import Refused

        self.done.append(("connect new", network["ssid"], bool(password)))
        if network["secure"] and password != "rightpass":
            raise Refused("Wrong password")
        self._join(network["ssid"])
        next(n for n in self.nets if n["ssid"] == network["ssid"])["profile"] = network["ssid"]

    async def disconnect(self, network):
        self.done.append(("disconnect", network["ssid"]))
        self._join("")

    async def forget(self, network):
        self.done.append(("forget", network["ssid"]))
        next(n for n in self.nets if n["ssid"] == network["ssid"]).update(profile="", connected=False)

    async def devices(self):
        return [dict(d) for d in self.devs]

    async def link(self, device, on):
        self.done.append(("link", device["name"], on))
        await asyncio.sleep(0.05)
        next(d for d in self.devs if d["address"] == device["address"]).update(connected=on, output=on or None, mic=False if on else None)

    def settings(self, page):
        self.done.append(("settings", page))


class FakeMedia:
    """Says a song plays; remembers the buttons."""

    def __init__(self, publish):
        self.publish = publish
        self.done = []
        self.state = {"title": "Song", "artist": "Artist", "playing": True, "length": 214.0, "position": 82.0, "stamp": 0.0, "cover": b"", "coverKey": "k",
                      "app": "a#1", "apps": [], "canPrevious": True, "canNext": True, "canSeek": True}

    def start(self):
        pass

    def watch(self, fast):
        if fast:
            self.publish(dict(self.state))

    def command(self, what, value=0.0):
        self.done.append((what, value))
        if what == "toggle":
            self.state["playing"] = not self.state["playing"]
        self.publish({**self.state, "cover": None})

    def stop(self):
        pass


class Words:
    def text(self, key, **values):
        return key.format(**values) if values else key


class Bars:
    """Windows' taskbar, made up: (read, write)."""

    def __init__(self, shown=True):
        self.shown, self.done = shown, []

    def read(self):
        return self.shown

    def write(self, shown):
        self.done.append(shown)
        self.shown = shown
