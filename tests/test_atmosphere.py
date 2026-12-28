"""Trackside wind weights and race-clock lighting in the circuit renderer."""

import os
import random
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.goldstone import _crown, _Mesh, _Site
from downforce.identity import current
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.storm import Conditions, heat_shimmer
from downforce.track import Track
from downforce.vehicle import Car


class AtmosphereTests(unittest.TestCase):
    def test_shimmer_uses_stored_road_heat_and_fades_in_wet_weather(self):
        climate = SimpleNamespace(
            road=42, ambient=23, sun=(0, -.5, 1), brightness=1, wind=(1, 0)
        )
        run = SimpleNamespace(elapsed=2, climate=climate)
        hot = Conditions.sample(run, 0)
        climate.road = 29
        self.assertEqual(heat_shimmer(hot), 1)
        self.assertEqual(heat_shimmer(Conditions.sample(run, 0)), 0)
        self.assertTrue(0 < heat_shimmer(replace(hot, road_excess=12)) < 1)
        for field in ("rain", "water", "clouds"):
            self.assertEqual(heat_shimmer(replace(hot, **{field: 1.0})), 0)
        self.assertTrue(0 < heat_shimmer(None) < 1)
        self.assertEqual(heat_shimmer(None), heat_shimmer(Conditions(2)))

    def test_wind_strips_share_edges_and_stay_pinned(self):
        mesh = _Mesh()
        _Site(mesh, (0, 0), (0, 1)).flag(0, 0, 5, 0xD12818)
        _crown(
            mesh,
            random.Random(4),
            12,
            0,
            3,
            0,
            1,
            ((0.3, 2), (1, 4), (0.1, 6)),
            (0x305132, 0x478A45),
            6,
        )
        vertices = mesh.vertices()
        tags = vertices[:, 9] * 1024
        cloth = (tags >= 3) & (tags <= 4)
        foliage = (tags >= 1) & (tags <= 2)
        # On this site local X is world X. The flag has sixteen strips along the fly.
        np.testing.assert_allclose(tags[cloth] - 3, vertices[cloth, 0] / 2.16, atol=1e-6)
        self.assertEqual(set(tags[foliage]), {1, 1.5, 2})
        self.assertEqual(set(tags[cloth]), set(np.linspace(3, 4, 17, dtype="f4")))
        weights = {}
        for v in vertices[cloth | foliage]:
            self.assertEqual(v[9], weights.setdefault(tuple(v[:3]), v[9]))

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_dry_clock_advances_sky_mirror_and_shade_and_replays_after_camera_change(
        self,
    ):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        render = CircuitRenderer(track, grid_size=1)
        self.addCleanup(render.close)
        dst = pg.Surface((914, 434))
        cam = Camera(track, dst.get_size())
        driver = Pose.sample(0, Car(*track.spawn), render.terrain)

        def frame(mode, seconds, data=None):
            poses = (replace(driver, elapsed=seconds),)
            render.draw(dst, cam, poses, 0, mode, 0.0, current().paint, data)
            return pg.surfarray.array3d(dst).astype(np.int16)

        first = frame(3, 2)
        # Solo has an empty set of rear poses, but the sky must still move.
        rear = pg.surfarray.array3d(render.mirror).astype(np.int16)
        later = frame(3, 39)
        self.assertGreater(np.abs(first[:, :80] - later[:, :80]).mean(), 1)
        self.assertGreater(np.abs(rear - pg.surfarray.array3d(render.mirror)).mean(), 0.5)
        # The overhead camera sees only the lit scene, with no sky triangle.
        self.assertGreater(np.abs(frame(2, 2) - frame(2, 39)).mean(), 0.1)
        self.assertLess(np.abs(first - frame(3, 2)).mean(), 0.005)
        # In a Grand Prix the weather snapshot is authoritative.
        self.assertLess(np.abs(first - frame(3, 39, Conditions(2))).mean(), 0.005)

        # Hold the sun, car and wind still. Only the strip around the road
        # horizon should move as the asphalt heats up. Mirrors stay sharp.
        hot = Conditions(2, road_excess=20)
        cool = replace(hot, road_excess=0)
        still = frame(3, 2, cool)
        changed = np.abs(frame(3, 2, hot) - still)
        self.assertGreater((changed[:, 120:180] > 3).sum(), 50)
        self.assertLess(changed[:, :100].mean(), 0.005)
        self.assertLess(changed[:, 190:].mean(), 0.005)
        self.assertLess(np.abs(rear - pg.surfarray.array3d(render.mirror)).mean(), 0.005)
        self.assertLess(np.abs(frame(3, 2, replace(hot, water=.5)) - still).mean(), 0.005)
