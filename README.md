# Gubernium

Quick settings for Windows: a panel at the right edge of the screen (the left one when its gear is on that side of Corium's bar). Part of the ium family; runs on its own or inside
Corium, where its gear sits on the bar.

- **The clock**, the date, and the day's sign.
- **Six tiles**: do not disturb, the dark theme, Wi-Fi, Bluetooth, Windows' taskbar (on, or closed) and the touch keyboard.
  A right click on Wi-Fi or Bluetooth, or holding it, opens its page.
- **Wi-Fi**: the networks around, connect (with a password box when it needs one), disconnect, forget a saved network.
- **Bluetooth**: the paired devices with their batteries; a click connects or separates a headset or a speaker, and shows
  whether its sound and microphone are in use.
- **Sliders** for the sound, the microphone and the brightness. A click on the icon mutes.
- **The processor and the memory**. With Vitalium in the same Corium, a click opens it.
- **What plays**: the cover, the song, a timeline to seek, and the buttons. Space plays and pauses.
- **The power buttons**: Windows' settings, lock, sleep, restart and shut down. The last three are held to confirm.
- **On the bar** (inside Corium): a gear, the same as on the family's settings buttons. A click opens the panel.

While the panel is closed only the radios and the connection are read, every five seconds (the paired devices every twenty), so the panel opens with them. A Wi-Fi
password goes only to Windows; Gubernium does not keep or write it.

The taskbar tile is a mode, not whether the taskbar shows at the moment. Closed, Gubernium closes Windows' taskbar as soon
as it starts, and a small helper process (`taskbar.py`) closes it again within a few milliseconds whenever Explorer brings it
back. When Gubernium itself closes, or stops without a word, the taskbar comes back, and the mode stays for the next start.
While Gubernium or Corium only starts again with a new version, it stays closed. Windows' own "automatically hide the taskbar"
setting is not touched: where it is off, Windows goes on keeping the closed taskbar's strip of the screen free.

Open it with Ctrl+Alt+C, from its tray icon, or with `gubernium --show`. With Questium in the same Corium, "wifi",
"bluetooth", "koyu mod" and "parlaklık 50" work from the search.

## Installing it

Windows 10 (1809) or later, 64-bit. With [Corium](https://github.com/MuratBicici/Corium), add Gubernium from Corium's list; that is the smallest download.
On its own: download `Gubernium-<version>-setup.exe` from the latest release and open it; no administrator rights are needed.
The files are not signed, so Windows may say that it does not know the publisher. The portable zip runs from any folder and keeps its data there.

## Settings and updates

Which parts the panel has, and how far one turn of the wheel goes. Alone, the settings also hold the shortcut, the language, the look of the ium family (dark or light, the wallpaper's colours or your
own) and the updates; inside Corium those last two are in Corium's settings.

An installed Gubernium looks once a day on GitHub for a new version and changes over while its window is closed. The settings can turn that into a question, or off.
It is a plain download: nothing about you or your computer is sent. Run from source, it looks for nothing.

## Development

    py -3.12 -m venv .venv
    .venv\Scripts\pip install -e ..\iumkit -e .[dev]
    .venv\Scripts\python -m gubernium --show
    .venv\Scripts\python -m pytest -q
    .venv\Scripts\pyinstaller --noconfirm packaging\gubernium.spec

The tests use a made-up Windows: they read nothing and change nothing. `tools/make_icon.py` draws the icon.

MIT licence. See THIRD_PARTY.md for the software in the released files and the methods adapted from YASB.
