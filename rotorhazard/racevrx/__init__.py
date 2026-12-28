"""RotorHazard plugin: RaceVRX follows the current heat and records every race, and a Replay page shows them again.

Seat 1 is feed 1, and so on.
"""

import json
import logging
import urllib.error

import gevent
import gevent.event
from eventmanager import Evt
from RHUI import UIField, UIFieldSelectOption, UIFieldType

from . import page, races
from .follow import RaceVrx, changes_for, problems

logger = logging.getLogger(__name__)

TITLE = "RaceVRX Sync"
PANEL = "racevrx"
ADDRESS = "racevrx_address"
ENABLED = "racevrx_enabled"
RECORD = "racevrx_replay"
SYSTEM = "racevrx_system"
STATUS = "racevrx_status"
OFFSET = "racevrx_clock_offset"  # of a race: RaceVRX's clock minus ours, in ms, when there is a difference
DEFAULT_ADDRESS = "http://127.0.0.1:8090"

POLL_S = 5  # how often to look whether RaceVRX has started, or has a new feed
SETTLE_S = 0.2  # loading a heat fires several events, one per seat among them: wait for the last

# Each of these can change who flies where, or on what. Staging is a last check before the race.
EVENTS = (
    Evt.HEAT_SET,
    Evt.HEAT_ALTER,
    Evt.PILOT_ALTER,
    Evt.FREQUENCY_SET,
    Evt.PROFILE_SET,
    Evt.PROFILE_ALTER,
    Evt.DATABASE_RESET,
    Evt.DATABASE_INITIALIZE,
    Evt.DATABASE_RESTORE,
    Evt.RACE_STAGE,
)
# The saved races have changed, or what is shown with them
RACE_EVENTS = (
    Evt.LAPS_SAVE,
    Evt.LAPS_RESAVE,
    Evt.RACE_ALTER,
    Evt.HEAT_ALTER,
    Evt.CLASS_ALTER,
    Evt.PILOT_ALTER,
    Evt.DATABASE_RESET,
    Evt.DATABASE_INITIALIZE,
    Evt.DATABASE_RESTORE,
) + tuple(getattr(Evt, e) for e in ("RACE_DELETE", "RACE_RESTORE") if hasattr(Evt, e))  # RotorHazard 4.6
RACING = (1, 3)  # RotorHazard's RaceStatus: racing, staging
FIRST_LAP = 1  # its StartBehavior: the first crossing ends lap 1


