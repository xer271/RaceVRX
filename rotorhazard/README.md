# RaceVRX Sync: RaceVRX follows RotorHazard

A RotorHazard plugin. When a heat is loaded in RotorHazard, the feeds in RaceVRX take over its pilot names and
channels. RotorHazard is in charge: seat 1 is feed 1, seat 2 is feed 2, and so on. RaceVRX also records every race, and
a **Replay** page in RotorHazard shows the saved races with their lap times and video.

Needs RotorHazard 4.5 or newer, and RaceVRX 0.3.1 or newer for replay. Nothing to change in RaceVRX.

## Install

1. In RotorHazard: **Settings → Plugins → Upload**, and choose `racevrx.zip` (or copy the `racevrx` folder into
   `plugins` in RotorHazard's data folder, normally `rh-data` in your home folder). Restart RotorHazard.
2. In RaceVRX, add as many feeds as you have receivers. The plugin never adds or removes feeds.
3. In RotorHazard: **Settings → RaceVRX Sync** says whether it found RaceVRX.

RaceVRX on another PC: turn on **Allow other devices on the network** in its settings, restart it, and enter that PC's
address in the plugin's panel, for example `http://192.168.1.20:8090`. The same switch is needed to watch replays on a
phone or another PC. RaceVRX has no password: anyone on that network
can then control it.

## What it does

- **When:** a heat is loaded, a pilot is renamed or moved, a frequency or frequency set changes, a race is staged,
  RaceVRX starts, or a feed is added.
- **Changes made in RaceVRX** stay until the next of those. Turn off **Follow heats** to set RaceVRX by hand.
- **Empty seats** are named "Seat 3", so that a recording never carries the last pilot's name.
- **A seat that is switched off** in RotorHazard leaves its feed's channel alone.
- **Analog and HDZero in one event:** a feed whose System is Auto finds out by itself. **Video system** (Format page,
  with the pilot's name) gives it a head start. For feeds that are not on Auto, set it for every pilot.
- **HDZero is Raceband only** in RaceVRX. On another channel the feed goes to the nearest Raceband one, and the panel
  says so.

## Replay

- **The page** is **Replay** in RotorHazard's menu. RotorHazard 4.5 has no room for plugins there: the link is on the Results
  page, and in the plugin's panel. The address is RotorHazard's own with `/replay` behind it.
- **The videos** are played straight from RaceVRX, not through RotorHazard, so they do not slow the timer down. RaceVRX has
  to be running. Without it the page still has the lap times.
- **Recording** starts when a race is staged and ends 3 seconds after it is stopped. If RotorHazard goes away in the middle,
  RaceVRX stops within 20 seconds. Stop on RaceVRX's Live page ends it for that race. Untick **Record races** to record by
  hand instead.
- **Corrected laps, renamed pilots and deleted races** show on the page at once, or after the race that is running.
- **Two computers:** the plugin measures how far their clocks are apart at each race, so the laps still match the video.

## Development

`python3 test_follow.py` in this folder tests `follow.py` and `races.py`, which hold the rules and do not need RotorHazard.
`git archive -o racevrx.zip HEAD:rotorhazard racevrx` from the top of the repository makes the zip.
The name people see is `TITLE` in `racevrx/__init__.py` and `name` in `racevrx/manifest.json`.
