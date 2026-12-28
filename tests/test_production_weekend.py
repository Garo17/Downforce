"""Per-seat parts in timed sessions, the pit lane and suspended races."""

import json
import unittest
from pathlib import Path

from downforce.career import Career
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.production import BOXES, quote
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track
from tests.test_career import register
from tests.test_technology import winter_1968


class HardwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def setUp(self):
        self.c = Career(331)
        c = self.c
        c.parts.place(c, quote(c, 0, 1))
        c.parts.act(c, c.parts.rows[0][-1], BOXES[0])
        register(c)

    def race(self):
        return GrandPrix(self.practice, 3, 331, order=[4, 3, 1, 2, 0, 5], **self.c.season.race_options())

    def test_hardware_stays_with_car_number(self):
        c = self.c
        c.parts.rows[2][0].condition = 50
        c.parts.rows[1][1].condition = 62
        c._bind()
        opts = c.season.race_options()
        for run in (TimedRun(self.practice, 331, **opts), TimedRun(self.practice, 331, qualifying=True, **opts),
                    self.race()):
            self.assertLess(run.cars[0].build_braking, 1)
            self.assertEqual(run.cars[1].build_braking, 1)
            self.assertEqual(run.cars[0].build_grip, 1)
            self.assertLess(run.cars[1].build_grip, 1)
            self.assertEqual(run.cars[2].build_grip, 1)

    def test_first_matching_service_consumes_one_spare_and_restores_exactly(self):
        gp = self.race()
        gp.countdown = 0
        health = gp.health[0]
        health.service(gp.cars[0], ("Brakes",), False, 1)
        self.assertEqual(gp.cars[0].build_drive, 1)
        gp.race.timers[0].laps = 1
        gp.pits._arrive(0, Stop(1, None, 0, repairs=("Gearbox",)))
        visit = gp.pits.visits[0]
        gp.race.elapsed = visit.arrived + ENTRY + visit.wait + visit.service + 0.1
        gp.pits.tick()
        self.assertGreater(gp.cars[0].build_drive, 1)
        self.assertEqual(gp.cars[1].build_drive, 1)
        saved = json.loads(json.dumps(snapshot(gp)))
        resumed = self.race()
        restore(resumed, saved)
        self.assertEqual(resumed.cars[0].build_drive, gp.cars[0].build_drive)
        for _ in range(24):
            gp.step()
            resumed.step()
        self.assertEqual(snapshot(gp), snapshot(resumed))
        self.assertIsNotNone(self.c.parts.box(0))
        self.assertEqual(self.race().cars[0].build_drive, 1)
        self.c.parts.act(self.c, self.c.parts.box(0), "Stores")
        self.assertRaises(ValueError, restore, self.race(), saved)

    def test_worn_wing_changes_forces_without_changing_registered_setup(self):
        c = winter_1968()
        c.aero.commission(c, "aero")
        c.parts.rows[3][0].condition = 47
        c.register()
        run = TimedRun(self.practice, 331, **c.season.race_options())
        self.assertEqual(run.wings, c.aero.wings)
        self.assertLess(run.cars[0].wing.rear_force(55), run.cars[1].wing.rear_force(55))
        self.assertGreater(run.cars[0].wing.drag(55), run.cars[1].wing.drag(55))
