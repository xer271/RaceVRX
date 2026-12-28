"""RotorHazard plugin: RaceVRX follows the current heat, records every race and gets its lap times for replay.

Seat 1 is feed 1, and so on.
"""

import json
import logging
import urllib.error

import gevent
import gevent.event
from eventmanager import Evt
from RHUI import UIField, UIFieldSelectOption, UIFieldType

from . import races
from .follow import RaceVrx, changes_for, problems

logger = logging.getLogger(__name__)

TITLE = "RaceVRX Sync"
PANEL = "racevrx"
ADDRESS = "racevrx_address"
ENABLED = "racevrx_enabled"
REPLAY = "racevrx_replay"
SYSTEM = "racevrx_system"
STATUS = "racevrx_status"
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
        self._replay_status = ""
        self._recording = False
        self._races_due = True
        self._race_ids = {}  # the database's number -> the id in RaceVRX, of the races it has
        self._deleted = set()

    # ---- events: these run inside RotorHazard's own work, so they only wake the worker
    def start(self, _args=None):
        if self._worker is None:
            self._worker = gevent.spawn(self._run)

    def sync_soon(self, _args=None):
        self._synced = None
        self._wake.set()

    def option_changed(self, args):
        if args.get("option") in (ADDRESS, ENABLED, REPLAY):
            self._reachable = None
            self._races_due = True
            self.sync_soon()

    def race_status_changed(self, _args=None):
        self._wake.set()

    def races_changed(self, args=None):
        self._races_due = True
        self._wake.set()

    def race_deleted(self, args=None):
        gone = self._race_ids.pop((args or {}).get("race_id"), None)
        if gone:
            self._deleted.add(gone)
        self.races_changed()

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
        follow, replay = self._is_on(ENABLED), self._is_on(REPLAY)
        if not follow:
            self._synced = None
            self._feed_status = "Follow heats is off: RaceVRX keeps its own names and channels."
        if not replay:
            self._races_due = True  # when it is switched on again
            self._replay_status = "Replay is off: races are not recorded, and lap times not sent."
        if not follow and not replay and not self._recording:
            self._set_status(f"{self._feed_status}\n\n{self._replay_status}")
            return
        racevrx = RaceVrx(self._api.db.option(ADDRESS, "") or DEFAULT_ADDRESS)
        try:
            slots = racevrx.slots()
            if follow and set(slots) != self._synced:
                self._sync(racevrx, slots)
            if replay or self._recording:
                self._replay(racevrx, replay)
        except (OSError, ValueError) as e:
            self._synced = None
            self._races_due = True
            self._unreachable(racevrx, e)
            return
        self._set_status(f"{self._feed_status}\n\n{self._replay_status}")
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
    def _replay(self, racevrx, on):
        racing = on and self._api.race.status in RACING
        try:
            if racing or self._recording:
                racevrx.recording(racing)  # again on every look during a race, so that RaceVRX knows it goes on
                self._recording = racing
            if on and not racing and (self._races_due or self._deleted):
                self._send_races(racevrx)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            self._recording = False
            self._replay_status = "For replay, update RaceVRX to 0.3.0 or newer."

    def _send_races(self, racevrx):
        # Marked done before the work, like _sync
        self._races_due = False
        for gone in list(self._deleted):
            racevrx.remove_race(gone)
            self._deleted.discard(gone)
        theirs = racevrx.races()
        offset = races.clock_offset([racevrx.clock() for _ in range(5)])
        ids, sent = {}, 0
        for db_id in [r.id for r in self._api.db.races]:
            gevent.sleep(0)  # the timer comes first
            if self._api.race.status in RACING:
                self._races_due = True
                return
            race = self._race(db_id)
            if not race:
                continue
            name, body = races.race_id(race["start"], db_id), races.build(race, offset)
            if races.stale({name: body["rev"]}, theirs):
                racevrx.send_race(name, body)
                sent += 1
            ids[db_id] = name
        self._race_ids = ids
        if sent:
            logger.info("%s: %d races sent for replay, clocks %d ms apart", TITLE, sent, offset)
        self._replay_status = f"Replay: {len(ids)} saved race{'' if len(ids) == 1 else 's'} in RaceVRX. Every race is recorded."

    def _race(self, db_id):
        """A saved race as races.build() takes it. None: deleted just now."""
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
        return {
            "start": race.start_time_formatted,
            "heat": heat.display_name if heat else f"Heat {race.heat_id}",
            "round": race.round_id,
            "class": raceclass.display_name if raceclass else "",
            "length_s": raceformat.race_time_sec if raceformat and not raceformat.unlimited_time else 0,
            "first_lap": bool(raceformat and raceformat.start_behavior == FIRST_LAP),
            "pilots": sorted(pilots, key=lambda p: p["seat"]),
        }

    def _unreachable(self, racevrx, error):
        self._set_status(
            f"RaceVRX does not answer at {racevrx.url}. Is it running? "
            "If it is on another PC, turn on \"Allow other devices on the network\" in its settings there and restart it."
        )
        if self._reachable is not False:
            logger.warning("%s: no answer from %s: %s", TITLE, racevrx.url, error)
        if self._reachable:
            self._api.ui.message_notify(f"{TITLE}: RaceVRX has stopped answering")
        self._reachable = False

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
        UIField(REPLAY, "Replay", UIFieldType.CHECKBOX, value=True,
                desc="RaceVRX records every race, and gets the lap times of the saved ones for its Replay page"),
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
        rhapi.events.on(event, sync.race_deleted if event == "raceDelete" else sync.races_changed, name=f"{PANEL}_races")
