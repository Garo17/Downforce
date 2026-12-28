"""Rubber follows wheel paths and affects force before the camera samples it."""

import math
import unittest
from pathlib import Path

import numpy as np

from downforce.evolution import Surface
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from downforce.vehicle import Car

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


class TrackEvolution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(ASSETS / "Goldstone.png")
        cls.practice = Practice(cls.track)

    def setUp(self):
        self.gp = GrandPrix(self.practice, 3, 1967)
        self.surface = self.gp.surface
        self.sky = self.gp.weather
        self.road = self.practice.road

    def car(self, braking=0):
        c = Car(*self.road.points[0], math.atan2(*self.road.tangent[0][::-1]))
        c.vx, c.vy = 30 * math.cos(c.heading), 30 * math.sin(c.heading)
        c.step(DT, 0, braking, 0, self.track)
        return c

    def test_no_deposit_from_start_lights_stopped_car_or_grass(self):
        for _ in range(360):
            self.gp.step()
        car = self.car()
        self.assertEqual(self.surface.pixels(), b"")
        car.vx = car.vy = 0
        self.surface.pass_car(car, 2, self.sky, DT * 4)
        car.x = car.y = -10
        car.vx = 30
        self.surface.pass_car(car, 2, self.sky, DT * 4)
        self.assertFalse(self.surface.grid.any())

    def test_compound_scatter_and_braking_follow_the_four_patches(self):
        slow, fast = self.surface, Surface(self.track)
        cruise = self.car()
        for track, compound in ((slow, 0), (fast, 2)):
            track.pass_car(cruise, compound, self.sky, DT * 4)
        self.assertGreater(fast.grid[:, :, 0].sum(), slow.grid[:, :, 0].sum())
        self.assertFalse(slow.grid[:, :, 2].any())
        self.assertFalse(np.any((slow.grid[:, :, 0] > 0) & (slow.grid[:, :, 1] > 0)))
        self.assertTrue(slow.grid[:, :, 1].any())
        heavy = self.car(1)
        for _ in range(180):
            fast.pass_car(heavy, 2, self.sky, DT * 4)
        self.assertGreater(fast.grid[:, :, 2].max(), 0.5)
        self.assertLessEqual(fast.grid.max(), 1)
        pixels = fast.pixels()
        self.assertEqual(len(pixels), fast.nx * fast.ny * 3)
        self.assertIs(fast.pixels(), pixels)
        self.assertNotEqual(pixels, slow.pixels())

    def test_bonded_rubber_reverses_its_effect_on_braking_in_rain(self):
        wet = GrandPrix(self.practice, 3, 1967, weather="rain")

        def braking_speed(run, amount, pickup=0.0):
            run.surface.grid[:, :, 0] = amount
            car = self.car()
            car.pickup = (pickup,) * 4
            car.step(DT, 0, 1, 0, self.track, run=run)
            return car.speed

        self.assertLess(braking_speed(self.gp, 1), braking_speed(self.gp, 0))
        self.assertGreater(braking_speed(wet, 1), braking_speed(wet, 0))
        self.assertGreater(braking_speed(self.gp, 0, 0.8), braking_speed(self.gp, 0))

    def test_pickup_is_per_wheel_and_falls_on_clean_road(self):
        car = self.car()
        c, s = math.cos(car.heading), math.sin(car.heading)
        x = car.x + c * car.FRONT + s * car.HALF_TRACK
        y = car.y + s * car.FRONT - c * car.HALF_TRACK
        i, j = int(y * self.surface.scale), int(x * self.surface.scale)
        self.surface.grid[i, j, 1] = 1
        self.surface.pass_car(car, 1, self.sky, DT * 4)
        self.assertLess(self.surface.grid[i, j, 1], 1)
        self.assertEqual(car.pickup[1:], (0,) * 3)
        dirty = car.pickup[0]
        self.assertGreater(dirty, 0)
        clean = Surface(self.track)
        for _ in range(120):
            clean.pass_car(car, 1, self.sky, DT * 4)
        self.assertLess(car.pickup[0], dirty / 5)

    def test_only_changing_tyres_clears_pickup_in_the_pits(self):
        for compound in (None, 1):
            gp = GrandPrix(self.practice, 3, 1967)
            dirty = gp.cars[0].pickup = (0.35, 0.25, 0.15, 0.05)
            gp.pits._arrive(0, Stop(1, compound, 8))
            v = gp.pits.visits[0]
            gp.race.elapsed = v.arrived + ENTRY + v.service + 0.1
            gp.pits.tick()
            self.assertTrue(v.fitted)
            self.assertEqual(gp.cars[0].pickup, dirty if compound is None else (0,) * 4)

    def test_rain_front_washes_only_local_deposits_and_loose_material_goes_first(self):
        sky = GrandPrix(self.practice, 3, 1967, weather="showers").weather
        surface = self.surface
        mask = np.asarray(surface._road)
        surface.grid[mask] = 1
        sky.update(0.15 * sky.forecast.laps * sky.forecast.lap_seconds)
        surface.wash(sky, 1.0)
        line, marbles, marks = surface.grid[mask].T
        self.assertEqual(line.max(), 1.0)
        self.assertLess(line.min(), 1.0)
        self.assertLess(marbles.min(), line.min())
        self.assertLess(line.min(), marks.min())
        before = surface.grid.copy()
        surface.wash(self.sky, 1.0)
        np.testing.assert_array_equal(surface.grid, before)

    def test_ai_seeks_cleaner_lane_but_preserves_traffic_lane_and_slows_for_pickup(self):
        gp = self.gp
        driver = gp.pack.drivers[0]
        driver.index, driver.speed_along, driver.pace = 0, 20.0, 1
        j = 14
        x, y = self.road.points[j]
        dx, dy = self.road.tangent[j]
        for d in (-Car.HALF_TRACK, Car.HALF_TRACK):
            self.surface.grid[int(y + dx * d), int(x - dy * d), 1] = 1
        gp.pack._line(0, gp)
        self.assertNotEqual(driver.target, 0)
        self.assertLess(driver.pace, 1)
        driver.target = 1.85
        driver.pace = 1
        gp.cars[0].pickup = (0.9, 0.0, 0.0, 0.0)
        gp.pack._line(0, gp)
        self.assertEqual(driver.target, 1.85)
        self.assertLess(driver.pace, 1)

    def test_wet_driver_leaves_wet_rubber_and_dry_driver_prefers_it(self):
        for weather in ("rain", "dry"):
            gp = GrandPrix(self.practice, 3, 1967, weather=weather)
            driver = gp.pack.drivers[0]
            driver.index, driver.speed_along = 0, 20.0
            x, y = self.road.points[14]
            dx, dy = self.road.tangent[14]
            for d in (-Car.HALF_TRACK, Car.HALF_TRACK):
                gp.surface.grid[int(y + dx * d), int(x - dy * d), 0] = 1
            if gp.weather.enabled:
                gp.weather.grid.fill(0.5)
            gp.pack._line(0, gp)
            self.assertEqual(driver.target == 0, weather == "dry")
