"""The driver is integrated once per car, independently of camera and frame rate."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.cockpit import Cockpit
from downforce.damage3d import parts
from downforce.driver_1989_mesh import helmet_pose
from downforce.driver_head import HeadPose
from downforce.duel import resolve
from downforce.scene3d import Pose
from downforce.vehicle import Car

DT = 1 / 120
ROAD = SimpleNamespace(surface_at=lambda x, y: 1)


class DriverHeadTests(unittest.TestCase):
    def test_load_direction_lag_limits_and_recovery(self):
        for sign in (-1, 1):
            car = Car(0, 0, 0)
            car.steering = 0.13 * sign
            car.rpm = 0
            neck = car.neck
            for i in range(100):
                neck.advance(DT, car, 40, -2 * sign, 2 * sign, 0)
                if i == 0:
                    early = neck.pose(7)
            head = neck.pose(7)
            self.assertTrue(0 < sign * early.yaw < sign * head.yaw < 0.55)
            self.assertTrue(0 < sign * early.pitch < sign * head.pitch < 0.18)
            self.assertTrue(0 < sign * early.roll < sign * head.roll < 0.20)
            posed = replace(Pose.sample(0, car), head=head)
            crown = helmet_pose(posed) @ [0.031, 0, 0.88, 1]
            self.assertGreater(sign * (crown[0] - 0.031), 0.02)
            self.assertLess(sign * crown[1], -0.02)
            car.steering = 0
            for _ in range(120):
                neck.advance(DT, car, 0, 0, 0, 0)
            np.testing.assert_allclose(neck.pose(7), HeadPose(), atol=1e-5)

    def test_kerb_pulse_and_vibration_follow_simulation_time(self):
        road = SimpleNamespace(surface_at=ROAD.surface_at, bump_at=lambda x, y: 0.02 if x > 0 else 0)
        flat, kerb = Car(0, 0, 0), Car(0, 0, 0)
        for car in (flat, kerb):
            car.vx, car.gear = 32, 3
        samples = []
        for _ in range(6):
            flat.step(DT, 0, 0, 0, ROAD)
            kerb.step(DT, 0, 0, 0, road)
            samples.append(Pose.sample(0, flat).head)
        self.assertLess(kerb.neck.heave, -0.002)
        self.assertEqual(flat.neck.heave, 0)
        self.assertGreater(np.ptp([p.heave for p in samples]), 0.0003)
        self.assertNotEqual(flat.neck.pose(7), flat.neck.pose(8))
        last = Pose.sample(0, flat)
        flat.step(0, 0, 0, 1, ROAD)
        self.assertEqual(Pose.sample(0, flat).head, last.head)
        for _ in range(100):
            flat.step(DT, 0, 0.9, 0.65, ROAD)
        self.assertGreater(flat.neck.pitch, 0.04)
        self.assertGreater(flat.neck.roll, 0.03)
        self.assertGreater(flat.neck.yaw, 0.05)
        self.assertEqual(last.head, samples[-1])

    def test_drivers_glance_during_a_clean_pass_then_look_ahead(self):
        left, right = Car(0, 0, 0), Car(0, 3, 0)
        left.vx = right.vx = 30
        right.road_height = 4
        self.assertFalse(resolve(ROAD, left, right))
        self.assertEqual(left.neck.cooldown, 0)
        right.road_height = 0
        for tick in range(120):
            for car in (left, right):
                car.step(DT, 0, 0, 0, ROAD)
            self.assertFalse(resolve(ROAD, left, right))
            if tick == 30:
                self.assertGreater(left.neck.yaw, 0.4)
                self.assertLess(right.neck.yaw, -0.4)
        self.assertAlmostEqual(left.neck.yaw, 0, places=3)
        self.assertEqual(left.vx, right.vx)

    def test_collision_kicks_opposing_necks_and_headrests_limit_travel(self):
        rear, front = Car(0, 0, 0), Car(4, 0, 0)
        rear.vx, front.vx = 42, 20
        self.assertTrue(resolve(ROAD, rear, front))
        self.assertGreater(rear.neck.pitch_rate, 0)
        self.assertLess(front.neck.pitch_rate, 0)
        for _ in range(90):
            rear.neck.impulse(np.pi / 2, -60, -45)
            rear.neck.advance(DT, rear, 35, -3, 2, 0)
        head = rear.neck.pose(7)
        self.assertTrue(0.15 < head.pitch <= 0.21)
        self.assertTrue(0.17 < head.roll <= 0.23)

    def test_engine_and_grass_shake_more_than_coasting_on_asphalt(self):
        def amplitude(revs, grass):
            car = Car(0, 0, 0)
            car.rpm = revs * car.REDLINE_RPM
            car.step(DT, 0, 0, 0, SimpleNamespace(surface_at=lambda x, y: 0 if grass else 1))
            samples = []
            for _ in range(120):
                car.neck.advance(DT, car, 52, 0, 0, 0)
                samples.append(car.neck.pose(7).heave)
            return np.std(samples)

        coast = amplitude(0.2, False)
        self.assertGreater(amplitude(1, False), 1.5 * coast)
        self.assertGreater(amplitude(0.2, True), 3 * coast)

    def test_head_moves_without_rebuilding_chassis_or_moving_mirrors(self):
        for car in (Car(0, 0, 0), Car1989(0, 0, 0, number=8)):
            gpu = Mock(bodies={}, wheels=((object(), None), (object(), None)), grid_cache=None)
            gpu._mesh.side_effect = lambda data, dynamic=False: (
                (data, None, Mock(size=data.nbytes)) if dynamic else (data, None)
            )
            p = Pose.sample(1, car)
            turned = replace(p, head=HeadPose(0.44, 0.06, 0.10, 0.003))
            rest = list(parts(gpu, p, 0))
            moving = list(parts(gpu, turned, 0))
            for i in range(len(rest)):
                self.assertIs(rest[i][0][0], moving[i][0][0])
                if i != 5:
                    np.testing.assert_array_equal(rest[i][1], moving[i][1])
            np.testing.assert_allclose(moving[5][1], moving[0][1] @ helmet_pose(turned))
            self.assertGreater(moving[5][1][1, 0], 0.35)
            self.assertEqual(len(list(parts(gpu, replace(turned, vacant=True), 0))), 6)

            def view(pose, rear=False):
                return Cockpit(SimpleNamespace(), [pose], 1, (1280, 720), rear=rear).matrix

            self.assertFalse(np.array_equal(view(p), view(turned)))
            np.testing.assert_array_equal(view(p, True), view(turned, True))