class RaceVrxSync:
    def __init__(self, rhapi):
        self._api = rhapi
        self._wake = gevent.event.Event()
        self._worker = None
        self._synced = None  # the feeds of the last complete sync; None: sync again as soon as possible
        self._reachable = None
        self._status = ""
        self._feed_status = ""
        self._record_status = ""
        self._recording = False
        self._racing = False
        self._offset = 0  # RaceVRX's clock minus ours at the last race
        self._saved = []  # the races that were flown with that difference, until it is in the database
        self._races_due = True
        self.races = []  # for the Replay page

    # ---- events: these run inside RotorHazard's own work, so they only wake the worker
    def start(self, _args=None):
        if self._worker is None:
            self._worker = gevent.spawn(self._run)

    def sync_soon(self, _args=None):
        self._synced = None
        self._wake.set()

    def option_changed(self, args):
        if args.get("option") in (ADDRESS, ENABLED, RECORD):
            self._reachable = None
            self.sync_soon()

    def race_status_changed(self, _args=None):
        self._wake.set()

    def races_changed(self, args=None):
        self._races_due = True
        self._wake.set()

    def race_saved(self, args=None):
        race_id = (args or {}).get("race_id")
        if race_id and self._offset:
            self._saved.append((race_id, self._offset))
        self.races_changed()

    def address(self):
        return self._api.db.option(ADDRESS, "") or DEFAULT_ADDRESS

    # ---- the worker
    def _run(self):
        while True:
            try:
                self._tick()
            except Exception:
                logger.exception("%s: unexpected error", TITLE)
            if self._wake.wait(POLL_S):
                gevent.sleep(SETTLE_S)
                self._wake.clear()

    def _tick(self):
        follow, record = self._is_on(ENABLED), self._is_on(RECORD)
        racevrx = RaceVrx(self.address())
        racing = self._api.race.status in RACING
        if racing and not self._racing:
            self._compare_clocks(racevrx)
        self._racing = racing
        if self._races_due and not racing:
            self._read_races()
        if not follow:
            self._synced = None
            self._feed_status = "Follow heats is off: RaceVRX keeps its own names and channels."
        self._record_status = "Every race is recorded." if record else "Record races is off: only what you record in RaceVRX has video."
        if not follow and not record and not self._recording:
            self._show_status()
            return
        try:
            slots = racevrx.slots()
            if follow and set(slots) != self._synced:
                self._sync(racevrx, slots)
            if record or self._recording:
                self._record(racevrx, record and racing)
        except (OSError, ValueError) as e:
            self._synced = None
            self._unreachable(racevrx, e)
            return
        self._show_status()
        if self._reachable is False:
            self._api.ui.message_notify(f"{TITLE}: RaceVRX is back")
        self._reachable = True

    def _sync(self, racevrx, slots):
        # Marked done before the work: an event that arrives meanwhile sets it back to None, and that must win
        self._synced = set(slots)
        seats = self._seats()
        for n, seat in seats.items():
            changes = changes_for(seat, slots[n]) if n in slots else {}
            if changes:
                racevrx.update(n, changes)
                logger.info("%s: feed %d: %s", TITLE, n, changes)
        notes = problems(seats, slots)
        if not seats:
            notes.append("RotorHazard has no seats: connect a timer, or start it with --mock-nodes 4 to try things out.")
        followed = [str(n) for n in seats if n in slots]
        self._feed_status = "\n\n".join([f"Connected to {racevrx.url}. Following: feed {', '.join(followed) or 'none'}."] + notes)

    def _seats(self):
        """The current heat, by seat number (from 1)."""
        race = self._api.race
        profile = race.frequencyset
        freqs = json.loads(profile.frequencies) if profile else {"f": [], "b": [], "c": []}
        pilots = race.pilots
        seats = {}
        for i in range(race.slots):
            pilot_id = pilots.get(i)
            pilot = self._api.db.pilot_by_id(pilot_id) if pilot_id else None
            band, number = (freqs[k][i] if i < len(freqs[k]) else None for k in ("b", "c"))
            seats[i + 1] = {
                "pilot": bool(pilot),
                # An empty seat must not keep the last pilot's name, least of all in a recording
                "name": (pilot.callsign or pilot.name or f"Seat {i + 1}") if pilot else f"Seat {i + 1}",
                "mhz": (freqs["f"][i] if i < len(freqs["f"]) else 0) or 0,
                "channel": f"{band}{number}" if band and number else "",
                "system": (self._api.db.pilot_attribute_value(pilot_id, SYSTEM, "") or "") if pilot else "",
            }
        return seats

    def _is_on(self, option):
        return str(self._api.db.option(option, "1")).lower() in ("1", "true")

    # ---- replay: a recording of every race, and the saved races with their laps
    def _record(self, racevrx, on):
        try:
            if on or self._recording:
                racevrx.recording(on)  # again on every look during a race, so that RaceVRX knows it goes on
                self._recording = on
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            self._recording = False
            self._record_status = "To record races, update RaceVRX to 0.3.1 or newer."

    def _compare_clocks(self, racevrx):
        """At the start of a race, also when it is not recorded from here: someone may have pressed Record."""
        try:
            self._offset = races.clock_offset([racevrx.clock() for _ in range(5)])
        except (OSError, ValueError, KeyError, TypeError):
            pass  # not running, so no video either

    def _read_races(self):
        # Marked done before the work, like _sync
        self._races_due = False
        while self._saved:
            race_id, offset = self._saved.pop(0)
            self._api.db.race_alter(race_id, {OFFSET: str(offset)})
        found = []
        for db_id in [r.id for r in self._api.db.races]:
            gevent.sleep(0)  # the timer comes first
            if self._api.race.status in RACING:
                self._races_due = True
                return
            race = self._race(db_id)
            if race:
                found.append(race)
        if found != self.races:
            self.races = found
            self._api.ui.socket_broadcast("racevrx_replay", {})  # an open Replay page reads them again

    def _race(self, db_id):
        """A saved race for the page. None: deleted just now."""
        db = self._api.db
        race = db.race_by_id(db_id)
        if not race:
            return None
        heat = db.heat_by_id(race.heat_id)
        raceclass = db.raceclass_by_id(race.class_id) if race.class_id else None
        raceformat = db.raceformat_by_id(race.format_id) if race.format_id else None
        places = {}
        try:
            results = db.race_results(db_id)
            places = {r["node"]: r["position"] for r in results[results["meta"]["primary_leaderboard"]]}
        except (KeyError, TypeError):
            pass  # no results: replay works without places
        pilots = []
        for run in db.pilotruns_by_race(db_id):
            pilot = db.pilot_by_id(run.pilot_id) if run.pilot_id else None
            laps = [round(lap.lap_time_stamp) for lap in db.laps_by_pilotrun(run.id) if not lap.deleted]
            if pilot or laps:
                pilots.append({
                    "seat": run.node_index + 1,
                    "name": (pilot.callsign or pilot.name) if pilot else f"Seat {run.node_index + 1}",
                    "color": (pilot.color or "") if pilot else "",
                    "pos": places.get(run.node_index) if laps else None,
                    "laps": sorted(laps),
                })
        return races.build({
            "start": race.start_time_formatted,
            "heat": heat.display_name if heat else f"Heat {race.heat_id}",
            "round": race.round_id,
            "class": raceclass.display_name if raceclass else "",
            "length_s": raceformat.race_time_sec if raceformat and not raceformat.unlimited_time else 0,
            "first_lap": bool(raceformat and raceformat.start_behavior == FIRST_LAP),
            "pilots": sorted(pilots, key=lambda p: p["seat"]),
        }, int(db.race_attribute_value(db_id, OFFSET, 0) or 0))

    def _unreachable(self, racevrx, error):
        self._show_status(
            f"RaceVRX does not answer at {racevrx.url}. Is it running? "
            "If it is on another PC, turn on \"Allow other devices on the network\" in its settings there and restart it."
        )
        if self._reachable is not False:
            logger.warning("%s: no answer from %s: %s", TITLE, racevrx.url, error)
        if self._reachable:
            self._api.ui.message_notify(f"{TITLE}: RaceVRX has stopped answering")
        self._reachable = False

    def _show_status(self, racevrx=""):
        n = len(self.races)
        self._set_status("\n\n".join([
            racevrx or f"{self._feed_status}\n\n{self._record_status}",
            f"[Replay](/replay): {n} saved race{'' if n == 1 else 's'}.",
        ]))

    def _set_status(self, text):
        if text != self._status:
            self._status = text
            if hasattr(self._api.ui, "update_markdown"):
                self._api.ui.update_markdown(PANEL, STATUS, text)
            else:  # RotorHazard 4.5 and older: registering again replaces the text
                self._api.ui.register_markdown(PANEL, STATUS, text)
                self._api.ui.broadcast_ui("settings")


