"""Check crossover, cooling, water displacement and wet running on a real circuit."""

import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce.neural import DT, Driver, Road
from downforce.stint import CAPACITY, LIFE, WET, Stint, tyre_wear_factor
from downforce.track import LapTimer, Track
from downforce.vehicle import Car


class WetTyreTests(unittest.TestCase):
    def test_crossover_changes_vehicle_and_driver(self):
        car = Car(10, 40, 0)
        for compound in range(WET):
            slick = Stint(compound, 16)
            wet = Stint(WET, 16)
            for water in (0.0, 0.45):
                faster, slower = (wet, slick) if water else (slick, wet)
                faster.set_water(water, 23)
                slower.set_water(water, 23)
                faster.apply(car)
                grip = car.TYRE_GRIP
                slower.apply(car)
                self.assertGreater(grip, car.TYRE_GRIP)
                self.assertGreater(faster.pace_factor, slower.pace_factor)
                self.assertEqual(faster.burn, slower.burn)

    def test_speed_film_tread_and_change_in_the_pits(self):
        s = Stint(1, 20)
        car = Car(10, 40, 0)
        s.set_water(1.2, 18)
        s.apply(car)
        slow_grip = car.TYRE_GRIP
        self.assertEqual(s.water, 1)
        self.assertFalse(s.aquaplaning)
        s.set_water(1.0, 36)
        s.apply(car)
        self.assertTrue(s.aquaplaning)
        self.assertLess(car.TYRE_GRIP, slow_grip)
        s.service(WET, 0, 1)
        self.assertEqual(s.water, 1)
        self.assertFalse(s.aquaplaning)
        s.wear = 0.9
        s.set_water(1.0, 36)
        self.assertTrue(s.aquaplaning)
        s.service(None, 24, 2)
        self.assertEqual(s.wear, 0.9)
        self.assertTrue(s.aquaplaning)
        s.set_water(-0.3, 60)
        self.assertEqual(s.water, 0)
        self.assertFalse(s.aquaplaning)

    def test_drying_line_overheats_and_wears_tread(self):
        car = Car(10, 40, 0)
        car.vx, car.rpm, car._lat_g = 25, 7350, 0.9
        course = SimpleNamespace(
            length=1000,
            grip_at=lambda x, y: 1.0,
            bump_at=lambda x, y: 0.0,
            surface_at=lambda x, y: 1,
        )
        driver = SimpleNamespace(gas=0.22)
        tyre = Stint(WET, 10)
        for water in (0.7, 0.0):
            tyre.set_water(water, car.vx)
            initial_life = (1 - tyre.wear) * LIFE[WET] / tyre_wear_factor(WET, water)
            self.assertAlmostEqual(tyre.life, initial_life)
            for _ in range(4800):
                tyre.step(car, course, driver, 1)
            if water:
                wet_temp, wet_wear = tyre.temp, tyre.wear
        self.assertGreater(tyre.temp, wet_temp + 30)
        self.assertGreater(tyre.wear - wet_wear, wet_wear * 3)
        self.assertAlmostEqual(tyre.fuel, 8)
        self.assertAlmostEqual(tyre.age, 2)

    def run_lap(self, track, stint, water=0.9, push=False):
        car = Car(*track.spawn)
        driver = Driver(Road(track))
        timer = LapTimer(track)
        for tick in range(120 * 130):
            old = car.x, car.y
            if tick % 12 == 0:
                stint.set_water(water, car.speed)
                stint.apply(car)
                driver.pace = (1.04 if push else 0.98) * stint.pace_factor
            car.step(DT, *driver.controls(car), track)
            stint.step(car, track, driver, 2 if push else 1)
            timer.step(old, (car.x, car.y), DT)
            self.assertFalse(car.contact or timer.invalid)
            if timer.laps:
                return timer.last
        self.fail("Driver did not complete a wet lap")

    def test_neural_driver_on_a_saturated_lap(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        wet = Stint(WET, CAPACITY)
        slick = Stint(1, CAPACITY)
        self.assertLess(self.run_lap(track, wet), self.run_lap(track, slick))
        for stint in (wet, slick):
            self.assertAlmostEqual(CAPACITY - stint.fuel, 1, delta=0.06)
        self.assertAlmostEqual(wet.wear * LIFE[WET], 1, delta=0.08)

    def test_exhausted_slick_can_return_to_the_pits_in_heavy_rain(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Mizuki.png")
        slick = Stint(2, CAPACITY)
        slick.wear = 0.92
        self.run_lap(track, slick, water=1.0, push=True)
        self.assertEqual(slick.wear, 1)
