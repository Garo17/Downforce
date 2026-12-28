"""Tyre, mixture and fuel-load behaviour, including a neural-driver check."""

import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce.neural import DT, Driver, Road
from downforce.stint import CAPACITY, LIFE, WET, Stint, burn_rate
from downforce.track import LapTimer, Track
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack


class StintTests(unittest.TestCase):
    def test_independent_loads_acceleration_braking_and_grip(self):
        track = FlatTrack()
        light, full = Car(10, 50, 0), Car(10, 80, 0)
        Stint(1, 1).apply(light)
        loaded = Stint(1, CAPACITY)
        loaded.apply(full)
        mass = full.MASS
        loaded.apply(full)
        self.assertEqual(full.MASS, mass)
        self.assertGreater(full.MASS, light.MASS)
        self.assertGreater(full.YAW_INERTIA, light.YAW_INERTIA)
        self.assertLess(full.TYRE_GRIP, light.TYRE_GRIP)
        self.assertEqual(Car(50, 50, 0).MASS, 600.0)
        for c in (light, full):
            for _ in range(180):
                c.step(DT, 0.45, 0, 0, track)
        self.assertGreater(light.speed, full.speed)
        for c in (light, full):
            c.vx = 24
            for _ in range(120):
                c.step(DT, 0, 0.5, 0, track)
        self.assertGreater(full.speed, light.speed)

    def test_fuel_only_and_fresh_set(self):
        s = Stint(2, 9, 0, 2)
        s.wear, s.temp, s.age = 0.75, 97, 7.5
        s.service(None, CAPACITY + 5, 1)
        self.assertEqual(s.fuel, CAPACITY)
        self.assertEqual((s.compound, s.setup, s.wear, s.temp, s.age), (2, 0, 0.75, 97, 7.5))
        s.service(0, 5, 2)
        self.assertEqual((s.compound, s.setup, s.mixture), (0, 2, 2))
        self.assertEqual(s.fuel, CAPACITY)
        self.assertEqual(s.wear, 0)
        self.assertEqual(s.age, 0)
        self.assertLess(s.temp, 97)

    def test_degradation_and_mixture_response(self):
        s = Stint(1, 2)
        fresh, cold = s.life, s.pace_factor
        s.temp = 88
        optimal = s.pace_factor
        self.assertGreater(optimal, cold)
        s.temp = 115
        self.assertLess(s.pace_factor, optimal)
        s.temp, s.wear = 88, 0.95
        self.assertLess(s.life, fresh * 0.1)
        self.assertLess(s.pace_factor, cold)
        car = Car(10, 40, 0)
        s.mixture = 0
        s.apply(car)
        lean = car.POWER, s.burn, s.heat_delta
        s.mixture = 2
        s.apply(car)
        self.assertLess(lean[0], car.POWER)
        self.assertLess(lean[1], s.burn)
        self.assertLess(lean[2], s.heat_delta)
        self.assertEqual(s.burn, burn_rate(1, 2))

    def test_wear_and_fuel_under_controlled_loads(self):
        # Follow the same one-lap velocity trace for each run, isolating
        # pressure, driver inputs, surface roughness and pace from lap time.
        def run(pressure=1, pace=1, throttle=0.22, bump=0.0, slip=0.0):
            course = SimpleNamespace(
                length=1000,
                grip_at=lambda x, y: 1.0,
                bump_at=lambda x, y: bump,
                surface_at=lambda x, y: 1,
            )
            car = Car(10, 40, 0)
            car.vx, car.rpm, car.slip = 25, 7350, slip
            driver = SimpleNamespace(gas=throttle)
            s = Stint(1, 10, pressure)
            for _ in range(4800):
                s.step(car, course, driver, pace)
            return s

        std = run()
        self.assertAlmostEqual(std.age, 1)
        self.assertAlmostEqual(std.fuel, 9)
        self.assertGreater(run(pressure=0).wear, run(pressure=2).wear)
        self.assertGreater(run(bump=0.1).wear, std.wear)
        self.assertGreater(run(slip=0.4).wear, std.wear)
        self.assertLess(run(throttle=0.7).fuel, std.fuel)
        save, push = run(pace=0), run(pace=2)
        self.assertGreater(save.fuel, push.fuel)
        self.assertLess(save.wear, push.wear)
        self.assertLess(save.temp, push.temp)

    def test_empty_tank_has_no_drive_power(self):
        s = Stint(1, 0)
        car = Car(50, 50, 0)
        s.apply(car)
        track = FlatTrack()
        for _ in range(240):
            car.step(DT, 1, 0, 0, track)
        self.assertEqual(car.speed, 0)
        s.service(None, 5, 1)
        s.apply(car)
        car.step(DT, 1, 0, 0, track)
        self.assertGreater(car.speed, 0)

    def test_neural_laps_match_reference_lives(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        road = Road(track)
        times = []
        for compound, life in enumerate(LIFE[:WET]):
            car = Car(*track.spawn)
            timer = LapTimer(track)
            driver = Driver(road)
            s = Stint(compound, CAPACITY)
            s.apply(car)
            for _ in range(120 * 60):
                old = car.x, car.y
                driver.pace = 0.98 * s.pace_factor
                car.step(DT, *driver.controls(car), track)
                s.step(car, track, driver, 1)
                timer.step(old, (car.x, car.y), DT)
                self.assertFalse(car.contact or timer.invalid)
                if timer.laps:
                    break
            self.assertEqual(timer.laps, 1)
            self.assertAlmostEqual(s.wear * life, 1, delta=0.08)
            self.assertAlmostEqual(CAPACITY - s.fuel, 1, delta=0.06)
            times.append(timer.last)
        self.assertGreater(times[0], times[1])
        self.assertGreater(times[1], times[2])
