"""Per-contact smoke, skid marks and the lifetime of a DF-89 lock-up."""

import math
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pygame as pg

from downforce.adelaide_1989 import Car1989
from downforce.brakes import Brakes
from downforce.lockup_1989 import Lockups
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.stint import Stint
from downforce.track import ROAD, Track
from downforce.trails import Trails
from downforce.vehicle import Car
from downforce.wheel_data import Wheel


class Straight:
    width, height = 103, 46
    cells = np.ones((92, 206), "u1")

    def surface_at(self, x, y, z=None):
        return ROAD if 8 <= y < 34 else 0


def contacts(index, demand=2.0):
    return [Wheel(36, 1450, 0, -demand if i == index else -0.8, 0.85) for i in range(4)]


def driver(index=0):
    car = Car1989(10, 20, 0)
    car.vx = 36
    car.wheels = contacts(index)
    return car


class LockupTests(unittest.TestCase):
    def test_only_the_locked_corner_marks_and_smokes_even_with_grid_slip_filtered(self):
        for i in range(4):
            car = driver(i)
            trails = Trails(Straight())
            trails._mark = Mock()
            for tick in range(25):
                car.x = 10 + 0.3 * tick
                trails.capture(0, car, tick / 120, True, slip=0 if tick % 2 else 1)
                self.assertEqual(trails.emissions[7][-1], 0)
            self.assertEqual(trails._mark.call_count, 24)
            axle = car.FRONT if i < 2 else -car.REAR
            y = car.y + (1 if i % 2 else -1) * car.HALF_TRACK
            _, end, width, _ = trails._mark.call_args.args
            self.assertEqual(end, pg.Vector2(car.x + axle, y))
            self.assertEqual(width, 0.21 if i < 2 else 0.29)
            smoke = trails.lockups.snapshot(0.2)
            self.assertGreater(len(smoke), 10)
            self.assertLess(abs(smoke[-1].x - end.x), 0.4)
            self.assertTrue(all(abs(p.y - y) < 0.4 for p in smoke))
            self.assertGreater(smoke[-1].alpha, smoke[0].alpha)
            trails.restart()
            self.assertIsNone(trails.lockups)

    def test_light_braking_turn_in_and_wheelspin_are_not_locks(self):
        car = driver()
        trails = Trails(Straight())
        for contact in (Wheel(36, 1450, 0, -1.28, 0.9), Wheel(36, 1450, 2.2)):
            car.wheels = [contact] * 4
            for i in range(12):
                car.x += 0.3
                trails.capture(0, car, i / 120, True, slip=1)
                self.assertEqual(trails.emissions[7][-1], 0)
        car.wheels = [Wheel(36)] * 2 + [Wheel(36, 1400, 0, 1.9)] * 2
        trails.capture(0, car, 0.2, False, slip=1)
        self.assertEqual(trails.emissions[7][-1], 1)
        self.assertFalse(trails.lockups.snapshot(0.2))
        other = Trails(Straight())
        car = Car(10, 20, 0)
        car.vx = 36
        other.capture(0, car, 0, True, slip=0.8)
        self.assertEqual(other.emissions[7][-1], 0.8)
        self.assertIsNone(other.lockups)

    def test_a_chirp_a_teleport_and_an_off_road_patch_do_not_make_a_cloud(self):
        car = driver()
        layer = Lockups()
        mark = Mock()
        for i in range(4):
            car.x += 0.3
            layer.capture(0, car, i / 120, Straight(), mark)
        self.assertEqual(mark.call_count, 3)
        car.x += 25
        layer.capture(0, car, 4 / 120, Straight(), mark)
        car.y = 8.1
        for i in range(5, 40):
            car.x += 0.3
            layer.capture(0, car, i / 120, Straight(), mark)
        self.assertEqual(mark.call_count, 3)
        self.assertFalse(layer.snapshot(0.35))

    def test_same_slide_at_two_rates_drifts_and_dissipates_after_release(self):
        def slide(rate):
            car = driver()
            layer = Lockups()
            for i in range(rate // 2 + 1):
                car.x = 10 + 36 * i / rate
                layer.capture(0, car, i / rate, Straight(), Mock())
            car.wheels = [Wheel(36)] * 4
            layer.capture(0, car, 0.51, Straight(), Mock())
            return layer

        layer = slide(120)
        before = layer.snapshot(0.51)
        np.testing.assert_allclose(slide(60).snapshot(0.51), before, atol=1e-9)
        later = layer.snapshot(0.8)
        self.assertEqual(len(later), len(before))
        self.assertGreater(later[-1].x, before[-1].x)
        self.assertGreater(later[-1].lift, before[-1].lift)
        self.assertGreater(later[-1].radius, before[-1].radius)
        self.assertLess(later[-1].alpha, before[-1].alpha)
        self.assertEqual(layer.snapshot(0.51), before)
        self.assertFalse(layer.snapshot(2))

    def test_gp_grip_threshold_wind_and_wet_road(self):
        def fleet(water, wind):
            car = driver()
            car.wheels = contacts(1, 1.35)
            car.brakes = Brakes("Carbon")
            stint = Stint(1, 20)
            stint.set_water(water, 36)
            gp = SimpleNamespace(
                cars=[car], stints=[stint], surface=None, climate=SimpleNamespace(wind=(0, wind))
            )
            trails = Trails(Straight())
            for i in range(31):
                car.x += 0.3
                trails.fleet(gp, (0,), i / 120)
            return trails.lockups.snapshot(0.5)

        dry, damp = fleet(0, 0), fleet(0.2, 3)
        self.assertGreater(dry[-1].alpha, damp[-1].alpha)
        self.assertAlmostEqual(damp[-1].y - dry[-1].y, 3 * dry[-1].age)
        self.assertFalse(fleet(0.6, 0))

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_chase_and_solo_mirror_draw_the_same_live_slide(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        renderer = CircuitRenderer(track)
        self.addCleanup(renderer.close)
        camera = Camera(track, (914, 434))
        camera.zoom = 42
        trails = camera.trails = Trails(track)
        surface = pg.Surface(camera.size)
        car = Car1989(*track.spawn)
        x, y, angle = track.spawn
        c, s = math.cos(angle), math.sin(angle)
        car.vx, car.vy = 36 * c, 36 * s
        car.wheels = contacts(1)
        for tick in range(61):
            car.x = x + c * (tick - 60) * 0.3
            car.y = y + s * (tick - 60) * 0.3
            trails.capture(0, car, tick / 120, True)
        pose = Pose.sample(0, car, renderer.terrain, elapsed=0.5)

        def frames():
            renderer.draw(surface, camera, (pose,), 0, 3, 0, 0)
            renderer.draw(surface, camera, (pose,), 0, 1, 0, 0)
            return [pg.surfarray.array3d(s).astype("i2") for s in (renderer.mirror, surface)]

        smoke = frames()
        # Keep the same skid marks, fragments, car, clock and camera.
        trails.lockups = None
        for loaded, clear in zip(smoke, frames(), strict=True):
            self.assertGreater(np.count_nonzero(loaded - clear > 8), 100)
