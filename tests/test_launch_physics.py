"""Physical launch, reaction, traffic and telemetry on the six-car grid."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.launch import Launch, LaunchPlan, lane
from downforce.practice import Practice
from downforce.track import Track


def step(gp, ticks):
    for _ in range(ticks):
        gp.step()


class LaunchPhysics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def race(self, **options):
        options.setdefault("order", list(range(6)))
        return GrandPrix(self.practice, 3, 1967, **options)

    def test_instructions_are_bounded_and_immutable(self):
        raw = LaunchPlan(2, 8500, 70).to_dict()
        self.assertEqual(LaunchPlan.from_dict(raw), LaunchPlan(2, 8500, 70))
        for edit in (
            {"style": True}, {"style": 3}, {"rpm": 5100}, {"rpm": 2750},
            {"rpm": 8750}, {"bite": 64}, {"bite": 75}, {"bite": 50.0}, {"extra": 0},
        ):
            self.assertRaises(ValueError, LaunchPlan.from_dict, {**raw, **edit})
        self.assertRaises(ValueError, self.race, launch_plans=(LaunchPlan(),))

    def test_rolls_are_driver_specific_and_do_not_touch_the_race_rng(self):
        a = self.race()
        b = self.race(order=list(reversed(range(6))))
        self.assertEqual([r.reaction for r in a.launch.rows], [r.reaction for r in b.launch.rows])
        self.assertNotEqual(a.launch.rows[0].lane, b.launch.rows[0].lane)
        self.assertGreater(a.launch.rows[0].grip, b.launch.rows[0].grip)
        state = a.rng.getstate()
        before = a.launch.to_dict()["rows"]
        for style in (0, 2, 1):
            a.launch.set_plan(a, 0, LaunchPlan(style))
            self.assertEqual(a.launch.to_dict()["rows"][1:], before[1:])
        self.assertEqual(a.launch.to_dict()["rows"], before)
        self.assertEqual(a.rng.getstate(), state)

    def test_grid_revs_hold_until_reaction_and_preserve_fitted_bite(self):
        gp = self.race(gear_setup=(GearSetup(bite=55), GearSetup(bite=45)))
        car = gp.cars[0]
        self.assertEqual([r.plan.bite for r in gp.launch.rows[:2]], [55, 45])
        start = car.x, car.y
        car.clutch.bite = 60
        step(gp, 360)
        row = gp.launch.rows[0]
        self.assertEqual(row.plan.bite, 60)
        self.assertEqual((gp.steps, gp.race.elapsed), (0, 0))
        self.assertLess(abs(car.rpm - row.plan.rpm), 130)
        self.assertFalse(gp.launch.set_plan(gp, 0, LaunchPlan()))
        step(gp, round(row.reaction * 120))
        self.assertEqual((car.x, car.y), start)
        self.assertEqual(car.clutch.engagement, 0)
        step(gp, 4)
        self.assertGreater(car.speed, 0)
        self.assertGreater(car.clutch.slip, 0)

    def test_early_release_moves_only_one_car_before_green(self):
        gp = self.race(launch_plans=(LaunchPlan(), LaunchPlan(2, 6000, 55)))
        start = [(car.x, car.y) for car in gp.cars]
        step(gp, 360)
        self.assertEqual([r.jump for r in gp.launch.rows], [False, True] + [False] * 4)
        for i, car in enumerate(gp.cars):
            self.assertEqual((car.x, car.y) == start[i], i != 1)
        self.assertLess(gp.launch.rows[1].reaction, 0)
        self.assertGreater(gp.cars[1].speed, 0)
        self.assertLess(gp.cars[1].x - start[1][0], 0.25)
        self.assertFalse(any(t.active for t in gp.race.timers))
        self.assertEqual(gp.pack.ticks, 0)

    def test_hot_launch_and_soft_launch_use_wheel_demand_and_plate_heat(self):
        hot = self.race(launch_plans=(LaunchPlan(2, 8250, 70), LaunchPlan()))
        soft = self.race(launch_plans=(LaunchPlan(0, 4000, 40), LaunchPlan()))
        for gp in hot, soft:
            step(gp, 600)
            self.assertEqual(gp.contacts, 0)
        self.assertLess(hot.launch.rows[0].reaction, soft.launch.rows[0].reaction)
        self.assertGreater(hot.launch.rows[0].spin, soft.launch.rows[0].spin)
        self.assertGreater(hot.cars[0].clutch.temperature, soft.cars[0].clutch.temperature)
        self.assertGreater(hot.cars[0].clutch.wear, soft.cars[0].clutch.wear)

    def test_bog_stall_starter_and_failures_off(self):
        plans = LaunchPlan(1, 3000, 70), LaunchPlan()
        for reliability, stalls in (("normal", True), ("off", False)):
            gp = self.race(launch_plans=plans, reliability=reliability)
            step(gp, 480)
            row = gp.launch.rows[0]
            self.assertTrue(row.bogged)
            self.assertEqual(row.stalled, stalls)
            self.assertEqual(gp.cars[0].clutch.stalled, stalls)
            step(gp, 230)
            self.assertFalse(gp.cars[0].clutch.stalled)
            self.assertFalse(gp.pack.drivers[0].reversing)
            self.assertGreater(gp.cars[0].speed, 0)

    def test_narrow_grid_and_rain(self):
        slots = [SimpleNamespace(x=x, y=0, heading=0) for x in (0, -6, -12, -18, -24, -30)]
        self.assertEqual({lane(None, k, slots) for k in range(6)}, {"Centre"})
        dry, rain = self.race(), self.race(weather="rain")
        self.assertGreater(dry.launch.rows[0].grip, rain.launch.rows[0].grip)
        self.assertLess(dry.launch.rows[1].grip, rain.launch.rows[1].grip)
        step(dry, 240 + 360)
        step(rain, 240 + 360)
        self.assertGreater(dry.cars[0].speed, rain.cars[0].speed)

    def test_high_and_low_first_ratios_are_respected_and_traces_survive_reload(self):
        pair = GearSetup(final=460), GearSetup(final=270)
        gp = self.race(gear_setup=pair)
        step(gp, 360 + 660)
        self.assertGreater(gp.cars[0].gear, 1)
        self.assertGreater(gp.cars[1].speed, 0)
        self.assertIsNotNone(gp.launch.rows[0].time100)
        raw = json.loads(json.dumps(gp.launch.to_dict(), allow_nan=False))
        self.assertEqual(Launch.from_dict(raw, gp, countdown=0).to_dict(), raw)
        for edit in (
            {"reaction": 0.1}, {"nerves": 0}, {"spin": float("nan")}, {"jump": 0},
            {"jump": True}, {"lane": "Dirty"}, {"time100": -1}, {"grip": True},
        ):
            bad = {**raw, "rows": [{**raw["rows"][0], **edit}, *raw["rows"][1:]]}
            self.assertRaises(ValueError, Launch.from_dict, bad, gp, countdown=0)

    def test_legacy_grid_keeps_idle_and_immediate_neural_control(self):
        gp = self.race()
        gp.launch = Launch(gp, legacy=True)
        step(gp, 360)
        self.assertTrue(all(c.rpm == c.IDLE_RPM for c in gp.cars))
        self.assertFalse(gp.launch.armed)
        step(gp, 7)
        self.assertTrue(all(c.speed > 0 for c in gp.cars))
