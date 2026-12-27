# RaceVRX HeatSync: Play RX follows RotorHazard

A RotorHazard plugin. When a heat is loaded in RotorHazard, the feeds in Play RX take over its pilot names and
channels. RotorHazard is in charge: seat 1 is feed 1, seat 2 is feed 2, and so on.

Needs RotorHazard 4.5 or newer. Nothing to change in Play RX.

## Install

1. In RotorHazard: **Settings → Plugins → Upload**, and choose `racevrx.zip` (or copy the `racevrx` folder into
   `plugins` in RotorHazard's data folder, normally `rh-data` in your home folder). Restart RotorHazard.
2. In Play RX, add as many feeds as you have receivers. The plugin never adds or removes feeds.
3. In RotorHazard: **Settings → RaceVRX HeatSync** says whether it found Play RX.

Play RX on another PC: turn on **Allow other devices on the network** in its settings, restart it, and enter that PC's
address in the plugin's panel, for example `http://192.168.1.20:8090`. Play RX has no password: anyone on that network
can then control it.

## What it does

- **When:** a heat is loaded, a pilot is renamed or moved, a frequency or frequency set changes, a race is staged,
  Play RX starts, or a feed is added.
- **Changes made in Play RX** stay until the next of those. Turn off **Follow heats** to set Play RX by hand.
- **Empty seats** are named "Seat 3", so that a recording never carries the last pilot's name.
- **A seat that is switched off** in RotorHazard leaves its feed's channel alone.
- **Analog and HDZero in one event:** set **Video system** for every pilot (Format page, with the pilot's name), and
  each feed switches with the heat. Left alone, a feed stays as set in Play RX.
- **HDZero is Raceband only** in Play RX. On another channel the feed goes to the nearest Raceband one, and the panel
  says so.

## Development

`python3 test_follow.py` in this folder tests `follow.py`, which holds the rules and does not need RotorHazard.
`git archive -o racevrx.zip HEAD:rotorhazard racevrx` from the top of the repository makes the zip.
The name people see is `TITLE` in `racevrx/__init__.py` and `name` in `racevrx/manifest.json`.
