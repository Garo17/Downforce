"""1989 car motion across the virtual pit lane and its handover to the jacks."""

import unittest
from dataclasses import replace
from itertools import pairwise

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import NAVY, chassis
from downforce.crew_motion import WheelChange, _jack
from downforce.pit3d import Work, _ease, _service
from downforce.pit_approach import distance, lane_pose, rolling_wheel
from downforce.pit_audio import _braking_89
from downforce.scene3d import Pose, loaded_wheels, transforms
from downforce.strategy import ENTRY, EXIT


class ApproachTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.car = Pose.sample(0, Car1989(0, 0, 0))

    def test_speed_and_suspension_join_the_service_without_a_jump(self):
        for seconds, limit in ((-ENTRY, 100 / 3.6), (EXIT, 120 / 3.6)):
            times = np.linspace(0, seconds, 241)
            x = np.array([distance(t) for t in times])
            runs = [lane_pose(self.car, d, t) for d, t in zip(x, times, strict=True)]
            self.assertGreater(abs(x[-1]), 40)
            self.assertTrue(np.all(np.diff([p.speed for p in runs]) > 0))
            self.assertGreater(runs[-1].speed, 15)
            self.assertLess(runs[-1].speed, limit)
            # Integrate across each frame with Simpson's rule to include the
            # brief torque cut as the car changes into second.
            mids = (times[1:] + times[:-1]) / 2
            speeds = [lane_pose(self.car, distance(t), t).speed for t in mids]
            np.testing.assert_allclose(
                np.diff(x) / np.diff(times),
                [
                    (a.speed + 4 * v + b.speed) / 6
                    for (a, b), v in zip(pairwise(runs), speeds, strict=True)
                ],
                atol=0.001,
            )
            self.assertAlmostEqual(runs[-1].y, 5.35)
            self.assertTrue(any(abs(p.steering) > (0.02 if seconds < 0 else 0.03) for p in runs))
            self.assertTrue(all(p.y == p.heading == p.steering == 0 for p in runs if abs(p.x) < 5))
        self.assertAlmostEqual(lane_pose(self.car, 0, -1e-6).pitch, lane_pose(self.car, 0, 0).pitch)
        self.assertAlmostEqual(
            lane_pose(self.car, 0, 0, 7).pitch, lane_pose(self.car, 0, 1e-6).pitch, places=6
        )
        self.assertGreater(lane_pose(self.car, 1, 0.4).pitch, 0)

    def test_carry_speed_then_brake_within_the_grip_of_the_1989_car(self):
        times = np.linspace(-ENTRY, 0, 481)
        poses = [lane_pose(self.car, distance(t), t) for t in times]
        xy = np.array([(p.x, p.y) for p in poses])
        velocity = np.gradient(xy, times, axis=0)
        speed = np.linalg.norm(velocity, axis=1)
        self.assertGreater(speed[0] * 3.6, 94)
        self.assertLess(speed.max() * 3.6, 97)
        self.assertGreater(speed[np.argmin(abs(xy[:, 0] + 30))] * 3.6, 90)
        self.assertAlmostEqual(distance(-1), -4.5)
        self.assertLess(distance(-ENTRY), -65)
        # Include the steering load and subtract drag when estimating the
        # combined acceleration the four slicks have to provide.
        wing = Car1989.wing
        acceleration = np.gradient(velocity, times, axis=0)
        drag = np.array([wing.drag(v) for v in speed])
        aero = np.array([wing.front_force(v) + wing.rear_force(v) for v in speed])
        grip = (9.81 + aero / Car1989.MASS) * Car1989.TYRE_GRIP
        tyres = acceleration + velocity * (drag / speed / Car1989.MASS)[:, None]
        self.assertLess(np.max(np.linalg.norm(tyres, axis=1) / grip), 1)
        self.assertGreater(-acceleration[:, 0].min(), 11)

    def test_nose_load_rebound_and_ground_clearance(self):
        loaded = lane_pose(self.car, distance(-2), -2)
        approach = lane_pose(self.car, distance(-3), -3)
        self.assertLess(loaded.pitch, approach.pitch - 0.015)
        self.assertGreater(lane_pose(self.car, 0, 0, 0.13).pitch, 0.005)
        self.assertLess(abs(lane_pose(self.car, 0, 0, 0.5).pitch), 0.0003)
        vertices = chassis(7)[:, :3]
        wing = vertices[(vertices[:, 0] > 1.8) & (vertices[:, 2] < 0.14)]
        for t in np.linspace(-ENTRY, 0.36, 264):
            travel = min(t, 0)
            car = lane_pose(self.car, distance(travel), travel, t)
            body = next(transforms(car))
            lowest = (wing @ body[2, :3]).min() + body[2, 3]
            self.assertGreater(lowest, 0.004, t)

    def test_wheel_travel_through_the_fast_lane_turn(self):
        hubs, angles = [], []
        for t in np.linspace(-ENTRY, 0, 241):
            car = lane_pose(self.car, distance(t), t)
            _, *wheels = transforms(car)
            hubs.append([m[:2, 3] for m in wheels])
            turns = []
            for i in range(4):
                spin = np.eye(4)
                rolling_wheel(spin, car, i)
                turns.append(np.arctan2(spin[0, 2], spin[2, 2]))
            angles.append(turns)
        arc = np.linalg.norm(np.diff(hubs, axis=0), axis=2)
        tread = np.diff(np.unwrap(angles, axis=0), axis=0) * [0.306, 0.306, 0.344, 0.344]
        np.testing.assert_allclose(tread, arc, atol=0.001)
        np.testing.assert_allclose(tread.sum(axis=0), arc.sum(axis=0), atol=0.001)

    def test_engine_follows_the_lane_then_blips_and_settles(self):
        idle = 2020
        approach = _braking_89(0, idle)
        for seconds in (-3, -2.4, -2, -1, -0.5):
            move, pan, *_ = _braking_89(1 + seconds / ENTRY, idle)
            self.assertAlmostEqual(pan / approach[1], distance(seconds) / distance(-ENTRY))
            car = lane_pose(self.car, distance(seconds), seconds)
            self.assertAlmostEqual(
                move, car.speed / lane_pose(self.car, distance(-ENTRY), -ENTRY).speed
            )
        coast = _braking_89(0.40, idle)
        blip = _braking_89(0.47, idle)
        self.assertEqual((coast[2], blip[2]), (2, 1))
        self.assertGreater(blip[3], coast[3] + 1000)
        self.assertGreater(blip[4], coast[4])
        self.assertEqual(_braking_89(1, idle), (0, 0, 1, idle, 0.04))

    def test_tyre_rotation_preserves_loaded_contact(self):
        for d in (-0.5, 1.5):
            # Once the rears have hooked up the hub has an extra turn and a half.
            car = lane_pose(replace(self.car, deflection=(0.01,) * 4), d, d)
            _, *hubs = transforms(car)
            loaded_wheels(car, hubs)
            for i, m in enumerate(hubs):
                rolling_wheel(m, car, i)
                radius = 0.306 if i < 2 else 0.344
                angle = d / radius
                if d > 0 and i >= 2:
                    angle += 1.5 * np.pi * 2
                np.testing.assert_allclose(m[:3, 2], (np.sin(angle), 0, np.cos(angle)), atol=1e-6)
                np.testing.assert_allclose(m[:3, :3] @ (m[3, 0], 0, m[3, 1]), (0, 0, 1), atol=1e-6)
                self.assertAlmostEqual(m[2, 3], radius - 0.01, places=6)

    def test_double_stop_rolls_to_mark_before_lift(self):
        visit = Work(self.car, "service", 0, 2, 0, True, None, None, 0, extended=True)
        for age in np.arange(0, 1.15, 0.01):
            job = replace(visit, service_age=age, tyre=age / 7, progress=age / 7)
            change = _service(job)
            # The first car must pass both the trolley and its operator.
            leaving = distance(age) + 5.8 * _ease(age, 0, 0.75) * (1 - _ease(age, 0.78, 2.5))
            for part in _jack((NAVY, True), change):
                x, y, _ = (part.vertices[:, :3] @ part.model[:3, :3].T + part.model[:3, 3]).T
                self.assertFalse(
                    ((abs(y) < 0.92) & (x <= leaving + 2.396) & (x > leaving - 1.63)).any(),
                    (part.name, age),
                )
            if job.x < 0:
                self.assertEqual(change.lift, 0)
            if age > 1.05:
                self.assertAlmostEqual(change.lift, 0.055)

    def test_handover_is_stationary_at_all_four_corners(self):
        poses = []
        for p in (0.4999, 0.5001):
            change = WheelChange(p)
            frame = []
            for i in range(4):
                m = np.eye(4)
                m[2, 3] = change.lift + (0.306 if i < 2 else 0.344)
                change.position_wheel(m, i)
                _, (x, y), _ = change.positions(i < 2)
                spare = np.eye(4)
                spare[:3, 3] = (x, y if i % 2 else -y, 0.306 if i < 2 else 0.344)
                change.position_spare(spare, i)
                used, fresh = (m, spare) if change.outgoing else (spare, m)
                np.testing.assert_allclose(used[:3, :3], np.eye(3), atol=1e-7)
                np.testing.assert_allclose(fresh[:3, :3], change.roll(i, 1)[:3, :3])
                frame.extend((used, fresh))
                self.assertAlmostEqual(abs(m[1, 3]), y)
            poses.append(frame)
        np.testing.assert_allclose(*poses, atol=1e-7)
