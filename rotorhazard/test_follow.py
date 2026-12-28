import importlib.util
import io
import json
import pathlib
import unittest

# By path: importing the package itself needs RotorHazard
def _load(name):
    spec = importlib.util.spec_from_file_location(name, pathlib.Path(__file__).parent / "racevrx" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


follow = _load("follow")
races = _load("races")


def seat(**kw):
    return {"pilot": True, "name": "Ace", "mhz": 5658, "channel": "R1", "system": "", **kw}


def slot(**kw):
    return {"name": "Ace", "mhz": 5658, "system": "analog", **kw}


class Changes(unittest.TestCase):
    def check(self, a_seat, a_slot, expected):
        self.assertEqual(follow.changes_for(a_seat, a_slot), expected)

    def test_nothing_to_do(self):
        self.check(seat(), slot(), {})

    def test_name_and_channel(self):
        self.check(seat(name="Eve", mhz=5800, channel="F4"), slot(), {"name": "Eve", "mhz": 5800, "channel": "F4"})

    def test_seat_off_keeps_the_channel(self):
        self.check(seat(mhz=0, channel=""), slot(mhz=5732), {})

    def test_system_change_sends_the_channel_again(self):
        # Leaving HDZero, the slot may still sit on the Raceband channel it was moved to
        self.check(seat(system="analog"), slot(system="hdzero"), {"system": "analog", "mhz": 5658, "channel": "R1"})

    def test_hdzero_off_raceband_settles(self):
        a_seat = seat(mhz=5800, channel="F4", system="hdzero")
        self.assertTrue(follow.changes_for(a_seat, slot(system="hdzero")))
        self.check(a_seat, slot(system="hdzero", mhz=5806), {})

    def test_auto_slot_left_on_hdzero_by_the_last_pilot(self):
        a_slot = slot(system="hdzero", auto_system=True, mhz=5806)
        self.check(seat(mhz=5800, channel="F4"), a_slot, {"mhz": 5800, "channel": "F4"})
        self.assertEqual(follow.problems({1: seat(mhz=5800)}, {1: a_slot}), [])

    def test_long_name_settles(self):
        name = "Çok uzun bir pilot adı ki kesilsin diye yazıldı"
        self.assertLessEqual(len(follow.clean_name(name).encode()), follow.NAME_BYTES)
        self.check(seat(name=name), slot(name=follow.clean_name(name)), {})


class Problems(unittest.TestCase):
    def test_missing_feed(self):
        self.assertIn("seat 2", follow.problems({1: seat(), 2: seat()}, {1: slot()})[0])
        self.assertEqual(follow.problems({1: seat(), 2: seat(pilot=False, mhz=0)}, {1: slot()}), [])

    def test_hdzero_off_raceband(self):
        self.assertIn("5800", follow.problems({1: seat(mhz=5800, system="hdzero")}, {1: slot()})[0])


class Request(unittest.TestCase):
    def test_localhost_is_ipv4(self):
        self.assertEqual(follow.RaceVrx("http://localhost:8090").url, "http://127.0.0.1:8090")
        self.assertEqual(follow.RaceVrx("localhost.lan:8090").url, "http://localhost.lan:8090")

    def test_body_is_what_racevrx_can_read(self):
        sent = []

        class Opener:
            def open(self, req, timeout):
                sent.append(req)
                return io.BytesIO(json.dumps({}).encode())

        racevrx = follow.RaceVrx("192.168.1.20:8090/")
        racevrx._opener = Opener()
        racevrx.update(2, {"name": 'José "Zé"', "mhz": 5658})
        self.assertEqual(sent[0].full_url, "http://192.168.1.20:8090/api/pilots/2")
        self.assertEqual(sent[0].data.decode(), '{"name":"José \\"Zé\\"","mhz":5658}')


class Races(unittest.TestCase):
    RACE = {"start": "2026-12-27 17:48:30.397", "heat": "Heat 1", "round": 2, "class": "", "length_s": 60,
            "first_lap": False, "pilots": [{"seat": 1, "name": "Ace", "color": "", "pos": 1, "laps": [2812, 15672]}]}

    def test_id_is_a_file_name(self):
        self.assertEqual(races.race_id(self.RACE["start"], 7), "20261227174830397-7")

    def test_start_is_in_racevrx_time(self):
        a, b = races.build(self.RACE, 0), races.build(self.RACE, -1500)
        self.assertEqual(a["start_ms"] % 1000, 397)
        self.assertEqual(a["start_ms"] - b["start_ms"], 1500)

    def test_sent_again_only_when_changed(self):
        a, b = races.build(self.RACE, 0), races.build(self.RACE, 3)
        self.assertEqual(a["rev"], b["rev"])  # another measurement of the clocks is no change
        c = races.build({**self.RACE, "round": 3}, 0)
        self.assertEqual(races.stale({"x": a["rev"], "y": c["rev"]}, {"x": a["rev"], "y": a["rev"], "z": "other"}), ["y"])

    def test_rev_comes_first(self):
        self.assertTrue(json.dumps(races.build(self.RACE, 0)).startswith('{"rev"'))

    def test_clock_offset(self):
        self.assertEqual(races.clock_offset([(1000, 1002, 1005)]), 0)  # the same PC
        # 5 s ahead; a slow answer in between does not count
        self.assertEqual(races.clock_offset([(1000, 6300, 1400), (2000, 7005, 2010), (3000, 8090, 3100)]), 5000)


if __name__ == "__main__":
    unittest.main()
