"""A saved race as the Replay page wants it. Knows nothing about RotorHazard."""

import datetime
import hashlib
import json


def clock_offset(samples):
    """How far RaceVRX's clock is ahead of ours, in ms. samples: (ours before asking, its answer, ours after).

    The quickest answer says it best. A difference that the asking itself could explain is none: the same PC.
    """
    before, theirs, after = min(samples, key=lambda s: s[2] - s[0])
    offset = theirs - (before + after) / 2
    return round(offset) if abs(offset) > (after - before) / 2 + 1 else 0


def build(race, offset_ms):
    """The race for the page.

    race: start (RotorHazard's local time, "2026-12-27 17:48:30.397"), heat, round, class, length_s (0: no limit),
    first_lap (the first crossing ends a lap, not only the run to the gate), and pilots: seat, name, color, pos,
    laps (crossings in ms since the start, deleted ones left out).
    offset_ms: clock_offset() on the day. start_ms is in RaceVRX's time, like its videos.
    """
    out = {"start_ms": round(datetime.datetime.fromisoformat(race["start"]).timestamp() * 1000) + offset_ms, **race}
    # rev: the page keeps playing as long as it stays the same
    return {**out, "rev": hashlib.sha1(json.dumps(out, sort_keys=True).encode()).hexdigest()[:12]}
