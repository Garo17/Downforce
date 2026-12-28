"""Physical brake work, condition, driver decisions and continuity across a GP."""

import json
import math
import unittest
from pathlib import Path

from downforce.brakes import Brakes, material_for
from downforce.career import Career
from downforce.engineering import Design
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight, cool, stop


class BrakeRigTests(unittest.TestCase):
    def test_stopping_distance_and_mass(self):
        warm, cold, faded = stop(160), stop(20), stop(600)
        self.assertLess(warm.x, cold.x)
        self.assertGreater(faded.x, 1.25 * warm.x)
        heavy = stop(160, mass=660)
        self.assertGreater(heavy.x, warm.x)
        self.assertGreater(sum(heavy.brakes.pad_wear), sum(warm.brakes.pad_wear))
        self.assertGreater(warm.brakes.temperature[0], warm.brakes.temperature[2])
        self.assertGreater(
            sum(warm.brakes.disc_wear), sum(stop(160, speed=30).brakes.disc_wear)
        )

    def test_cooling_and_conduction(self):
        self.assertLess(cool(35, 1), cool(35, 0))
        self.assertLess(cool(35, 0), cool(0, 0))
        b = Brakes()
        b.step(DT, (59000, 0, 0, 0))
        self.assertGreater(b.temperature[0], 20)
        self.assertEqual(b.temperature[1:], [20] * 3)
        b.step(DT)
        self.assertGreater(b.rim[0], b.rim[1])
        self.assertGreater(b.pad_wear[0], b.disc_wear[0])
        self.assertFalse(any(b.pad_wear[1:]))
        b.step(DT, ambient=35)
        self.assertGreater(b.temperature[1], 20)

    def test_hot_side_loses_bite_and_opposite_front_can_lock(self):
        def brake(left):
            car = Car(0, 0, 0)
            car.vx, car.gear = 30, 0
            b = car.brakes = Brakes()
            b.temperature[:] = [left, 200, 200, 200]
            b.refresh()
            car.step(DT, 0, 0.53, 0, Straight())
            return car

        normal, hot = brake(200), brake(780)
        self.assertLess(abs(normal.wheels[1].longitudinal), 1)
        self.assertGreater(abs(hot.wheels[1].longitudinal), 1)
        self.assertLess(
            abs(hot.wheels[0].longitudinal), abs(normal.wheels[0].longitudinal)
        )
        self.assertGreater(hot.speed, normal.speed)
        self.assertNotEqual(hot.yaw_rate, 0)
        self.assertGreater(hot.brakes.glow[0], 0)
        self.assertFalse(any(hot.brakes.glow[1:]))

    def test_thermal_shock_and_permanent_failure(self):
        dry, wet, safe = Brakes(), Brakes(), Brakes()
        for b in (dry, wet, safe):
            b.temperature[1] = 1080
            b.step(DT, water=float(b is wet), failures=b is not safe)
        self.assertGreater(wet.crack[1], dry.crack[1])
        self.assertGreater(dry.crack[1], 0)
        self.assertFalse(any(safe.crack))
        self.assertGreater(safe.fade[1], 0)
        for _ in range(500):
            dry.step(DT)
        self.assertTrue(dry.failed)
        self.assertFalse(any(dry.efficiency))
        dry.temperature[:] = [200] * 4
        dry.refresh()
        self.assertTrue(dry.failed)

    def test_historical_material_window_and_development_cost(self):
        self.assertEqual(material_for(1967, 8), "Iron")
        self.assertEqual(material_for(1971, 0), "Steel")
        self.assertEqual(material_for(1977, 7), "Carbon")
        self.assertEqual(material_for(1984, 0), "Carbon")
        iron, carbon = Brakes(), Brakes("Carbon")
        self.assertLess(carbon.efficiency[0], iron.efficiency[0])
        for b in iron, carbon:
            b.temperature[:] = [650] * 4
            b.step(DT, (55000,) * 4)
        self.assertGreater(carbon.efficiency[0], iron.efficiency[0])
        self.assertLess(carbon.pad_wear[0], iron.pad_wear[0])
        c = Career(1967, "Beacon", 1, 0)
        for year, extra in ((1967, 0), (1970, 12), (1983, 32)):
            c.market.year = year
            self.assertEqual(c.price("reliability"), 36 + extra)
        before = c.funds
        c.develop("reliability")
        self.assertEqual(before - c.funds, 68)
        self.assertEqual(material_for(c.year, c.designs[0].reliability), "Carbon")


class BrakeRaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        cls.practice.run()

    def race(self, **kwargs):
        return GrandPrix(self.practice, 5, 1967, **kwargs)

    def test_materials_match_on_all_six_cars_through_the_weekend(self):
        entry = {
            "era": EraGrid(1981, False),
            "designs": (Design(reliability=3), Design(), Design()),
        }
        for run in (self.race(**entry), TimedRun(self.practice, 1967, True, **entry)):
            self.assertEqual(
                [c.brakes.material for c in run.cars], ["Carbon"] * 2 + ["Steel"] * 4
            )
            self.assertEqual(len({id(c.brakes) for c in run.cars}), 6)

    def test_warning_recovery_pit_cooling_and_heat_soak(self):
        gp = self.race()
        car = gp.cars[0]
        b = car.brakes
        b.temperature[0], b.rim[0] = 600, 155
        b.refresh()
        gp._temperature()
        self.assertIn("Brake fade", gp.board[0][1])
        gp._temperature()
        self.assertEqual(sum("Brake fade" in msg for _, msg, _ in gp.board), 1)
        s = gp.stints[0]
        for _ in range(1800):
            s.in_lane(car, climate=gp.climate)
        self.assertLess(b.temperature[0], 490)
        self.assertGreater(s.pressure.carcass[0], s.pressure.carcass[1])
        self.assertGreater(s.pressure.air[0], s.pressure.air[1])
        self.assertGreater(s.pressure.psi[0], s.pressure.psi[1])
        gp._temperature()
        self.assertIn("Brakes cooled", gp.board[0][1])

    def test_brake_job_clears_hardware_and_tyre_change_preserves_it(self):
        gp = self.race()
        for i in (0, 1):
            b = gp.cars[i].brakes
            b.pad_wear[0], b.disc_wear[1], b.crack[3] = 0.57, 0.28, 0.20
            b.temperature[1] = 600
            b.refresh()
            gp.reliability._wear(i)
            self.assertGreaterEqual(gp.health[i].damage["Brakes"], 0.57)
        gp.pits._arrive(0, Stop(1, None, 0, repairs=("Brakes",)))
        gp.pits._arrive(1, Stop(1, 1, 0))
        gp.race.elapsed = 60
        gp.pits.tick()
        self.assertFalse(gp.cars[0].brakes.damage)
        self.assertFalse(any(gp.cars[0].brakes.fade))
        self.assertEqual(gp.cars[1].brakes.damage, 0.57)
        self.assertEqual(gp.health[0].damage["Brakes"], 0)

    def test_rival_eases_off_and_boxes_for_a_cracked_disc(self):
        gp = self.race()
        car, driver = gp.cars[2], gp.pack.drivers[2]
        car.vx, car.vy = 45 * math.cos(car.heading), 45 * math.sin(car.heading)
        driver.ticks, driver.gas = 1, 1
        driver.command = (1, 0, 0)
        b = car.brakes
        b.temperature[2] = 690
        b.refresh()
        gp._orders()
        self.assertEqual(gp.pace[2], 0)
        self.assertLess(driver.controls(car)[0], 0.8)
        b.crack[2] = 0.08
        gp.race.timers[2].laps = 1
        gp.pits.crossing(2)
        self.assertIn("Brakes", gp.pits.visits[2].stop.repairs)

    def test_failure_retires_in_race_and_stops_timed_session(self):
        gp = self.race()
        gp.countdown = 0
        gp.cars[0].brakes.pad_wear[3] = 1.0
        gp.step()
        self.assertIn(0, gp.race.retired)
        self.assertEqual(gp.reasons[0], "Brake failure")
        run = TimedRun(self.practice, 1967, human=0)
        run.cars[0].brakes.crack[1] = 1.0
        run.step()
        self.assertNotIn(0, run.active)
        self.assertEqual(run.reasons[0], "Brake failure")

    def test_checkpoint_or_legacy_resume_and_atomic_validation(self):
        gp = self.race(weather="rain")
        gp.countdown = 0
        b = gp.cars[0].brakes
        b.temperature[1], b.crack[1], b.pad_wear[3] = 640, 0.12, 0.25
        b.refresh()
        for _ in range(24):
            gp.step()
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        other = self.race(weather="rain")
        restore(other, data)
        for _ in range(80):
            gp.step()
            other.step()
        self.assertEqual(snapshot(gp), snapshot(other))
        before = snapshot(other)
        for bad in ([], [0, True, 0, 0], [0, 0, 0, float("nan")], [0, 0, 0, -1]):
            data["brakes"][-1]["temperature"] = bad
            with self.assertRaises(ValueError):
                restore(other, data)
            self.assertEqual(before, snapshot(other))
        del data["brakes"]
        restore(other, data)
        self.assertEqual(other.cars[0].brakes.temperature, [other.climate.ambient] * 4)
        self.assertEqual(
            other.health[0].damage["Brakes"], data["health"][0]["damage"]["Brakes"]
        )
