"""RotorHazard plugin: Play RX / RaceVRX follows the current heat. Seat 1 is feed 1, and so on."""

import json
import logging

import gevent
import gevent.event
from eventmanager import Evt
from RHUI import UIField, UIFieldSelectOption, UIFieldType

from .follow import PlayRx, changes_for, problems

logger = logging.getLogger(__name__)

TITLE = "RaceVRX HeatSync"
PANEL = "racevrx"
ADDRESS = "racevrx_address"
ENABLED = "racevrx_enabled"
SYSTEM = "racevrx_system"
STATUS = "racevrx_status"
DEFAULT_ADDRESS = "http://127.0.0.1:8090"

POLL_S = 5  # how often to look whether Play RX has started, or has a new feed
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


class HeatSync:
    def __init__(self, rhapi):
        self._api = rhapi
        self._wake = gevent.event.Event()
        self._worker = None
        self._synced = None  # the feeds of the last complete sync; None: sync again as soon as possible
        self._reachable = None
        self._status = ""

    # ---- events: these run inside RotorHazard's own work, so they only wake the worker
    def start(self, _args=None):
        if self._worker is None:
            self._worker = gevent.spawn(self._run)

    def sync_soon(self, _args=None):
        self._synced = None
        self._wake.set()

    def option_changed(self, args):
        if args.get("option") in (ADDRESS, ENABLED):
            self._reachable = None
            self.sync_soon()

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
        if str(self._api.db.option(ENABLED, "1")).lower() not in ("1", "true"):
            self._set_status("Off. Play RX keeps its own names and channels.")
            return
        play_rx = PlayRx(self._api.db.option(ADDRESS, "") or DEFAULT_ADDRESS)
        try:
            slots = play_rx.slots()
            if set(slots) != self._synced:
                self._sync(play_rx, slots)
        except (OSError, ValueError) as e:
            self._synced = None
            self._unreachable(play_rx, e)
            return
        if self._reachable is False:
            self._api.ui.message_notify(f"{TITLE}: Play RX is back")
        self._reachable = True

    def _sync(self, play_rx, slots):
        # Marked done before the work: an event that arrives meanwhile sets it back to None, and that must win
        self._synced = set(slots)
        seats = self._seats()
        for n, seat in seats.items():
            changes = changes_for(seat, slots[n]) if n in slots else {}
            if changes:
                play_rx.update(n, changes)
                logger.info("%s: feed %d: %s", TITLE, n, changes)
        notes = problems(seats, slots)
        if not seats:
            notes.append("RotorHazard has no seats: connect a timer, or start it with --mock-nodes 4 to try things out.")
        followed = [str(n) for n in seats if n in slots]
        self._set_status("\n\n".join([f"Connected to {play_rx.url}. Following: feed {', '.join(followed) or 'none'}."] + notes))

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

    def _unreachable(self, play_rx, error):
        self._set_status(
            f"Play RX does not answer at {play_rx.url}. Is it running? "
            "If it is on another PC, turn on \"Allow other devices on the network\" in its settings there and restart it."
        )
        if self._reachable is not False:
            logger.warning("%s: no answer from %s: %s", TITLE, play_rx.url, error)
        if self._reachable:
            self._api.ui.message_notify(f"{TITLE}: Play RX has stopped answering")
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
    sync = HeatSync(rhapi)

    rhapi.ui.register_panel(PANEL, TITLE, "settings")
    rhapi.fields.register_option(
        UIField(ENABLED, "Follow heats", UIFieldType.CHECKBOX, value=True,
                desc="Play RX takes its pilot names and channels from the current heat"),
        PANEL,
    )
    rhapi.fields.register_option(
        UIField(ADDRESS, "Play RX address", UIFieldType.TEXT, value=DEFAULT_ADDRESS,
                desc=f"{DEFAULT_ADDRESS} when it runs on this PC"),
        PANEL,
    )
    rhapi.ui.register_quickbutton(PANEL, "racevrx_sync", "Sync now", sync.sync_soon)
    rhapi.ui.register_markdown(PANEL, STATUS, "Starting")
    rhapi.fields.register_pilot_attribute(
        UIField(SYSTEM, "Video system", UIFieldType.SELECT, value="", desc="For Play RX. If your heats mix systems, set it for every pilot",
                options=[
                    UIFieldSelectOption("", "Leave as set in Play RX"),
                    UIFieldSelectOption("analog", "Analog"),
                    UIFieldSelectOption("hdzero", "HDZero"),
                ])
    )

    rhapi.events.on(Evt.STARTUP, sync.start, name=PANEL)
    rhapi.events.on(Evt.OPTION_SET, sync.option_changed, name=PANEL)
    for event in EVENTS:
        rhapi.events.on(event, sync.sync_soon, name=PANEL)
