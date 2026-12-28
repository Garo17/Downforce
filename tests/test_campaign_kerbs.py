"""GP1 kerbs follow the paint and load the existing per-wheel suspension."""

import json
import tempfile
import unittest
from math import cos, sin
from pathlib import Path

import numpy as np
import pygame as pg

from downforce import kerbs
from downforce.driver_learning import circuit_key
from downforce.goldstone import scenery_mesh
from downforce.neural import DT
from downforce.scenery import _paint_kerbs
from downforce.suspension import factory
from downforce.track import ROAD, Track
from downforce.vehicle import Car

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


class GoldstoneKerbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = Track(ASSETS / "Goldstone.png")
        cls.track = Track(cls.stock.path)
        kerbs.prepare(cls.track)

    def test_crossing_raises_load_at_one_front_wheel(self):
        # Entering Goldstone's first corner with the right-front on the lip.
        x, y, heading = 384.9157, 62.2721, 0.25714
        c, s = cos(heading), sin(heading)
        for t in (Car.FRONT, -Car.REAR):
            for b in (-Car.HALF_TRACK, Car.HALF_TRACK):
                self.assertEqual(self.track.surface_at(x + t*c - b*s, y + t*s + b*c), ROAD)

        def step(track):
            car = Car(x, y, heading)
            car.fit_suspension(factory())
            car.vx, car.vy = 25*c, 25*s
            car.step(DT, 0, 0, 0, track)
            return car

        stock, active = step(self.stock), step(self.track)
        self.assertEqual(stock.suspension.bumps_mm, (0, 0, 0, 0))
        fl, fr, rl, rr = active.suspension.bumps_mm
        self.assertEqual((fl, rl, rr), (0, 0, 0))
        self.assertGreater(fr, 10)
        self.assertLessEqual(fr, kerbs.HEIGHT * 1000)
        self.assertGreater(active.wheels[1].load, stock.wheels[1].load)
        self.assertGreater(active.wheels[1].load, active.wheels[0].load)
        self.assertFalse(active.suspension.bottomed)

    def test_preparation_is_idempotent_and_part_of_circuit_identity(self):
        track = self.track
        original = circuit_key(track)
        self.assertNotEqual(original, circuit_key(self.stock))
        self.assertEqual(track.route, self.stock.route)
        self.assertEqual(track.gates, self.stock.gates)
        np.testing.assert_array_equal(track.cells, self.stock.cells)
        key_layer = track.layers["kerbs"]
        kerbs.prepare(track)
        self.assertIs(track.layers["kerbs"], key_layer)
        self.assertEqual(circuit_key(track), original)

    def test_both_renderers_use_the_same_kerb_location(self):
        track = self.track
        ppm = 4
        classic = pg.Surface((int(track.width * ppm), int(track.height * ppm)))
        stock = classic.copy()
        before = circuit_key(track)
        _paint_kerbs(classic, track, ppm)
        _paint_kerbs(stock, self.stock, ppm)
        self.assertEqual(pg.image.tobytes(classic, "RGB"), pg.image.tobytes(stock, "RGB"))
        point = (386.05, 63.55)
        self.assertGreater(track.bump_at(*point), 0.015)
        self.assertEqual(classic.get_at(tuple(int(m * ppm) for m in point))[:3], kerbs.CREAM)
        vertices = scenery_mesh(track)
        xy, z = vertices[:, :2], vertices[:, 2]
        near = (np.linalg.norm(xy - point, axis=1) < 0.8) & (z > 0.01) & (z < 0.04)
        self.assertTrue(near.any())
        self.assertTrue((vertices[near, 5] > 0.95).all())
        self.assertEqual(circuit_key(track), before)


class CustomKerbTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "Club loop.png"
        self.image = pg.Surface((300, 200))
        self.image.fill((62, 128, 45))
        pg.draw.rect(self.image, "white", (20, 20, 260, 160), 20)
        pg.image.save(self.image, self.path)

    def test_painted_loop_has_kerbs_at_corners_and_level_straights(self):
        track = Track(self.path)
        patch = next(iter(kerbs.painted(track)))
        centre = patch.point(0, kerbs.WIDTH / 2)
        self.assertEqual(track.bump_at(*centre), 0)
        kerbs.prepare(track)
        self.assertAlmostEqual(track.bump_at(*centre), kerbs.HEIGHT)
        for x, y in ((75, 14), (75, 19.75), (75, 20.25), (75, 40)):
            self.assertEqual(track.bump_at(x, y), 0)
        # A tyre entering across the painted width climbs a continuous ramp.
        cross = [track.bump_at(*patch.point(0, t)) for t in np.linspace(-0.05, 1.10, 120)]
        self.assertEqual((cross[0], cross[-1]), (0, 0))
        self.assertLess(max(abs(np.diff(cross))), 0.002)

    def test_painted_bump_layer_takes_precedence(self):
        self.image.fill("black")
        self.image.set_at((144, 30), (51, 51, 51))
        pg.image.save(self.image, self.path.with_suffix(".bumps.png"))
        track = Track(self.path)
        layer = track.layers["bumps"]
        before = circuit_key(track)
        kerbs.prepare(track)
        self.assertIs(track.layers["bumps"], layer)
        self.assertEqual(circuit_key(track), before)
        self.assertAlmostEqual(track.bump_at(72, 15), 0.020)
        self.assertEqual(track.bump_at(*next(iter(kerbs.painted(track))).point(0, 0.50)), 0)

    def test_designer_layout_supports_generated_and_authored_bumps(self):
        path = self.path.with_suffix(".json")
        path.write_text(json.dumps({"start_leg": 0, "corners": [
            {"x": x, "y": y} for x, y in ((0, 0), (350, 0), (350, 230), (0, 230))
        ]}), encoding="utf-8")
        designed = Track(path)
        kerbs.prepare(designed)
        patch = next(iter(kerbs.painted(designed)))
        self.assertGreater(designed.bump_at(*patch.point(0, 0.50)), 0.015)
        image = pg.Surface(designed.cells.shape[::-1])
        image.fill((102, 102, 102))
        pg.image.save(image, path.with_suffix(".bumps.png"))
        custom = Track(path)
        authored = custom.layers["bumps"]
        kerbs.prepare(custom)
        self.assertIs(custom.layers["bumps"], authored)
        self.assertAlmostEqual(custom.bump_at(*patch.point(0, 0.50)), 0.040)
