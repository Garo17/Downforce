"""Race-clock light, camera-independent shadow projections and replay."""

import os
import pickle
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pygame as pg

from downforce.identity import current
from downforce.renderer3d import _GPU, CircuitRenderer, _sun
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.storm import Conditions
from downforce.track import Track
from downforce.vehicle import Car

MORNING = (-1.55, -0.85, 1.0)
NOON = (0.0, -0.50, 1.0)
LATE = (1.55, -0.85, 1.0)


class DaylightRendering(unittest.TestCase):
    def test_immutable_light_reaches_worker_even_in_dry_weather(self):
        climate = SimpleNamespace(sun=list(MORNING), wind=[0.6, 0.8], brightness=0.57)
        run = SimpleNamespace(elapsed=17.25, climate=climate, weather=SimpleNamespace(enabled=False))
        frame = Conditions.sample(run, 0)
        climate.wind[0] = -0.6
        climate.sun[:] = LATE
        self.assertEqual(frame.sun, MORNING)
        self.assertEqual(frame.cloud_wind, (0.6, 0.8))
        self.assertEqual(frame.brightness, 0.57)
        self.assertEqual(frame.elapsed, 17.25)
        self.assertFalse(frame.film)
        self.assertEqual(pickle.loads(pickle.dumps(frame)), frame)
        del run.climate
        self.assertEqual(Conditions.sample(run, 0), Conditions(17.25))

    def test_car_and_scenery_cast_along_the_same_ray_on_a_plateau(self):
        for sun in (MORNING, NOON, LATE):
            for width in (46, 600):
                matrix = _sun(50, 40, width, width, 94, direction=sun)
                ray = matrix @ (*sun, 0)
                np.testing.assert_allclose(ray[:2], 0, atol=1e-7)
                self.assertLess(ray[2], 0)
                ground = matrix @ (50, 40, 94, 1)
                np.testing.assert_allclose(ground, [0, 0, 0, 1], atol=2e-6)

    def test_static_casters_are_reused_until_the_next_solar_step(self):
        gpu = Mock(static_sun=None, sprays=None, furniture=(None, Mock()))
        gpu.terrain = SimpleNamespace(width=450, height=250, low=24, high=86)
        gpu.depth = {"camera": Mock(), "model": Mock()}
        _GPU._static_shadows(gpu, MORNING)
        first = gpu.static_light
        _GPU._static_shadows(gpu, MORNING)
        self.assertEqual(gpu.furniture[1].render.call_count, 1)
        _GPU._static_shadows(gpu, LATE)
        self.assertNotEqual(gpu.static_light, first)
        self.assertEqual(gpu.furniture[1].render.call_count, 2)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_low_sun_changes_road_and_sky_and_replays_after_camera_change(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        renderer = CircuitRenderer(track, grid_size=1)
        self.addCleanup(renderer.close)
        dst = pg.Surface((914, 434))
        cam = Camera(track, dst.get_size())
        cam.up = True
        pose = Pose.sample(0, Car(*track.spawn), renderer.terrain)

        def frame(mode, conditions):
            renderer.draw(dst, cam, (pose,), 0, mode, 0.0, current().paint, conditions)
            return pg.surfarray.array3d(dst).astype(np.int16)

        morning = Conditions(12.5, sun=MORNING, brightness=0.57, cloud_wind=(0.6, 0.8))
        noon = replace(morning, sun=NOON, brightness=1.0)
        late = replace(morning, sun=LATE)
        first = frame(1, morning)
        midday = frame(1, noon)
        self.assertGreater(np.abs(first[:, :54] - midday[:, :54]).mean(), 1)
        self.assertGreater(np.abs(first[:, 240:] - midday[:, 240:]).mean(), 4)
        self.assertGreater(np.abs(frame(2, morning) - frame(2, late)).mean(), 0.5)
        self.assertLess(np.abs(first - frame(1, morning)).mean(), 0.005)
