"""The Replay page in RotorHazard: /replay. The races come from RotorHazard, the videos straight from RaceVRX."""

import pathlib
import urllib.error

from flask import Blueprint, jsonify, templating

from .follow import RaceVrx

LINK_PANEL = "racevrx_replay"
VERSION_FILES = ("replay.js", "replay.css", "menu.js")


def add(rhapi, races, address):
    """races(): the saved races as races.build() makes them. address(): where RaceVRX is."""
    here = pathlib.Path(__file__).parent
    bp = Blueprint("racevrx_replay", __name__, template_folder="templates", static_folder="static",
                   static_url_path="/replay/static")
    # changes with the files, so that a browser does not keep those of an older plugin
    version = str(max(int((here / "static" / f).stat().st_mtime) for f in VERSION_FILES))

    @bp.route("/replay")
    def replay():
        info = dict(rhapi.server.info)
        info.setdefault("about_html", f"RotorHazard {info.get('release_version', '')}")
        return templating.render_template(
            "racevrx/replay.html",
            serverInfo=info,
            getOption=rhapi.db.option,
            getConfig=rhapi.config.get_item,
            __=rhapi.__,
            Debug=False,
            restart_flag=False,
            assets=version,
        )

    @bp.route("/replay/data")
    def data():
        racevrx = RaceVrx(address())
        out = {"races": races(), "videos": [], "now_ms": 0, "racevrx": racevrx.url, "problem": ""}
        try:
            out.update(racevrx.videos())
        except urllib.error.HTTPError as e:
            out["problem"] = "old" if e.code == 404 else "away"
        except (OSError, ValueError, KeyError):
            out["problem"] = "away"
        return jsonify(out)

    rhapi.ui.blueprint_add(bp)
    if hasattr(rhapi.ui, "register_script"):
        rhapi.ui.register_script("*", f"/replay/static/menu.js?{version}")
    else:  # RotorHazard 4.5: plugins cannot reach the menu
        rhapi.ui.register_panel(LINK_PANEL, "Replay", "results", open=True)
        rhapi.ui.register_markdown(LINK_PANEL, "racevrx_replay_link", "[Open the Replay page](/replay): the saved races with their video")
