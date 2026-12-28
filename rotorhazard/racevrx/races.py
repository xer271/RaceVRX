"""A saved race as RaceVRX's Replay page wants it, and which races it still needs. Knows nothing about RotorHazard."""

import datetime
import hashlib
import json
import re


def race_id(start, db_id):
    """The race's name in RaceVRX. With its start: a new event's database counts its races from 1 again."""
    return f"{re.sub(r'[^0-9]', '', start)}-{db_id}"


def clock_offset(samples):
    """How far RaceVRX's clock is ahead of ours, in ms. samples: (ours before asking, its answer, ours after).

    The quickest answer says it best. A difference that the asking itself could explain is none: the same PC.
    """
    before, theirs, after = min(samples, key=lambda s: s[2] - s[0])
    offset = theirs - (before + after) / 2
    return round(offset) if abs(offset) > (after - before) / 2 + 1 else 0


def build(race, offset_ms):
    """What to send for a race.

    race: start (RotorHazard's local time, "2026-12-27 17:48:30.397"), heat, round, class, length_s (0: no limit),
    first_lap (the first crossing ends a lap, not only the run to the gate), and pilots: seat, name, color, pos,
    laps (crossings in ms since the start, deleted ones left out).
    """
    text = json.dumps(race, sort_keys=True, ensure_ascii=False)
    start = datetime.datetime.fromisoformat(race["start"])
    # rev first: RaceVRX takes the first one it finds. Without the clocks, which differ a little every time
    return {
        "rev": hashlib.sha1(text.encode()).hexdigest()[:12],
        "start_ms": round(start.timestamp() * 1000) + offset_ms,
        **race,
    }


def stale(revs, theirs):
    """The ids to send. revs: our races' {id: rev}, theirs: the same from RaceVRX."""
    return [i for i, rev in revs.items() if theirs.get(i) != rev]
