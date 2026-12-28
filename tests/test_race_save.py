"""A resumed race must produce the same decisions and results as a continuous one."""

import base64
import json
import unittest
import zlib
from pathlib import Path

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.track import Track
from downforce.vehicle import Impact


class RaceSaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def race(self, weather="rain", seed=1967):
        return GrandPrix(
            self.practice,
            3,
            seed,
            weather=weather,
            reliability="trial",
            learned=[3, 2, 1, 0, 3, 3],
            order=[0, 1, 2, 4, 3, 5],
        )

    def resume(self, race):
        saved = json.dumps(snapshot(race), allow_nan=False)
        restored = self.race(race.weather.mode)
        restore(restored, json.loads(saved))
        self.assertEqual(snapshot(restored), json.loads(saved))
        self.assertIs(restored.cars, restored.race.cars)
        self.assertIs(restored.cars, restored.pack.cars)
        self.assertIs(restored.health, restored.reliability.cars)
        self.assertIs(restored.stints, restored.pits.stints)
        self.assertIs(restored.hazards, restored.reliability.hazards)
        return restored

    def test_wet_race_from_stacked_pit_stops_to_finish(self):
        gp = self.race()
        for i in (0, 1):
            gp.pits.schedule(i, [Stop(1, 3, 6, 2, ("Engine", "Brakes"))])
        gp.set_pace(0, 2)
        gp.pits.mix(1, 0)
        for _ in range(120 * 90):
            gp.step()
            if any(v and v.phase == "queue" for v in gp.pits.visits):
                break
        self.assertEqual({v.phase for v in gp.pits.visits[:2]}, {"queue", "service"})
        self.assertGreater(gp.weather.water, 0.5)
        gp.order(0, "defend")
        gp.auto_pause = True
        saved = snapshot(gp)
        twin = self.resume(gp)
        for _ in range(120 * 250):
            if gp.race.done:
                break
            twin.step()
            gp.step()
        self.assertTrue(gp.race.done)
        self.assertGreater(len(gp.pits.history[0]), 0)
        self.assertEqual(gp.health[0].repairs[0], (1, ("Engine", "Brakes")))
        self.assertEqual(snapshot(gp), snapshot(twin))
        self.assertEqual(len(saved["pits"]["history"][0]), 0)
        self.assertEqual(snapshot(self.resume(gp)), snapshot(gp))

    def test_lights_impacts_hazards_and_retirements(self):
        gp = self.race("dry")
        for _ in range(91):
            gp.step()
        gp = self.resume(gp)
        self.assertEqual(gp.countdown, 269)
        gp.countdown = 0
        gp.cars[0].impact = Impact(13, "front", "left")
        gp.reliability.advance([0])
        gp.reliability.drop(3, "oil")
        gp._incident((0, 1), "Contact", True)
        gp._incident(2, "Barrier contact", False)
        gp.reasons[4] = "Clutch failure"
        gp.race.retire(4)
        twin = self.resume(gp)
        self.assertEqual(twin.health[0].puncture, "FL")
        self.assertIn("Front", twin.health[0].latent)
        for _ in range(389):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(gp), snapshot(twin))

    def test_corruption_does_not_mutate_the_destination(self):
        gp = self.race("showers")
        gp.step()
        dest = self.race("showers")
        pristine = snapshot(dest)
        saved = snapshot(gp)
        self.assertRaises(ValueError, restore, self.race("showers", 1968), saved)
        self.assertRaises(ValueError, restore, self.race("rain"), saved)
        edits = [
            lambda s: s.update(track="external"),
            lambda s: s["drivers"][1].update(policy="external"),
            lambda s: s["drivers"][2].update(index=10**8),
            lambda s: s["director"]["pace"].pop(),
            lambda s: s["race"].update(order=[0] * 6),
            lambda s: s["cars"][2].update(x=float("nan")),
            lambda s: s["cars"][0].update(gear=16),
            lambda s: s["rng"][1].pop(),
            lambda s: s["pits"]["visits"].__setitem__(0, {"phase": "oops"}),
            lambda s: s.update(water="not a water grid"),
            lambda s: s.update(
                line=base64.b64encode(zlib.compress(bytes(gp.weather.line.nbytes + 1))).decode()
            ),
        ]
        for index, edit in enumerate(edits):
            with self.subTest(index=index):
                raw = snapshot(gp)
                edit(raw)
                self.assertRaises(ValueError, restore, dest, raw)
                self.assertEqual(snapshot(dest), pristine)
