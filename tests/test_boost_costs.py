"""Turbo mixture, tank endurance, temperature and component fatigue."""

import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from downforce.boost import LARGE, RACE, SMALL
from downforce.damage import Fault
from downforce.engine_specs import V12
from downforce.grand_prix import GrandPrix
from downforce.neural import DT, Driver
from downforce.practice import Practice
from downforce.stint import (
    BOOST_LIMIT,
    CAPACITY,
    COOLING_LIMIT,
    FUEL_PER_BAR,
    Stint,
    burn_rate,
)
from downforce.strategy import Stop, load_for, suggestions
from downforce.strategy_sheet import StrategySheet
from downforce.track import LapTimer, Track
from downforce.vehicle import Car
from downforce.weather import Forecast

ENGINE = replace(V12, turbo=RACE)
STRAIGHT = SimpleNamespace(
    length=1000,
    grip_at=lambda x, y: 1.0,
    bump_at=lambda x, y: 0.0,
    surface_at=lambda x, y: 1,
)


class FuelTests(unittest.TestCase):
    def test_boost_penalty_stops_on_lift_and_idling_still_uses_fuel(self):
        # A loaded dynamometer holds the same speed, gear and throttle
        # while the actual compressor builds pressure in the driven car.
        c = Car(0, 0, 0)
        c.fit_engine(ENGINE)
        c.gear, c.vx = 4, 60
        driver = SimpleNamespace(gas=1)
        stint = Stint(0, 10)
        stint.apply(c)

        def tick():
            c._drive(DT, c.vx, driver.gas)
            baseline = 1 + 0.25 * (driver.gas - 0.22) + 0.12 * (c.rpm / 10000 - 0.735)
            before = stint.fuel
            stint.step(c, STRAIGHT, driver, 1)
            return (before - stint.fuel) / (baseline * DT * c.vx / STRAIGHT.length)

        self.assertAlmostEqual(tick(), 1, places=3)
        for _ in range(240):
            rate = tick()
        self.assertGreater(rate, 1.2)
        self.assertAlmostEqual(rate, 1 + FUEL_PER_BAR * c.turbo.boost)
        driver.gas = 0
        self.assertAlmostEqual(tick(), 1)
        self.assertGreater(c.turbo.boost, 0.5)
        c.vx = 0
        c.rpm = c.IDLE_RPM
        stationary = stint.fuel
        stint.step(c, STRAIGHT, driver, 1)
        self.assertAlmostEqual(stationary - stint.fuel, .00045 * DT, places=10)
        c.rpm = 0
        stationary = stint.fuel
        stint.step(c, STRAIGHT, driver, 1)
        self.assertEqual(stint.fuel, stationary)

    def test_lean_reduces_boost_and_measured_consumption_on_the_same_pull(self):
        def run(mixture):
            car = Car(0, 0, 0)
            car.fit_engine(ENGINE)
            car.gear, car.vx = 4, 60
            s = Stint(1, 10, mixture=mixture)
            s.apply(car)
            self.assertAlmostEqual(s.burn, burn_rate(1, mixture, RACE))
            driver = SimpleNamespace(gas=1)
            for _ in range(480):
                car._drive(DT, car.vx, driver.gas)
                s.step(car, STRAIGHT, driver, 1)
            return car.turbo.boost, 10 - s.fuel, s.burn

        lean, standard, rich = (run(m) for m in range(3))
        self.assertLessEqual(lean[0], BOOST_LIMIT[0] * RACE.boost)
        self.assertGreater(standard[0], lean[0])
        for k in (1, 2):
            self.assertLess(lean[k], standard[k])
            self.assertLess(standard[k], rich[k])

    def test_pre_race_reserve_presets_and_draft_edits_respect_the_fitted_unit(self):
        high = replace(LARGE, boost=3.0)
        for mode in ("dry", "rain", "showers"):
            fc = Forecast(mode, 1967, 50, 34)
            for turbo in (SMALL, RACE, LARGE, high):
                for rows in suggestions(50, fc, turbo):
                    for j, row in enumerate(rows):
                        end = rows[j + 1].lap if j + 1 < len(rows) else 50
                        self.assertLessEqual(row.fuel, CAPACITY)
                        self.assertGreater(
                            row.fuel, (end - row.lap) * burn_rate(1, 1, turbo)
                        )
        forecast = Forecast("dry", 1967, 50, 34)
        desk = SimpleNamespace(
            team_engine=ENGINE,
            forecast=forecast,
            gp=None,
            laps=50,
            mixes=[1, 1],
            plans=suggestions(50, forecast, RACE),
        )
        sheet = StrategySheet(desk)
        sheet.action("preset-0")
        self.assertGreater(sheet.selected.fuel, load_for(25))
        self.assertEqual(sheet.selected.fuel, load_for(25, 1, RACE))
        sheet.action("mix-0")
        sheet.action("fill")
        self.assertEqual(sheet.selected.fuel, load_for(25, 0, RACE))
        self.assertFalse(sheet.preview()[2])
        self.assertEqual(desk.mixes, [1, 1])


class TurboRaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        cls.practice.run()

    def race(self):
        return GrandPrix(
            self.practice, 20, 1967, team_engine=ENGINE, reliability="trial"
        )

    def test_live_estimate_converges_to_a_measured_neural_lap(self):
        gp = self.race()
        car = Car(*gp.track.spawn)
        car.fit_engine(ENGINE)
        stint = Stint(0, gp.stints[0].fuel)
        stint.apply(car)
        timer, driver = LapTimer(gp.track), Driver(self.practice.road)
        before = stint.fuel
        self.assertEqual(before, load_for(20, 1, RACE))
        peak = 0
        for _ in range(120 * 65):
            prev = car.x, car.y
            driver.pace = 0.98 * stint.pace_factor
            car.step(DT, *driver.controls(car), gp.track)
            stint.step(car, gp.track, driver, 1)
            peak = max(peak, car.turbo.boost)
            timer.step(prev, (car.x, car.y), DT)
            if timer.laps:
                break
        self.assertEqual(timer.laps, 1)
        self.assertGreater(peak, 0.2)
        self.assertAlmostEqual(before - stint.fuel, stint.burn, delta=0.08)
        self.assertGreater(before, 20 * (before - stint.fuel))

    def test_boost_load_heats_the_engine_and_forced_cooling_limits_charge(self):
        gp = self.race()
        a, b = gp.cars[:2]
        a.turbo.step(4, 0.98, 1)
        for _ in range(300):
            gp._temperature()
        self.assertGreater(gp.temperature[0], gp.temperature[1] + 4)
        gp.temperature[0] = 111
        gp._temperature()
        self.assertTrue(gp.cooling[0])
        self.assertEqual(a.cooling_limit, COOLING_LIMIT)
        gp.pits.mix(0, 2)
        self.assertEqual(a.cooling_limit, COOLING_LIMIT)
        for _ in range(150):
            a._drive(DT, 26, 1)
        self.assertLessEqual(a.turbo.boost, RACE.boost * (COOLING_LIMIT + 0.01))
        self.assertEqual(b.cooling_limit, 1.0)
        gp.temperature[0] = 93
        gp._temperature()
        self.assertFalse(gp.cooling[0])
        self.assertEqual(a.cooling_limit, 1.0)

    def test_pressure_accelerates_fatigue_and_faults_and_repair_resets_wear(self):
        for part in ("Engine", "Clutch"):
            gp = self.race()
            hot, cold = gp.health[:2]
            gp.cars[0].turbo.step(4, 0.96, 1)
            for i, car in enumerate(gp.cars[:2]):
                gp.health[i].fault = Fault(part, "Part", 2)
                car.vx, car.vy, car.rpm = 32, 0, 8400
                for _ in range(120):
                    gp.reliability._wear(i)
            self.assertGreater(hot.damage[part], cold.damage[part])
            self.assertGreater(hot.fault.stress, cold.fault.stress)
            self.assertEqual(hot.damage["Brakes"], cold.damage["Brakes"])
            gp.pits._arrive(0, Stop(1, 0, 10, repairs=(part,)))
            self.assertEqual(gp.cars[0].turbo.boost, 0)
            self.assertEqual(gp.cars[0].turbo.stress, 0)
            gp.race.elapsed = 35
            gp.pits.tick()
            self.assertEqual(hot.damage[part], 0)
            self.assertIsNone(hot.fault)
