"""Weather continuity and the driver's rain layer."""

import os
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
import pygame as pg

from downforce.cockpit import Cockpit
from downforce.grand_prix import GrandPrix
from downforce.identity import current
from downforce.practice import Practice
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.storm import Conditions
from downforce.track import Track


class VisorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        cls.practice = Practice(cls.track)

    def test_wind_is_continuous_across_first_shower(self):
        gp = GrandPrix(self.practice, 3, 1968, weather="showers")
        forecast = gp.weather.forecast
        before = Conditions.sample(gp, 0)
        self.assertFalse(before.film)
        self.assertEqual(before.wind, forecast.bearing)
        gp.weather.update(0.4 * forecast.laps * forecast.lap_seconds)
        during = Conditions.sample(gp, 0)
        self.assertGreater(during.rain, 0)
        self.assertEqual(during.wind, before.wind)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_visor_follows_speed_and_clock_and_leaves_sightline_clear(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        gp = GrandPrix(self.practice, 3, 1968, weather="rain")
        render = CircuitRenderer(self.track)
        self.addCleanup(render.close)
        dst = pg.Surface((914, 434))
        cam = Camera(self.track, dst.get_size())
        driver = Pose.sample(0, gp.cars[0], render.terrain)
        # Keep road motion and spray fixed while varying only the visor airflow.
        view = Cockpit(cam, (driver,), 0, dst.get_size(), render.terrain)
        rain = replace(Conditions.sample(gp, 0), wakes=((0.0, 0.0),))

        def airflow(data):
            def frame(speed):
                view.speed = speed
                render._submit(dst, view, (driver,), current().paint, data)
                return pg.surfarray.array3d(dst).astype(np.int16)

            return frame(65) - frame(0)

        beads = airflow(rain)
        visible = np.abs(beads).max(axis=2) > 3
        self.assertGreater(visible.sum(), 300)
        self.assertLess(visible.mean(), 0.04)
        self.assertFalse(visible[390:524, 137:178].any())
        self.assertGreater(np.abs(beads - airflow(replace(rain, elapsed=7))).mean(), 0.05)
        self.assertLess(np.abs(airflow(replace(rain, rain=0))).mean(), 0.005)
        self.assertLess(np.abs(beads - airflow(rain)).mean(), 0.005)
