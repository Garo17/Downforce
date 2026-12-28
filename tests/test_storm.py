"""Weather snapshots, the drying line and the GPU's transparent passes."""

import os
import pickle
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
import pygame as pg

from downforce.contact_data import footprints
from downforce.damage import Hazard
from downforce.grand_prix import GrandPrix
from downforce.identity import current
from downforce.practice import Practice
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.storm import Conditions, _plane
from downforce.timed_runs import TimedRun
from downforce.track import Track


class StormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        cls.practice = Practice(cls.track)

    def test_latest_film_is_immutable_and_uses_actual_wheel_paths(self):
        gp = GrandPrix(self.practice, 3, 1968, weather="rain")
        w = gp.weather
        state = w.grid.copy()
        raw = Conditions.sample(gp, 0)
        np.testing.assert_array_equal(state, w.grid)
        self.assertEqual(raw, pickle.loads(pickle.dumps(raw)))
        self.assertLess(len(pickle.dumps(raw)), w.grid.size + 1024)
        self.assertEqual(raw.elapsed, -3)
        self.assertEqual(raw.size, w.grid.shape[::-1])
        before = np.frombuffer(raw.film, dtype="u1").reshape(w.grid.shape)
        c = gp.cars[0]
        c.vx = 32.0
        for _ in range(20):
            w.pass_car(c)
        after = Conditions.sample(gp, 0)
        changed = np.frombuffer(after.film, dtype="u1").reshape(w.grid.shape) != before
        tracks = {(int(y * w.scale), int(x * w.scale)) for x, y in footprints(c)}
        self.assertEqual(len(tracks), 4)
        self.assertEqual(set(zip(*changed.nonzero(), strict=True)), tracks)
        self.assertTrue(all(w.grid[cell] < state[cell] for cell in tracks))
        self.assertAlmostEqual(after.water, sum(float(w.grid[cell]) for cell in tracks) / 4)
        self.assertLess(after.water, raw.water)
        self.assertEqual(raw.wakes[0][0], raw.water)
        self.assertEqual(raw.wakes[1], after.wakes[1])

    def test_wet_practice_and_qualifying_use_session_clock(self):
        for qualifying in (False, True):
            run = TimedRun(self.practice, 1968, qualifying, weather="rain")
            run.step((0.0, 0.0, 0.0))
            data = Conditions.sample(run, 0)
            self.assertEqual(data.elapsed, run.elapsed)
            self.assertTrue(data.film)
            self.assertGreater(data.rain, 0.5)
            self.assertGreater(data.water, 0.5)
            self.assertEqual(data, Conditions.sample(run, 0))

    def test_hazards_survive_a_dry_frame_without_sharing_state(self):
        gp = GrandPrix(self.practice, 3, 1968, weather="dry")
        gp.hazards.append(Hazard("Oil", 40, 80, 2, 44, 0, 9))
        data = Conditions.sample(gp, 0)
        self.assertEqual(data.hazards, tuple(gp.hazards))
        self.assertIsNot(data.hazards[0], gp.hazards[0])
        self.assertFalse(data.film)
        self.assertFalse(data.clouds)

    def test_puddle_plane_tracks_hill_bank_and_heading(self):
        car = GrandPrix(self.practice, 3, 1968).cars[0]
        p = replace(Pose.sample(0, car), heading=np.pi / 2, contacts=((40, 0.10, -0.08),) * 4, z=40.0)
        plane = _plane(p)
        self.assertAlmostEqual(plane @ [p.x, p.y, 40.0, 1.0], 0.0)
        self.assertAlmostEqual(plane @ [p.x + 1, p.y + 1, 40.0 + np.tan(0.1) + np.tan(0.08), 1.0], 0.0)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Set DOWNFORCE_TEST_GL=1 on a GL machine"
    )
    def test_3d_spray_rain_and_puddles_are_independent_and_replayable(self):
        gp = GrandPrix(self.practice, 3, 1968, weather="rain")
        for _ in range(960):
            gp.step()
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        cam = Camera(self.track, (914, 434))
        cam.up = True
        render = CircuitRenderer(self.track)
        self.addCleanup(render.close)
        poses = tuple(Pose.sample(i, c, render.terrain) for i, c in enumerate(gp.cars))
        dst = pg.Surface(cam.size)

        def frame(data):
            render.draw(dst, cam, poses, 0, 1, 0.0, current().paint, data)
            return pg.surfarray.array3d(dst).astype(np.int16)

        wet = Conditions.sample(gp, 0)
        film = replace(wet, rain=0.0, wakes=((0.0, 0.0),) * 6)
        dry = frame(None)
        first = frame(wet)
        self.assertGreater(np.abs(first - frame(replace(wet, wakes=film.wakes))).mean(), 0.05)
        self.assertGreater(np.abs(first - frame(replace(wet, rain=0.0))).mean(), 0.05)
        self.assertGreater(np.abs(frame(film) - dry).mean(), 5)
        # Multisample resolves of translucent fragments can round a channel
        # one level either way even on the same driver.
        self.assertLess(np.abs(frame(None) - dry).mean(), 0.005)
        self.assertLess(np.abs(frame(wet) - first).mean(), 0.005)
