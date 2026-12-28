"""GP1's six live chassis, four tyre contact patches and stationary fuel use."""

import json
import unittest
from types import SimpleNamespace

from downforce.contact_data import footprints
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import Stint
from downforce.strategy import ENTRY, Stop
from downforce.suspension import factory
from downforce.timed_runs import TimedRun
from downforce.vehicle import Car
from tests.campaign_fixture import ASSETS, campaign


class CampaignWheelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.season = campaign().season
        cls.practice = Practice(cls.season.circuit(ASSETS))

    def grid(self):
        season = self.season
        return GrandPrix(
            self.practice, 3, season.round_seed(), weather="rain", reliability="off",
            **season.race_options(),
        )

    def test_all_six_platforms_move_and_resume(self):
        s = self.season
        q = TimedRun(self.practice, s.round_seed(), qualifying=True, **s.race_options())
        gp = self.grid()
        for session in (q, gp):
            self.assertEqual(len(session.cars), 6)
            for car in session.cars:
                self.assertEqual(car.suspension.setup, factory(car.floor))
        for _ in range(gp.countdown + 115):
            gp.step()
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        self.assertEqual(len(data["suspension"]), 6)
        self.assertTrue(all(any(row["motion"]) for row in data["suspension"]))
        resumed = self.grid()
        restore(resumed, data)
        self.assertEqual(snapshot(resumed), data)
        for _ in range(90):
            gp.step()
            resumed.step()
        self.assertEqual(snapshot(gp), snapshot(resumed))

        data["suspension"][-1]["motion"][0] = 99.0
        before = snapshot(resumed)
        with self.assertRaises(ValueError):
            restore(resumed, data)
        self.assertEqual(before, snapshot(resumed))

    def test_one_wheel_crosses_standing_water_and_clears_only_its_path(self):
        gp = self.grid()
        rain, car, tyre = gp.weather, gp.cars[0], gp.stints[0]
        car.heading = 0
        car.vx, car.vy = 55, 0
        car.x = round(car.x * rain.scale) / rain.scale
        car.y = round(car.y * rain.scale) / rain.scale
        x, y = footprints(car)[0]
        i, j = int(y * rain.scale), int(x * rain.scale)
        rain.grid.fill(0)
        rain.grid[i, j] = rain.grid[i, j+1] = 1
        tyre.sample_water(rain, car, car.speed)
        tyre.apply(car)
        self.assertEqual(tyre.film, (1, 0, 0, 0))
        self.assertEqual(tyre.water, .25)
        self.assertTrue(tyre.aquaplaning)
        self.assertGreater(tyre.lift[0], 0)
        self.assertEqual(tyre.lift[1:], (0, 0, 0))
        self.assertLess(car.tread_grip[0], min(car.tread_grip[1:]))
        rain.pass_car(car)
        self.assertLess(rain.water_at(x, y), 1)
        self.assertEqual(rain.grid[i, j+1], 1)
        tyre.sample_water(rain, car, 5)
        self.assertFalse(tyre.aquaplaning)
        self.assertFalse(any(tyre.lift))

    def test_local_surface_abrasion_stays_at_the_wheel_that_crossed_it(self):
        def wear(bump):
            road = SimpleNamespace(
                length=1000, grip_at=lambda x, y: 1.0, surface_at=lambda x, y: 1,
                bump_at=lambda x, y: bump if x > 20 and y < 20 else 0,
            )
            car = Car(20, 20, 0)
            car.vx, car.rpm = 25, 7350
            driver = SimpleNamespace(gas=.22)
            stint = Stint(1, 10)
            for _ in range(120):
                stint.step(car, road, driver, 1)
            return stint.tread.wear

        plain, local = wear(0), wear(.06)
        for i, (base, used) in enumerate(zip(plain, local, strict=True)):
            if i < 3:
                self.assertGreater(used, base)
            else:
                self.assertAlmostEqual(used, base, places=12)

    def test_grid_and_queue_consume_fuel_without_changing_the_pump_booking(self):
        gp = self.grid()
        stint, car = gp.stints[0], gp.cars[0]
        before = stint.fuel
        for _ in range(120):
            gp.step()
        self.assertLess(stint.fuel, before)
        self.assertEqual(stint.age, 0)
        self.assertGreater(gp.countdown, 0)
        gp.pits.schedule(0, [Stop(1, 1, 20)])
        gp.pits.free[0] = 13
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        self.assertGreater(visit.wait, 0)
        self.assertAlmostEqual(stint.fuel + visit.added, 20)
        for _ in range(120):
            stint.stationary(car, in_lane=True)
        expected = stint.fuel + visit.added
        gp.race.elapsed = visit.arrived + ENTRY + visit.wait + visit.service + .1
        gp.pits.tick()
        self.assertTrue(visit.fitted)
        self.assertAlmostEqual(stint.fuel, expected)
        self.assertLess(stint.fuel, 20)
        car.rpm = 0
        before = stint.fuel
        stint.stationary(car, in_lane=True)
        self.assertEqual(stint.fuel, before)
