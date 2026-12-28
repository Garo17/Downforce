"""Solar time, local energy balance and suspended weekend continuity."""

import json
import math
import unittest
from copy import deepcopy
from pathlib import Path

import numpy as np
import pygame as pg

from downforce.championship import CALENDAR
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.season_weekend import _restore, checkpoint
from downforce.sunlight import Climate
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.weather import Forecast, Weather
from tests import test_evolution_save

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


class LightAndHeat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(ASSETS / "Goldstone.png")
        cls.practice = Practice(cls.track)

    def climate(self, hour=15, mode="dry"):
        return Climate(Weather(self.track, Forecast(mode, 1967, 3, 34)), hour)

    def test_morning_noon_and_evening_cast_different_shadows(self):
        morning, noon, late = (self.climate(h) for h in (9, 13, 17))
        self.assertLess(morning.sun[0], 0)
        self.assertEqual(noon.sun[0], 0)
        self.assertGreater(late.sun[0], 0)
        self.assertGreater(noon.ambient, morning.ambient)
        self.assertGreater(noon.road, morning.road)
        self.assertGreater(noon.brightness, late.brightness)
        for invalid in (True, None, "09", 0, 18, 10.5):
            with self.assertRaises(ValueError):
                self.climate(invalid)

    def test_direct_light_warms_exposed_road_and_clouds_move_ahead_of_the_heat(self):
        c = self.climate()
        original = c.line.copy()
        light = c.exposure.copy()
        self.assertGreater(np.ptp(original), 5)
        self.assertGreater(original[light.argmax()], original[light.argmin()])
        c.update(1.0)
        self.assertGreater(abs(light - c.exposure).max(), 0.04)
        self.assertLess(abs(original - c.line).max(), 1)
        before = c.to_dict()
        c.update(1.0)
        self.assertEqual(before, c.to_dict())
        sun = c.sun
        c.update(20.0)
        self.assertNotEqual(c.sun, sun)
        self.assertGreater(c.hour, 15)

    def test_brighter_patches_dry_faster_with_the_same_film_and_drainage(self):
        c = self.climate(mode="showers")
        w = c.weather
        w.grid[w.indices] = 0.2
        w.drain.fill(0.01)
        lit, dark = c.exposure.argmax(), c.exposure.argmin()
        w.update(0.25)
        self.assertLess(w.line[lit], w.line[dark])

    def test_terrain_and_weather_across_the_calendar_and_high_tor(self):
        for name in (*CALENDAR, "High_Tor"):
            with self.subTest(name=name):
                t = Track(ASSETS / (name + ".png"))
                c = Climate(Weather(t, Forecast("rain", 1968, 3, 34)), 9)
                c.update(30)
                self.assertEqual(len(c.line), len(t.route))
                self.assertTrue(np.all((c.exposure >= 0) & (c.exposure <= 1)))
                self.assertTrue(np.all((c.line > 0) & (c.line < 60)))
                self.assertEqual(c.temperature_at(-1, -1), c.ambient)
                self.assertEqual(c.light_at(t.width + 2, -5), 0)
                for j in (0, len(t.route) // 2):
                    self.assertEqual(c.temperature_at(*t.route[j]), c.line[j])
                    self.assertEqual(c.light_at(*t.route[j]), c.exposure[j])

    def test_patch_order_and_rotation(self):
        gp = GrandPrix(self.practice, 3, 1967)
        car, c = gp.cars[0], gp.climate
        for heading in (car.heading, 0.0, 1.4, math.pi):
            car.heading = heading
            forward = pg.Vector2(1, 0).rotate_rad(heading)
            side = forward.rotate(90)
            point = pg.Vector2(car.x, car.y)
            expected = tuple(
                c.temperature_at(*(point + forward * x + side * y))
                for x in (car.FRONT, -car.REAR)
                for y in (-car.HALF_TRACK, car.HALF_TRACK)
            )
            self.assertEqual(c.wheels(car), expected)

    def test_qualifying_caps_only_hot_out_laps_and_preserves_the_flying_order(self):
        run = TimedRun(self.practice, 1967, qualifying=True)
        self.assertEqual(run.climate.hour, 13)
        self.assertEqual(run.pace[0], 2)
        run.climate.road = 35
        self.assertEqual(run._run_pace(0), 1)
        run.climate.road = 34.99
        self.assertEqual(run._run_pace(0), 2)
        run.climate.road = 40
        run.status[0] = "FLY"
        self.assertEqual(run._run_pace(0), 2)
        practice = TimedRun(self.practice, 1967)
        self.assertEqual(practice.climate.hour, 9)
        practice.pace[0] = 2
        practice.climate.road = 40
        self.assertEqual(practice._run_pace(0), 2)

    def test_invalid_heat_or_time_never_changes_a_live_race(self):
        gp = GrandPrix(self.practice, 3, 1967, weather="rain")
        state = snapshot(gp)
        drying = gp.weather.evaporation.copy()
        for key, value in (("start", 23), ("elapsed", 30), ("heat", "AAAA"), ("heat", None)):
            bad = deepcopy(state)
            bad["climate"][key] = value
            with self.assertRaises(ValueError):
                restore(gp, bad)
            self.assertEqual(snapshot(gp), state)
            np.testing.assert_array_equal(drying, gp.weather.evaporation)


class WeekendSun(unittest.TestCase):
    setUpClass = classmethod(test_evolution_save.SurfaceCheckpoints.setUpClass.__func__)
    desk = test_evolution_save.SurfaceCheckpoints.desk
    grid = test_evolution_save.SurfaceCheckpoints.grid

    def test_start_time_keeps_the_team_orders_and_survives_restart(self):
        desk = self.desk()
        old = deepcopy(desk.plans)
        for hour in (17, 9, 13, 15, 17):
            desk.action(desk.key(pg.K_k))
            self.assertEqual(desk.start_hour, hour)
            self.assertEqual(old, desk.plans)
        self.grid(desk)
        desk.start()
        a = desk.gp
        self.assertEqual(a.climate.hour, 17)
        first = a.climate.to_dict()
        test_evolution_save.advance(a, 700)
        saved = json.loads(json.dumps(checkpoint(desk)))
        twin = self.desk()
        _restore(twin, saved)
        self.assertEqual(twin.start_hour, 17)
        self.assertEqual(twin.gp.climate.to_dict(), a.climate.to_dict())
        for gp in (a, twin.gp):
            test_evolution_save.advance(gp, 153)
        self.assertEqual(snapshot(a), snapshot(twin.gp))
        twin.start()
        self.assertEqual(twin.gp.climate.to_dict(), first)

    def test_old_weekend_derives_missing_heat_from_the_loaded_water_map(self):
        desk = self.desk("rain")
        self.grid(desk)
        desk.start()
        test_evolution_save.advance(desk.gp, 540)
        saved = checkpoint(desk)
        del saved["start_hour"], saved["race"]["climate"]
        twin = self.desk("rain")
        _restore(twin, saved)
        gp = twin.gp
        self.assertEqual(twin.start_hour, 15)
        self.assertEqual(gp.climate.elapsed, gp.race.elapsed)
        self.assertLess(gp.climate.road, gp.climate.ambient + 2)
        self.assertTrue(np.isfinite(gp.climate.line).all())
        self.assertIs(gp.climate.weather, gp.weather)
        np.testing.assert_array_equal(gp.weather.grid, desk.gp.weather.grid)
