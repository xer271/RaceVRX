import importlib.util
import io
import json
import pathlib
import unittest

# By path: importing the package itself needs RotorHazard
_spec = importlib.util.spec_from_file_location("follow", pathlib.Path(__file__).parent / "racevrx" / "follow.py")
follow = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(follow)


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


if __name__ == "__main__":
    unittest.main()
