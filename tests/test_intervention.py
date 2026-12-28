"""Dispatch follows simulation events, including across a Grand Prix checkpoint."""

import json
import math
import os
import unittest
from types import SimpleNamespace

import numpy as np

from downforce.adelaide import CIRCUIT, cross_sections, wall_distances
from downforce.adelaide_event import RaceControl, _warning_posts
from downforce.grand_prix import GrandPrix
from downforce.intervention import Dispatch
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.rescue_posts import SITES
from downforce.storm import Conditions
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.vehicle import Car, Impact


class InterventionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.practice = Practice(cls.track)
        cls.road, cls.normal, _ = cross_sections(cls.track)
        cls.walls = wall_distances(cls.track)

    def setUp(self):
        self.dispatch = Dispatch(self.track)
        x, y = self.road[524] + self.normal[524] * 3
        self.car = Car(x, y, 0)

    def test_grid_pits_and_scrapes_do_not_trigger_a_response(self):
        d = self.dispatch
        d.observe(0, self.car, 0)
        self.car.impact = Impact(2, "front", "left")
        d.observe(0, self.car, 12)
        self.assertFalse(d.calls)
        self.car.vy = 11
        d.observe(0, self.car, 13)
        self.car.vy = 0
        gp = SimpleNamespace(
            race=SimpleNamespace(active=(0,), elapsed=19, retired=()),
            pits=SimpleNamespace(visits=[True]),
            cars=[self.car],
        )
        d.race_tick(gp, [], (0,))
        self.assertFalse(d.calls)

    def test_stopped_car_rejoins_mid_response(self):
        self.car.vy = 12
        self.dispatch.observe(0, self.car, 1)
        self.car.vy = 0
        self.dispatch.observe(0, self.car, 5.5)
        call = self.dispatch.calls[506]
        self.assertFalse(call.fire)
        self.assertEqual(call.suppression(call.arrival + 1), (0, 0))
        now = call.started + 3.2
        self.car.x += 3
        self.dispatch.stand_down(now, {0: self.car})
        returning = self.dispatch.calls[506]
        self.assertAlmostEqual(call.travel(now), returning.travel(now))
        self.assertLess(returning.travel(now + 1), returning.travel(now))
        self.dispatch.stand_down(now + 10, {0: self.car})
        self.assertFalse(self.dispatch.calls)

    def test_impacts_dispatch_distinct_crews_and_keep_the_access_clear(self):
        self.car.impact = Impact(13, "rear", "right")
        self.dispatch.observe(0, self.car, 12)
        self.dispatch.observe(1, self.car, 12)
        self.assertEqual(len(self.dispatch.calls), 2)
        self.assertTrue(all(SITES[k] == 1 for k in self.dispatch.calls))
        d = Dispatch(self.track)
        for s, side in SITES.items():
            d.calls.clear()
            self.car.x, self.car.y = self.road[s] + side * self.normal[s]
            call = d._send(0, self.car, 1, retired=True)
            self.assertEqual(call.post, s)
            self.assertGreaterEqual(abs(call.route), 3)

    def _failed_engine(self):
        gp = GrandPrix(self.practice, 3, 1967)
        gp.countdown = 0
        gp.cars[0].x, gp.cars[0].y = self.car.x, self.car.y
        gp.health[0].damage["Engine"] = 1
        for _ in range(12):
            gp.step()
        self.assertIn(0, gp.race.retired)
        self.assertEqual(gp.reasons[0], "Engine failure")
        return gp

    def test_engine_retirement_is_timed_and_survives_a_checkpoint(self):
        gp = self._failed_engine()
        call = gp.rescue.calls[506]
        self.assertTrue(call.fire)
        self.assertEqual(call.suppression(call.arrival), (1, 0))
        self.assertGreater(call.suppression(call.nozzle_on + 1)[1], 0)
        self.assertEqual(call.suppression(call.out)[0], 0)
        self.assertEqual(call.suppression(call.leave), (0, 0))
        original = gp.cars[0].x, gp.cars[0].y
        (car,) = gp.rescue.parked(gp, self.terrain, call.arrival)
        self.assertEqual((car.x, car.y, car.number, car.speed), (call.x, call.y, 7, 0))
        self.assertEqual(original, (gp.cars[0].x, gp.cars[0].y))
        self.assertFalse(list(gp.rescue.parked(gp, self.terrain, call.leave)))
        while gp.race.elapsed < call.nozzle_on + 0.5:
            gp.step()
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        other = GrandPrix(self.practice, 3, 1967)
        restore(other, data)
        self.assertEqual(snapshot(other), data)
        self.assertEqual(Conditions.sample(other, 1).responses, (call,))
        while gp.race.elapsed < call.leave + 12:
            gp.step()
            other.step()
        self.assertFalse(gp.rescue.calls)
        self.assertEqual(snapshot(gp), snapshot(other))
        self.assertEqual(sum("Fire extinguished" in line for _, line, _ in gp.board), 1)
        data["rescue"]["calls"][0]["post"] = -1
        with self.assertRaises(ValueError):
            restore(other, data)
        self.assertEqual(snapshot(gp), snapshot(other))

    def test_both_views_aim_the_same_nozzle_and_wave_yellow_until_clear(self):
        gp = self._failed_engine()
        call = gp.rescue.calls[506]
        gpu = SimpleNamespace(_mesh=lambda vertices: (None, None))
        control = RaceControl(gpu, self.track, self.terrain, 6)
        now = call.nozzle_on + 1.2
        poses = tuple(gp.rescue.parked(gp, self.terrain, now))
        conditions = Conditions(now, responses=(call,))
        frame = control.frame(None, conditions, poses=poses)
        self.assertEqual(set(frame.flags), _warning_posts(self.road, False, [call]))
        repeated = control.frame(None, conditions, poses=poses)
        self.assertIs(frame.crew, repeated.crew)
        (plume,) = frame.plumes
        self.assertTrue(0 < plume.heat < 1)
        self.assertEqual(plume.spray, 1)
        self.assertTrue(1 < math.dist(plume.nozzle, plume.source) < 6)
        models = [model for _, model in frame.crew]
        axis = next(
            m[:3, 1]
            for m in models
            if np.allclose(m[:3, 3] + 0.255 * m[:3, 1], plume.nozzle)
        )
        line = np.subtract(plume.source, plume.nozzle)
        self.assertAlmostEqual(axis @ line / np.linalg.norm(line), 1.0, places=5)
        cleared = control.frame(None, Conditions(call.leave + 20))
        self.assertFalse(cleared.flags)
        self.assertFalse(cleared.plumes)
        self.assertEqual(frame.plumes[0], plume)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_real_graphics_worker_during_an_engine_fire(self):
        import pygame as pg

        from downforce import graphics
        from downforce.renderer3d import CircuitRenderer
        from downforce.scene3d import Pose
        from downforce.scenery import Camera

        gp = self._failed_engine()
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        renderer = CircuitRenderer(self.track, grid_size=6, quality=graphics.STANDARD)
        self.addCleanup(renderer.close)
        cam = Camera(self.track, (768, 460))
        dst = pg.Surface(cam.size)
        x, y = self.road[516]
        nx, ny = self.normal[516]
        gp.cars[1].x, gp.cars[1].y, gp.cars[1].heading = x, y, math.atan2(-nx, ny)
        call = gp.rescue.calls[506]
        frames = []
        for now in (call.arrival, call.nozzle_on + 1, call.out + 2):
            poses = tuple(
                Pose.sample(i, gp.cars[i], renderer.terrain, elapsed=now)
                for i in gp.race.active
            )
            poses += tuple(gp.rescue.parked(gp, renderer.terrain, now))
            renderer.draw(
                dst, cam, poses, 1, 3, 0, 0, Conditions(now, responses=(call,))
            )
            frames.append(pg.surfarray.array3d(dst))
        self.assertFalse(np.array_equal(frames[0], frames[1]))
        self.assertFalse(np.array_equal(frames[1], frames[2]))
