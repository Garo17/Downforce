"""Wing orders through the live strategy sheet, pit clock and race save."""

import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce.aerodynamics import Wing
from downforce.damage import REPAIR_TIME, WING_JOBS
from downforce.grand_prix import GrandPrix
from downforce.pit_data import PitState, completed_wings
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop
from downforce.strategy_sheet import StrategySheet
from downforce.track import Track
from downforce.vehicle import Impact
from downforce.workshop import ALL_JOBS, controls

FRONT, REAR = WING_JOBS
PAIR = Wing(3, 2, 3)


class WingServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"
        cls.practice = Practice(Track(track))

    def race(self, wing=PAIR):
        return GrandPrix(self.practice, 6, 1967, weather="dry", wings=(wing,) * 6)

    def workshop(self, gp):
        desk = SimpleNamespace(gp=gp, forecast=gp.weather.forecast, laps=gp.laps, reliability=gp.reliability.mode)
        editor = StrategySheet(desk)
        editor.action("repairs")
        return editor

    def test_orders_depend_on_the_end_fitted_and_can_be_toggled_independently(self):
        front = f"repair-{ALL_JOBS.index(FRONT)}"
        rear = f"repair-{ALL_JOBS.index(REAR)}"
        gp = self.race()
        editor = self.workshop(gp)
        self.assertTrue({front, rear} <= {row[0] for row in controls(editor)})
        for action in (rear, front, rear):
            editor.action(action)
        self.assertEqual(editor.selected.repairs, (FRONT,))
        editor.action("fix-now")
        self.assertTrue(editor.save())
        self.assertEqual(gp.pits.plans[0][0].repairs, (FRONT,))
        rear_only = self.race(Wing(1, 0, 2))
        commands = {row[0] for row in controls(self.workshop(rear_only))}
        self.assertIn(rear, commands)
        self.assertNotIn(front, commands)
        with self.assertRaisesRegex(ValueError, "wing fitted"):
            rear_only.pits.schedule(0, [Stop(1, None, 0, repairs=(FRONT,))])

    def test_mixed_stop_restores_each_wing_and_resumes_on_the_same_job(self):
        gp = self.race()
        health, car = gp.health[0], gp.cars[0]
        health.damage.update({FRONT: 0.65, REAR: 1.0, "Front": 0.45})
        health.apply(car)
        self.assertLess(car.front_wing_factor, 1)
        self.assertEqual(car.rear_wing_factor, 0)
        gp.pits.schedule(0, [Stop(1, 2, 0, repairs=(FRONT, REAR))])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        self.assertEqual(visit.repair_seconds, 32)
        gp.race.elapsed = ENTRY + REPAIR_TIME[FRONT] + 2
        gp.pits.tick()
        pit = PitState.sample(visit, 7)
        self.assertEqual(pit.repair, REAR)
        self.assertEqual(completed_wings(visit, pit.service_age), (FRONT,))

        resumed = self.race()
        restore(resumed, snapshot(gp))
        visit = resumed.pits.visits[0]
        self.assertEqual(PitState.sample(visit, 7), pit)
        self.assertEqual(resumed.cars[0].rear_wing_factor, 0)
        resumed.race.elapsed = ENTRY + visit.service + 0.1
        resumed.pits.tick()
        self.assertTrue(visit.fitted)
        self.assertEqual(resumed.health[0].damage[FRONT], 0)
        self.assertEqual(resumed.health[0].damage[REAR], 0)
        self.assertEqual(resumed.health[0].damage["Front"], 0.45)
        self.assertEqual(resumed.cars[0].wing, car.wing)
        self.assertEqual(resumed.cars[0].rear_wing_factor, 1)

    def test_impact_and_service_keep_wing_and_suspension_damage_separate(self):
        gp = self.race()
        gp.reliability.impact(0, Impact(12, "front", "left"))
        health, car = gp.health[0], gp.cars[0]
        self.assertGreater(health.damage[FRONT], 0)
        self.assertEqual(health.damage[REAR], 0)
        before = health.damage[FRONT]
        health.service(car, ("Front",), False, 1)
        self.assertEqual(health.damage[FRONT], before)
        health.damage[REAR] = 0.4
        health.service(car, (FRONT,), False, 1)
        self.assertEqual(health.damage[REAR], 0.4)
        self.assertEqual(car.front_wing_factor, 1)
        self.assertLess(car.rear_wing_factor, 1)

    def test_checkpoint_from_before_wing_damage_starts_with_healthy_wings(self):
        gp = self.race()
        gp.health[0].damage["Rear"] = 0.33
        gp.health[0].repairs.append((1, ("Front",)))
        state = snapshot(gp)
        for row in state["health"]:
            del row["legacy_wing_laps"]
            for field in ("damage", "warned"):
                for part in WING_JOBS:
                    del row[field][part]
        resumed = self.race()
        restore(resumed, state)
        self.assertEqual(resumed.health[0].damage["Rear"], 0.33)
        self.assertEqual(resumed.health[0].damage[REAR], 0)
        self.assertEqual(resumed.health[0].legacy_wing_laps, [1])
