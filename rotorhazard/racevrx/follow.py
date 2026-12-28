"""What a heat should look like in RaceVRX, and the calls that make it so. Knows nothing about RotorHazard."""

import json
import re
import time
import urllib.request

NAME_BYTES = 40  # RaceVRX cuts a name here (clean_name in src/app/main.cpp)
RACEBAND = (5658, 5695, 5732, 5769, 5806, 5843, 5880, 5917)


class RaceVrx:
    """RaceVRX's HTTP API. Every call raises OSError or ValueError when it does not work."""

    def __init__(self, address, timeout=2):
        address = address.strip().rstrip("/")
        address = address if "://" in address else "http://" + address
        # Windows tries IPv6 first for "localhost". RaceVRX only listens on IPv4, so every call would lose 2 seconds
        self.url = re.sub(r"^(https?://)localhost(?=[:/]|$)", r"\g<1>127.0.0.1", address, flags=re.IGNORECASE)
        self._timeout = timeout
        # Straight to the PC: a proxy set for the internet cannot reach it
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _call(self, path, body=None):
        data = None
        if body is not None:
            # RaceVRX looks for "key":"value" as text: no space after the colon, and no \u escapes
            data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
        req = urllib.request.Request(self.url + path, data=data, headers={"Content-Type": "application/json"})
        with self._opener.open(req, timeout=self._timeout) as res:
            return json.loads(res.read().decode(errors="replace"))

    def slots(self):
        """The slots in use, by number."""
        state = self._call("/api/state")
        if not isinstance(state, dict) or "slots" not in state:
            raise ValueError("not RaceVRX")
        return {s["slot"]: s for s in state["slots"] if s.get("used")}

    def update(self, slot, changes):
        self._call(f"/api/pilots/{slot}", changes)

    # ---- the Replay page (RaceVRX 0.3.0 and newer; older ones answer 404)
    def recording(self, on):
        """Record from now on, or stop. To be repeated within 20 s: RaceVRX stops by itself when it hears nothing."""
        self._call("/api/replay/recording", {"on": on})

    def races(self):
        """The races it has: {id: rev}."""
        return self._call("/api/replay/index")["races"]

    def send_race(self, race_id, race):
        self._call(f"/api/replay/races/{race_id}", race)

    def remove_race(self, race_id):
        self._call(f"/api/replay/races/{race_id}/remove", {})

    def clock(self):
        """(our time before asking, its time, our time after), in ms."""
        before = time.time() * 1000
        theirs = self._call("/api/replay/clock")["now_ms"]
        return before, theirs, time.time() * 1000


def clean_name(name):
    """The name as RaceVRX will store it, so that comparing with its answer works."""
    name = "".join(c if c.isprintable() else " " for c in name).strip()
    return name.encode()[:NAME_BYTES].decode(errors="ignore")


def _system(seat, slot):
    """What the slot will receive, or "" when it finds out by itself: what it shows now may be the last pilot's."""
    return seat["system"] or ("" if slot.get("auto_system") else slot.get("system"))


def changes_for(seat, slot):
    """What to send so that the slot matches the seat. {} when it already does.

    seat: name, mhz (0: the seat is off, its channel is left alone), channel ("R1" or ""),
    system ("analog", "hdzero", or "" to leave it alone).
    """
    out = {}
    name = clean_name(seat["name"])
    if name and name != slot.get("name"):
        out["name"] = name
    system = _system(seat, slot)
    if system and system != slot.get("system"):
        out["system"] = system
    if seat["mhz"]:
        mhz = seat["mhz"]
        if system == "hdzero":  # RaceVRX moves an HDZero slot to the nearest Raceband channel
            mhz = min(RACEBAND, key=lambda r: abs(r - mhz))
        if mhz != slot.get("mhz") or "system" in out:
            out["mhz"] = seat["mhz"]
            out["channel"] = seat["channel"]
    return out


def problems(seats, slots):
    """What the race director should know, as sentences. seats: by number, like the slots."""
    out = []
    missing = [n for n, seat in seats.items() if n not in slots and (seat["mhz"] or seat["pilot"])]
    if missing:
        out.append(f"No feed in RaceVRX for seat {', '.join(map(str, missing))}. Add it on the Feeds page to see that pilot.")
    for n, seat in seats.items():
        if n in slots and seat["mhz"] and _system(seat, slots[n]) == "hdzero" and seat["mhz"] not in RACEBAND:
            out.append(f"Seat {n} is on {seat['mhz']} MHz, but HDZero in RaceVRX only has Raceband (R1 to R8).")
    return out