def initialize(rhapi):
    sync = RaceVrxSync(rhapi)

    rhapi.ui.register_panel(PANEL, TITLE, "settings")
    rhapi.fields.register_option(
        UIField(ENABLED, "Follow heats", UIFieldType.CHECKBOX, value=True,
                desc="RaceVRX takes its pilot names and channels from the current heat"),
        PANEL,
    )
    rhapi.fields.register_option(
        UIField(RECORD, "Record races", UIFieldType.CHECKBOX, value=True,
                desc="RaceVRX records every race, for the Replay page"),
        PANEL,
    )
    rhapi.fields.register_option(
        UIField(ADDRESS, "RaceVRX address", UIFieldType.TEXT, value=DEFAULT_ADDRESS,
                desc=f"{DEFAULT_ADDRESS} when it runs on this PC"),
        PANEL,
    )
    rhapi.ui.register_quickbutton(PANEL, "racevrx_sync", "Sync now", sync.sync_soon)
    rhapi.ui.register_markdown(PANEL, STATUS, "Starting")
    rhapi.fields.register_pilot_attribute(
        UIField(SYSTEM, "Video system", UIFieldType.SELECT, value="", desc="For RaceVRX. If your heats mix systems, set it for every pilot",
                options=[
                    UIFieldSelectOption("", "Leave as set in RaceVRX"),
                    UIFieldSelectOption("analog", "Analog"),
                    UIFieldSelectOption("hdzero", "HDZero"),
                ])
    )

    rhapi.events.on(Evt.STARTUP, sync.start, name=PANEL)
    rhapi.events.on(Evt.OPTION_SET, sync.option_changed, name=PANEL)
    for event in EVENTS:
        rhapi.events.on(event, sync.sync_soon, name=PANEL)
    # Names of their own: a second handler with the same name would replace the first
    for event in (Evt.RACE_START, Evt.RACE_STOP, Evt.RACE_ABORT):
        rhapi.events.on(event, sync.race_status_changed, name=f"{PANEL}_recording")
    for event in RACE_EVENTS:
        rhapi.events.on(event, sync.race_saved if event == Evt.LAPS_SAVE else sync.races_changed, name=f"{PANEL}_races")

    page.add(rhapi, lambda: sync.races, sync.address)
