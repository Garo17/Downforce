"""Heat stays on the correct upright as the wheel turns, cools or comes off."""

import os
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.adelaide_1989 import Car1989
from downforce.car_mesh import suspension_mesh
from downforce.crew_motion import WheelChange
from downforce.intervention import Call, Dispatch
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose, loaded_wheels, transforms
from downforce.scenery import Camera
from downforce.track import Track


def parts(pose):
    body, *wheels = transforms(pose)
    loaded_wheels(pose, wheels)
    gear = suspension_mesh(
        body,
        wheels,
        pose.wheel_spin,
        vintage=pose.vintage,
        servicing=pose.vintage,
        brake_glow=pose.brake_glow,
    )
    return wheels, gear.reshape(4, -1, 10)


class RotorTests(unittest.TestCase):
    def test_spinning_vents_keep_their_caliper_and_heat_when_wheels_come_off(self):
        pose = replace(
            Pose.sample(0, Car1989(0, 0, 0)),
            brake_glow=(1.0, 0.75, 0.5, 0.25),
            deflection=(0.014,) * 4,
            steering=0.23,
        )
        wheels, gear = parts(pose)
        _, spun = parts(replace(pose, wheel_spin=1.13))
        change = WheelChange(0.5)
        for i, wheel in enumerate(wheels):
            self.assertGreater(wheel[3, 3], 2)
            packed_drop = wheel[3, 3] % 1
            change.position_wheel(wheel, i)
            self.assertEqual(wheel[3, 3], packed_drop)
            self.assertAlmostEqual(wheel[3, 3], pose.deflection[i], delta=1e-5)
            disc = gear[i, :, 9] >= 8
            self.assertTrue(disc.any())
            np.testing.assert_allclose(gear[i, disc, 9] - 8, pose.brake_glow[i])
            np.testing.assert_allclose(gear[i, :, :6], spun[i, :, :6], atol=1e-6)
            np.testing.assert_array_equal(gear[i, ~disc, 6:], spun[i, ~disc, 6:])
            self.assertGreater(abs(gear[i, disc, 6] - spun[i, disc, 6]).max(), 0.1)

    def test_parked_car_cools_on_the_race_clock_without_mutating_the_result(self):
        car = Car1989(0, 0, 0)
        car.disc_heat.temperature[0] = 860
        gp = SimpleNamespace(cars=[car], race=SimpleNamespace(retired_at={0: 100.0}))
        call = Call(0, 60, 0, 0.0, 0.0, 100.0, True, False)
        dispatch = SimpleNamespace(
            calls={1: call}, medical=[], recoveries=[], normal=[(0, 1)]
        )

        def heat(now):
            (pose,) = Dispatch.parked(dispatch, gp, None, now)
            return pose.brake_glow[0]

        self.assertLess(heat(104), heat(101))
        self.assertEqual(heat(110), 0)
        self.assertEqual(heat(100), car.disc_heat.glow[0])
        self.assertEqual(car.disc_heat.temperature[0], 860)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_front_discs_light_independently_in_the_driver_view(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        renderer = CircuitRenderer(track)
        self.addCleanup(renderer.close)
        dst = pg.Surface((914, 434))
        cam = Camera(track, dst.get_size())
        car = Car1989(*track.spawn)

        def frame():
            pose = Pose.sample(0, car, renderer.terrain)
            renderer.draw(dst, cam, (pose,), 0, 3, 0, 0)
            return pg.surfarray.array3d(dst).astype("i2")

        cold = frame()
        for i in (0, 1):
            car.disc_heat.temperature[i] = 700
            red = (frame() - cold)[:, :, 0]
            car.disc_heat.temperature[i] = 915
            hot = (frame() - cold)[:, :, 0]
            car.disc_heat.temperature[i] = 20
            halves = np.split(hot, 2)
            same, other = halves[i], halves[1 - i]
            self.assertGreater((same > 95).sum(), 80)
            self.assertFalse((other > 95).any())
            self.assertGreater(hot.sum(), 1.2 * red.sum())
        np.testing.assert_allclose(frame(), cold, atol=1)
