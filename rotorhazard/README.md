# RaceVRX Sync: RaceVRX follows RotorHazard

A RotorHazard plugin. When a heat is loaded in RotorHazard, the feeds in RaceVRX take over its pilot names and
channels. RotorHazard is in charge: seat 1 is feed 1, seat 2 is feed 2, and so on.

Needs RotorHazard 4.5 or newer. Nothing to change in RaceVRX.

## Install

1. In RotorHazard: **Settings → Plugins → Upload**, and choose `racevrx.zip` (or copy the `racevrx` folder into
   `plugins` in RotorHazard's data folder, normally `rh-data` in your home folder). Restart RotorHazard.
2. In RaceVRX, add as many feeds as you have receivers. The plugin never adds or removes feeds.
3. In RotorHazard: **Settings → RaceVRX Sync** says whether it found RaceVRX.

RaceVRX on another PC: turn on **Allow other devices on the network** in its settings, restart it, and enter that PC's
address in the plugin's panel, for example `http://192.168.1.20:8090`. RaceVRX has no password: anyone on that network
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

## Development

`python3 test_follow.py` in this folder tests `follow.py`, which holds the rules and does not need RotorHazard.
`git archive -o racevrx.zip HEAD:rotorhazard racevrx` from the top of the repository makes the zip.
The name people see is `TITLE` in `racevrx/__init__.py` and `name` in `racevrx/manifest.json`.
