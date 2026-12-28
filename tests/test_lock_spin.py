"""Brake lock changes one wheel's rendered phase without moving its upright."""

import unittest
from dataclasses import replace
from math import remainder, tau
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.brakes import Brakes
from downforce.damage3d import parts
from downforce.geometry import Geometry
from downforce.scene3d import Pose
from downforce.suspension import factory
from downforce.tyre_1989 import lock_amount
from downforce.vehicle import Car

DT = 1 / 120


class SplitGrip:
    def surface_at(self, x, y):
        return 1

    def grip_at(self, x, y):
        return 0.4 if x > 0 and y < 0 else 1.6


def draw(pose, *, servicing=False):
    gpu = Mock(bodies={}, body_numbers={}, wheel_draws=set())
    gpu._mesh.side_effect = lambda data, dynamic=False: (object(), object(), Mock())
    frame = list(parts(gpu, pose, 1, servicing=servicing))
    gear = gpu._mesh.call_args_list[1].args[0]
    return [m for _, m in frame[1:5]], gear.reshape(4, -1, 10)


class WheelLockTests(unittest.TestCase):
    def test_lock_uses_opposing_demand_and_ignores_unloaded_or_failed_tyres(self):
        weak = (30, 1200, 2, -1.25, 0.6, 0, False, False, 0)
        full = (30, 1200, 0, -2.01, 0.6, 0, False, False, 0)
        self.assertEqual(lock_amount(weak, standalone=True), 0)
        self.assertGreater(lock_amount(weak, standalone=False), 0)
        self.assertEqual(lock_amount(full, standalone=True), 1)
        self.assertEqual(
            lock_amount((-30, 1200, 0, 2.01, *full[4:]), standalone=True), 1
        )
        for field, value in (
            (0, -30),
            (0, 10),
            (1, 0),
            (3, 2.01),
            (4, 0.02),
            (6, True),
            (7, True),
        ):
            invalid = list(full)
            invalid[field] = value
            self.assertEqual(lock_amount(invalid, standalone=True), 0)

    def test_one_wheel_stalls_then_regains_rolling_speed_without_a_phase_jump(self):
        for brakes in (None, Brakes()):
            with self.subTest(brakes=brakes):
                car = Car1989(0, 0, 0, number=8)
                car.brakes, car.vx = brakes, 30
                track = SplitGrip()
                car.step(DT, 0, 1, 0, track)
                locked = Pose.sample(1, car)
                self.assertAlmostEqual(locked.wheel_spin, 30 * DT / 0.33)
                phase = locked.wheel_spin + locked.wheel_spin_offsets[0]
                self.assertAlmostEqual(remainder(phase, tau), 0)
                self.assertEqual(locked.wheel_spin_offsets[1:], (0.0,) * 3)
                for i in range(25):
                    old = car.wheel_spin
                    car.step(DT, 0, 0, 0, track)
                    roll = remainder(car.wheel_spin - old, tau)
                    next_phase = car.wheel_spin + car.wheel_spin_offsets[0]
                    actual = remainder(next_phase - phase, tau)
                    self.assertGreater(actual, 0)
                    self.assertLessEqual(actual, roll + 1e-12)
                    if i == 0:
                        self.assertLess(actual, 0.2 * roll)
                    phase = next_phase
                self.assertAlmostEqual(actual, roll)
                self.assertAlmostEqual(
                    remainder(locked.wheel_spin + locked.wheel_spin_offsets[0], tau), 0
                )
        classic = Car(0, 0, 0)
        classic.vx = 30
        classic.step(DT, 0, 1, 0, SplitGrip())
        self.assertTrue(
            any(lock_amount(contact, True) for contact in classic._contacts)
        )
        self.assertEqual(Pose.sample(0, classic).wheel_spin_offsets, ())

    def test_rendered_disc_follows_the_wheel_under_steer_and_camber(self):
        car = Car1989(0, 0, 0, number=8)
        car.fit_suspension(
            replace(factory(), geometry=Geometry(-350, -200, 700, -35, 20))
        )
        pose = replace(
            Pose.sample(1, car),
            contacts=((0.0, 0.08, 0.19),) * 4,
            wheel_spin=0.8,
            brake_glow=(0.7, 0.6, 0.5, 0.4),
        )
        locked = replace(pose, wheel_spin_offsets=(1.4, 0, 0, 0))
        wheels, gear = draw(pose)
        spun, updated = draw(locked)
        np.testing.assert_allclose(wheels[0][:3, 3], spun[0][:3, 3], atol=1e-6)
        np.testing.assert_allclose(wheels[0][:3, 1], spun[0][:3, 1], atol=1e-6)
        self.assertGreater(np.max(abs(wheels[0][:3, 0] - spun[0][:3, 0])), 0.5)
        np.testing.assert_array_equal(wheels[1:], spun[1:])
        disc = gear[0, :, 9] >= 8
        np.testing.assert_allclose(gear[:, :, :6], updated[:, :, :6], atol=1e-6)
        np.testing.assert_array_equal(gear[1:], updated[1:])
        np.testing.assert_array_equal(gear[0, ~disc, 6:], updated[0, ~disc, 6:])
        self.assertGreater(np.max(abs(gear[0, disc, 6] - updated[0, disc, 6])), 0.1)
        service_wheels, service_gear = draw(pose, servicing=True)
        locked_wheels, locked_gear = draw(locked, servicing=True)
        np.testing.assert_array_equal(service_wheels, locked_wheels)
        np.testing.assert_array_equal(service_gear, locked_gear)
