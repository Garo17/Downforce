"""On-track exhaust refraction in the two forward driving views."""

import math
import os
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.adelaide_1989 import Car1989
from downforce.exhaust import sources
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose, transforms
from downforce.scenery import Camera
from downforce.storm import Conditions
from downforce.track import Track
from downforce.vehicle import Car


class ExhaustTests(unittest.TestCase):
    def setUp(self):
        self.view = SimpleNamespace(mode=3, origin=(0, 0), eye=(-1, 0, 0))
        self.driver = Pose.sample(0, Car(0, 0, 0))
        self.car = Car(10, 0, 0)
        self.car.vx = 60
        self.car.rpm = self.car.REDLINE_RPM

    def test_outlets_follow_pitch_roll_and_ride_height(self):
        for model, tail, width, height in (
            (Car, -1.70, 0.321, 0.33),
            (Car1989, -1.60, 0.256, 0.251),
        ):
            rival = replace(
                Pose.sample(2, model(9, 1, 0.21)), speed=60, pitch=0.05, roll=-0.06, heave=0.02
            )
            body = next(transforms(rival))
            (frame,) = sources(self.view, (rival, self.driver), None)
            for side in (-1, 1):
                actual = frame[:3, 3] + side * frame[3, 0] * frame[:3, 1]
                np.testing.assert_allclose(
                    actual, body[:3] @ (tail, side * width, height, 1), atol=1e-6
                )

    def test_only_moving_powered_cars_ahead_emit(self):
        rival = Pose.sample(2, self.car)
        self.car.POWER = 0
        field = (
            self.driver,
            Pose.sample(3, self.car),
            replace(rival, vacant=True),
            replace(rival, speed=0),
            replace(rival, x=-10),
            replace(rival, x=70),
        )
        self.assertFalse(sources(self.view, field, None))
        for mode in (0, 1, 2, 3, 4, 5):
            self.view.mode = mode
            self.assertEqual(len(sources(self.view, field + (rival,), None)), int(mode in (1, 3)))
        self.view.mode, self.view.rear = 3, True
        self.assertFalse(sources(self.view, (self.driver, rival), None))

    def test_strength_tracks_revs_acceleration_gap_and_rain(self):
        def strength(car, conditions=None):
            (frame,) = sources(self.view, (self.driver, car), conditions)
            return frame[3, 2]

        full = Pose.sample(2, self.car)
        self.car.rpm *= 0.5
        self.assertLess(strength(Pose.sample(2, self.car)), strength(full))
        self.assertLess(strength(replace(full, long_g=-1)), strength(full))
        self.assertLess(strength(replace(full, x=50)), strength(full))
        self.assertLess(strength(full, Conditions(1, rain=1)), strength(full))

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_close_draft_keeps_the_nose_clear_and_replays_on_cold_asphalt(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        render = CircuitRenderer(track, grid_size=2)
        self.addCleanup(render.close)
        dst = pg.Surface((914, 434))
        cam = Camera(track, dst.get_size())
        x, y, h = track.spawn
        driver = Pose.sample(0, Car(x, y, h), render.terrain)
        rival = replace(
            driver, number=9, x=x + 4.65 * math.cos(h), y=y + 4.65 * math.sin(h), speed=65, exhaust=1.0
        )

        def frame(seconds, lead):
            data = Conditions(seconds, road_excess=0)
            render.draw(dst, cam, (driver, lead), 0, 3, 0.0, 0, data)
            return pg.surfarray.array3d(dst).astype(np.int16)

        off = replace(rival, exhaust=0)
        first = frame(2, rival)
        delta = first - frame(2, off)
        self.assertGreater(np.count_nonzero(np.abs(delta) > 3), 50)
        self.assertLess(np.abs(delta[:, 280:]).mean(), 0.005)
        later = frame(2.15, rival) - frame(2.15, off)
        self.assertGreater(np.count_nonzero(np.abs(later - delta) > 3), 50)
        self.assertLess(np.abs(first - frame(2, rival)).mean(), 0.005)
