"""The lever animation follows accepted changes on a single 1989 manual car."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import shift_arm
from downforce.cockpit_arms import arm_pose, lever_transform
from downforce.damage3d import parts
from downforce.engine_specs import DF89, ENGINES
from downforce.gear_setup import GearSetup
from downforce.scene3d import Pose, rotation
from downforce.vehicle import Car


def advance(car, ticks):
    for _ in range(ticks):
        car._drive(1 / 120, car.speed, 0)
    return Pose.sample(0, car)


class LeverTests(unittest.TestCase):
    def test_factory_gearboxes_follow_the_car_even_with_equal_shift_times(self):
        for number in range(7, 33):
            with self.subTest(number=number):
                car = Car1989(0, 0, 0, number=number, spread=0)
                car.shift(1)
                pose = advance(car, 15)
                self.assertEqual(car.gear, 2)
                self.assertEqual(pose.manual_lever, number not in (9, 10))
                self.assertEqual(pose.shift_reach, 1.0 if pose.manual_lever else 0.0)

    def test_fitted_gearbox_takes_precedence_and_other_years_are_still(self):
        gp = Car(0, 0, 0)
        gp.fit_engine(ENGINES["V10"])
        gp.shift(1)
        self.assertFalse(advance(gp, 15).manual_lever)
        gp.fit_engine(DF89)
        for car in (gp, Car1989(0, 0, 0, number=10)):
            car.fit_gears(GearSetup())
            car.shift(1)
            self.assertEqual(advance(car, 15).shift_reach, 1)
            car.fit_gears(GearSetup(paddles=True))
            self.assertEqual(advance(car, 0).shift_reach, 0)
            car.shift(1)
            self.assertFalse(advance(car, 15).manual_lever)
            self.assertIsNone(car.lever_shift)
            car.fit_gears(None)
            self.assertEqual(advance(car, 0).manual_lever, car is gp)

    def test_shift_is_independent_of_frames_and_recovers_from_rapid_changes(self):
        car = Car1989(0, 0, 0)
        car.gear = 4
        car.shift(-1)
        before = advance(car, 6)
        self.assertAlmostEqual(before.shift_reach, 0.5)
        self.assertEqual(before.shift_throw, -1)
        self.assertEqual(advance(car, 0), before)
        at_lever = advance(car, 15)
        self.assertEqual((at_lever.shift_reach, at_lever.shift_throw), (1, 1))
        returning = advance(car, 11)
        self.assertTrue(0 < returning.shift_reach < 1)
        car.shift(-1)
        self.assertAlmostEqual(advance(car, 0).shift_reach, returning.shift_reach)
        at_lever = advance(car, 15)
        self.assertEqual((at_lever.shift_reach, at_lever.shift_throw), (1, -1))
        self.assertEqual(advance(car, 35).shift_reach, 0)
        self.assertEqual(car.gear, 2)
        self.assertAlmostEqual(before.shift_reach, 0.5)

    def test_rejected_or_nonexistent_changes_never_move_the_hand(self):
        car = Car1989(0, 0, 0)
        car.gear, car.vx = 6, 87
        for request in (1, 0, -1):
            car.shift(request)
            self.assertEqual(car.gear, 6)
            self.assertEqual(advance(car, 15).shift_reach, 0)

    def test_missed_gate_holds_the_lever_until_the_automatic_retry(self):
        car = Car(0, 0, 0)
        car.fit_engine(DF89)
        car.fit_gears(GearSetup(mode=2))
        car.vx = 26
        car.rpm = car.REDLINE_RPM * car.speed / car.REDLINE_SPEED[1]
        car._drive(1 / 120, 26, 1)
        car.clutch.skill, car.clutch.seed = 0.1, 1972
        car.shift(1)
        self.assertEqual(car.clutch.retry, 2)
        neutral = advance(car, 50)
        self.assertEqual((neutral.shift_reach, neutral.shift_throw), (1, 0))
        second = advance(car, 24)
        self.assertEqual(car.gear, 2)
        self.assertEqual((second.shift_reach, second.shift_throw), (1, -1))
        self.assertEqual(advance(car, 30).shift_reach, 0)

    def test_left_hand_steers_and_right_hand_reaches_the_knob(self):
        column = rotation(y=0.25)
        column[:3, 3] = (0.385, 0, 0.601)
        for angle in (-0.8, 0, 0.8):
            left = arm_pose(column, angle, -1)
            for throw in (-1, 1):
                np.testing.assert_array_equal(arm_pose(column, angle, -1, 1, throw), left)
                right, sleeve = arm_pose(column, angle, 1, 1, throw)
                np.testing.assert_allclose(right[:, 3], lever_transform(throw)[:, 3], atol=1e-6)
                self.assertGreater(sleeve[1, 3], 0.15)

    def test_field_arm_upload_survives_damage_and_restores_once(self):
        gpu = Mock(bodies={}, grid_cache=None)
        body, suspension = Mock(), Mock()
        buffers = iter((body, suspension))

        def mesh(data, dynamic=False):
            if not dynamic:
                return ("wheel", "shadow")
            buf = next(buffers)
            buf.size = data.nbytes
            return ("mesh", "shadow", buf)

        gpu._mesh.side_effect = mesh
        car = Car1989(0, 0, 0, number=11)
        car.shift(1)
        advance(car, 15)
        pose = Pose.sample(4, car)
        arm = shift_arm(pose.number)
        list(parts(gpu, pose, 0))
        list(parts(gpu, pose, 0))
        self.assertEqual(body.write.call_count, 1)
        self.assertEqual(body.write.call_args.kwargs["offset"], body.size - arm.rest.nbytes)
        damaged = replace(pose, front=1)
        list(parts(gpu, damaged, 0))
        self.assertEqual(body.write.call_count, 3)
        np.testing.assert_array_equal(body.write.call_args.args[0], arm.vertices(1, pose.shift_throw))
        reset = replace(damaged, shift_reach=0)
        list(parts(gpu, reset, 0))
        list(parts(gpu, reset, 0))
        self.assertEqual(body.write.call_count, 4)
        self.assertIs(body.write.call_args.args[0], arm.rest)
