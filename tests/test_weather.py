"""Seeded rain, road film, tyre choice and race director integration."""

import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.stint import WET
from downforce.strategy import MAX_STOPS, weather_plan
from downforce.track import Track
from downforce.weather import MODES, Forecast, Weather

GOLDSTONE = Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png"


class WeatherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(GOLDSTONE)
        cls.practice = Practice(cls.track)
        cls.practice.run()

    def test_front_moves_across_circuit_then_evaporates(self):
        w = Weather(self.track, Forecast("showers", 1967, 10, 34))
        self.assertEqual(w.water, 0)
        gap = 0
        for n in range(1, 4 * 360):
            w.update(n / 4)
            gap = max(gap, max(w.sectors) - min(w.sectors))
        self.assertGreater(gap, 0.3)
        self.assertGreater(w.peak, 0.7)
        self.assertAlmostEqual(w.water, 0, delta=0.04)
        self.assertFalse(w.wet)
        self.assertAlmostEqual(w.rain, 0)
        self.assertTrue(np.all(w.grid >= 0) and np.all(w.grid <= 1))

    def test_traffic_dries_only_the_traversed_line(self):
        w = Weather(self.track, Forecast("rain", 1967, 10, 34))
        x, y = self.track.route[0]
        edge = self.track.route[100]
        car = SimpleNamespace(x=x, y=y, speed=36)
        before = w.water_at(x, y)
        other = w.water_at(*edge)
        for _ in range(25):
            w.pass_car(car)
        self.assertLess(w.water_at(x, y), before * 0.85)
        self.assertEqual(w.water_at(*edge), other)
        samples = w.water_at_many(np.array((x, -1, self.track.width + 8)), np.array((y, y, y)))
        np.testing.assert_allclose(samples, [w.water_at(x, y), 0, 0])

    def test_greyscale_drainage_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "Test.png"
            shutil.copyfile(GOLDSTONE, png)
            surface = pg.Surface(self.track.cells.shape[::-1])
            levels = []
            for colour in (0, 255):
                surface.fill((colour,) * 3)
                pg.image.save(surface, png.with_suffix(".drainage.png"))
                track = Track(png)
                w = Weather(track, Forecast("showers", 1967, 10, 34))
                for n in range(1, 4 * 230):
                    w.update(n / 4)
                levels.append(w.water)
            self.assertGreater(levels[0], levels[1] + 0.35)

    def test_random_is_repeatable_and_all_preset_splits_are_playable(self):
        choices = set()
        for mode in MODES:
            for seed in range(32):
                for laps in (1, 3, 5, 10, 20, 30, 50):
                    fc = Forecast(mode, seed, laps, 34)
                    self.assertEqual(fc.bands, Forecast(mode, seed, laps, 34).bands)
                    if mode == "random":
                        choices.add((fc.wet_start, len(fc.bands)))
                    for i in (0, 1):
                        plan = weather_plan(laps, fc, i)
                        self.assertEqual(plan[0].compound == WET, fc.wet_start)
                        self.assertLessEqual(len(plan) - 1, MAX_STOPS)
                        for j, row in enumerate(plan):
                            end = plan[j + 1].lap if j + 1 < len(plan) else laps
                            self.assertTrue(0 < end - row.lap <= row.fuel <= 30)
        self.assertGreaterEqual(len(choices), 3)

    def test_rival_strategy_and_alerts_follow_actual_road(self):
        gp = GrandPrix(self.practice, 10, 1967, weather="showers")
        gp.auto_pause = True
        w = gp.weather
        # Simulate clock ticks on an empty track until the crossover.
        for n in range(1, 4 * 120):
            gp.race.elapsed = n / 4
            gp.steps = n * 30
            gp._conditions()
            if w.wet:
                break
        self.assertTrue(w.wet and gp.alert)
        for driver in (0, 2):
            gp.race.timers[driver].laps = 3
        gp.pits.schedule(0, [])
        gp.pits.crossing(0)
        gp.pits.crossing(2)
        self.assertIsNone(gp.pits.visits[0])
        self.assertEqual(gp.pits.visits[2].stop.compound, WET)
        self.assertTrue(any("Wet tyres" in message for _, message, _ in gp.board))

    def test_dry_driver_and_road_have_no_water(self):
        gp = GrandPrix(self.practice, 3, 1967, weather="dry")
        for _ in range(600):
            gp.step()
        self.assertTrue(all(s.water == 0 and not s.aquaplaning for s in gp.stints))
        self.assertEqual(gp.weather.sectors, (0.0,) * 3)
        self.assertEqual(gp.weather.water_at(*self.track.route[0]), 0)
