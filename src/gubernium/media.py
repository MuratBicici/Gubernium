"""What Windows says is playing (the media sessions of Spotify, browsers, players) and the buttons that steer it.

The same reading as Melodium's (melodium/media.py), kept here so that Gubernium works on its own. Windows' session manager
(GlobalSystemMediaTransportControlsSessionManager) is asked on a thread of its own with an asyncio loop: every half second
while the panel is open, not at all while it is closed. Qt is not used on that thread: the cover comes back as bytes.
"""

import asyncio
import logging
import threading
import time

log = logging.getLogger("gubernium")
PLAYING = 4  # GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING
NAMES = {"308046b0af4a39cb": "Firefox", "msedge": "Edge", "chrome": "Chrome", "brave": "Brave", "opera": "Opera", "spotify": "Spotify",
         "vlc": "VLC", "zunemusic": "Media Player", "discord": "Discord", "applemusicwin11": "Apple Music"}
GENERIC = {"desktop", "app", "application", "client", "main", "electron", "windows", "win32", "exe"}


def app_name(source: str) -> str:
    """A readable name from Windows' app id: 'SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify' -> 'Spotify'."""
    package, _, entry = source.partition("!")
    name = entry if entry and entry.lower() not in ("app", "main") else package.split("_")[0]
    name = name.replace("/", "\\").split("\\")[-1]
    if name.lower().endswith(".exe"):
        name = name[:-4]
    parts = [p for p in name.split(".") if p]
    while len(parts) > 1 and parts[-1].lower() in GENERIC:  # com.example.desktop -> Example
        parts.pop()
    name = parts[-1] if parts else source
    return NAMES.get(name.lower(), name[:1].upper() + name[1:]) or "?"


class Media(threading.Thread):
    """publish(state) on this thread with a dict: title, artist, playing, length, position, stamp, cover (bytes, only when it
    changes, else None), coverKey, app, apps, canPrevious, canNext, canSeek. An empty dict: nothing is playing."""

    def __init__(self, publish) -> None:
        super().__init__(daemon=True, name="Gubernium media")
        self.publish = publish
        self.loop: asyncio.AbstractEventLoop | None = None
        self.fast = False
        self.manager = None
        self.chosen = ""        # the app the user picked; empty: the one Windows puts first
        self._cover_key = None
        self._wake: asyncio.Event | None = None
        self._task: asyncio.Task | None = None

    def run(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self._wake = asyncio.Event()
        self._task = self.loop.create_task(self._run())
        try:
            self.loop.run_until_complete(self._task)
        except asyncio.CancelledError:
            pass  # stop()
        except ImportError as error:
            log.error("A media package is missing: %s", error)
        except Exception:
            log.exception("What is playing cannot be read")

    def watch(self, fast: bool) -> None:
        """Fast while the window is open; at once either way."""
        self.fast = fast
        self.refresh()

    def refresh(self) -> None:
        if self.loop and self._wake and self.loop.is_running():
            self.loop.call_soon_threadsafe(self._wake.set)

    def stop(self) -> None:
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self._task.cancel)

    async def _run(self) -> None:
        import winrt.windows.foundation
        import winrt.windows.foundation.collections
        import winrt.windows.media  # noqa: F401
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

        failed = ""
        while True:
            try:
                if self.manager is None:  # right after the sign-in Windows may not have it yet
                    self.manager = await Manager.request_async()
                self.publish(await self._read())
                failed = ""
            except Exception as error:  # noqa: BLE001  (a session that went away while being read)
                if str(error) != failed:
                    failed = str(error)
                    log.debug("Reading what plays skipped: %s", error)
            try:
                await asyncio.wait_for(self._wake.wait(), 0.5 if self.fast else None)  # closed: nothing is read until the panel opens
            except TimeoutError:
                pass
            self._wake.clear()

    def _sessions(self):
        """(the session shown, its id, [(id, session)]). Two sessions of one app get #1, #2."""
        found, count = [], {}
        for session in self.manager.get_sessions():
            source = session.source_app_user_model_id
            count[source] = count.get(source, 0) + 1
            found.append((f"{source}#{count[source]}", session))
        for key, session in found:
            if key == self.chosen:
                return session, key, found
        self.chosen = ""
        current = self.manager.get_current_session()
        if current is None:
            return (found[0][1], found[0][0], found) if found else (None, "", found)
        return current, f"{current.source_app_user_model_id}#1", found

    async def _read(self) -> dict:
        session, key, found = self._sessions()
        if session is None:
            self._cover_key = None
            return {}
        info = await session.try_get_media_properties_async()
        timeline, playback = session.get_timeline_properties(), session.get_playback_info()
        playing = int(playback.playback_status) == PLAYING
        length = timeline.end_time.total_seconds()
        position = timeline.position.total_seconds()
        updated = timeline.last_updated_time.timestamp()
        if playing and updated > 0:
            position += max(0.0, time.time() - updated)
        title, artist = info.title or "", info.artist or ""
        cover_key = f"{session.source_app_user_model_id}|{title}|{artist}|{info.thumbnail is not None}"
        cover = None
        if cover_key != self._cover_key:
            cover = await self._cover(info.thumbnail) if info.thumbnail is not None else b""
            self._cover_key = cover_key
        controls = playback.controls
        return {"title": title, "artist": artist, "playing": playing, "length": length, "position": min(position, length) if length else 0.0,
                "stamp": time.time(), "cover": cover, "coverKey": cover_key, "app": key,
                "apps": [{"id": k, "name": app_name(s.source_app_user_model_id), "playing": int(s.get_playback_info().playback_status) == PLAYING}
                         for k, s in found],
                "canPrevious": bool(controls.is_previous_enabled), "canNext": bool(controls.is_next_enabled),
                "canSeek": bool(controls.is_playback_position_enabled)}

    async def _cover(self, source) -> bytes:
        from winrt.windows.storage.streams import Buffer, InputStreamOptions

        try:
            stream = await source.open_read_async()
            buffer = Buffer(stream.size)
            await stream.read_async(buffer, buffer.capacity, InputStreamOptions.READ_AHEAD)
            data = bytes(memoryview(buffer))
            stream.close()
            return data
        except Exception as error:  # noqa: BLE001  (no cover is shown; the rest still is)
            log.warning("The cover could not be read: %s", error)
            return b""

    def command(self, what: str, value: float = 0.0) -> None:
        """toggle, previous, next, seek (seconds), pick:<id>."""

        async def run() -> None:
            if self.manager is None:
                return
            if what.startswith("pick:"):
                self.chosen = what[5:]
            session = self._sessions()[0]
            if session is None:
                return
            try:
                if what == "toggle":
                    await session.try_toggle_play_pause_async()
                elif what == "previous":
                    await session.try_skip_previous_async()
                elif what == "next":
                    await session.try_skip_next_async()
                elif what == "seek":
                    await session.try_change_playback_position_async(int(value * 10_000_000))
                await asyncio.sleep(0.12)
                self.publish(await self._read())
            except Exception as error:  # noqa: BLE001  (the app may refuse; what it shows next is read anyway)
                log.warning("The %s command failed: %s", what, error)

        if self.loop and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(run(), self.loop)
