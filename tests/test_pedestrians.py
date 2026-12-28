import math
import unittest
from types import SimpleNamespace

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grandstands import FRONT, STAIR_RUN, plan
from downforce.adelaide_villages import build_concourses, build_villages
from downforce.goldstone import _cell, _Grounds, _Mesh
from downforce.pedestrians import Pedestrians, _pose, routes, sample
from downforce.scene3d import rotation
from downforce.staff_attention import StaffAttention
from downforce.terrain import Terrain
from downforce.track import BARRIER, ROAD, Track


class PedestrianTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.walkers = tuple(routes(cls.track))

    def test_race_time_replays_an_independent_mix_of_stops_and_walks(self):
        self.assertEqual(self.walkers, tuple(routes(self.track)))
        self.assertEqual(len(self.walkers), len({w.key for w in self.walkers}))
        self.assertEqual({w.role for w in self.walkers}, {"customer", "fan", "vendor"})
        for role in ("customer", "fan", "vendor"):
            group = [w for w in self.walkers if w.role == role]
            self.assertGreater(len({w.variant for w in group}), 5)
            self.assertGreater(len({round(w.legs[0].speed, 2) for w in group}), 10)
            for now in (0, 41.125, 213.2):
                poses = [sample(w, now) for w in group]
                self.assertTrue(any(p.motion == 1 for p in poses))
                self.assertTrue(any(p.motion == 0 and p.pivot is None for p in poses))
                for w, p in zip(group, poses, strict=True):
                    sample(w, now + 134.75)
                    self.assertEqual(sample(w, now), p)

    def test_entire_paths_clear_the_circuit_and_staircases(self):
        banks = {bank.code: bank for bank in plan(self.track)}
        points = []
        for walker in self.walkers:
            path = np.array([(leg.x, leg.y) for leg in walker.legs])
            p = np.linspace(path, np.roll(path, 1, axis=0), 120).reshape(-1, 2)
            points.append(p)
            if walker.trackside:
                bank = banks[walker.key.split("/")[0]]
                delta = p - (bank.x, bank.y)
                depth = delta @ (bank.vx, bank.vy)
                along = delta @ (bank.vy, -bank.vx)
                self.assertGreater(depth.min(), FRONT + 0.8)
                for stair in bank.bays[1:-1]:
                    clear = (depth > FRONT + STAIR_RUN + 0.8) | (
                        abs(along - stair) > 1.4
                    )
                    self.assertTrue(clear.all(), walker.key)
        points = np.vstack(points)
        for offset in ((0, 0), (0.65, 0), (0, 0.65), (-0.65, 0), (0, -0.65)):
            self.assertFalse(
                np.isin(_cell(self.track, points + offset), (ROAD, BARRIER)).any()
            )

    def test_continuous_arrivals_turns_and_departures_across_loop_seam(self):
        for walker in self.walkers:
            for leg in walker.legs:
                start = leg.start - walker.phase
                self.assertGreater(leg.duration, 1.24)
                for t in (
                    start,
                    start + leg.duration,
                    start + leg.duration + 0.82,
                    start + leg.duration + leg.rest - 0.82,
                ):
                    before = sample(walker, t - 0.0001)
                    after = sample(walker, t + 0.0001)
                    self.assertLess(
                        math.hypot(before.x - after.x, before.y - after.y), 1e-5
                    )
                    self.assertLess(
                        abs(math.remainder(before.angle - after.angle, math.tau)), 1e-5
                    )
                    self.assertLess(max(before.motion, after.motion), 0.001)
                if leg.sip is not None:
                    p = sample(walker, start + leg.duration + leg.sip)
                    self.assertEqual(walker.role, "customer")
                    self.assertEqual(p.sip, 1)
                    self.assertIsNone(p.pivot)
                    self.assertEqual(p.motion, 0)

    def test_customers_and_tray_sellers_clear_the_queues(self):
        mesh = _Mesh(spectators=[])
        grounds = _Grounds(self.track, mesh)
        build_concourses(grounds)
        build_villages(grounds)
        queue = np.asarray(mesh.seats)[:, 1:3]
        self.assertGreater(len(queue), 100)
        for w in self.walkers:
            if w.trackside:
                continue
            path = np.asarray([(leg.x, leg.y) for leg in w.legs])
            for start, end in zip(path, np.roll(path, 1, axis=0), strict=True):
                direction = end - start
                delta = queue - start
                along = np.clip(delta @ direction / (direction @ direction), 0, 1)
                separation = np.linalg.norm(delta - along[:, None] * direction, axis=1)
                self.assertGreater(separation.min(), 0.95, w.key)

    def test_walk_speed_drives_stride_and_braking_distance(self):
        for walker in self.walkers:
            for leg in walker.legs:
                time = leg.start - walker.phase
                for t in (0.23, leg.duration / 2, leg.duration - 0.23):
                    pose = sample(walker, time + t)
                    before = sample(walker, time + t - 0.001)
                    after = sample(walker, time + t + 0.001)
                    speed = math.hypot(before.x - after.x, before.y - after.y) / 0.002
                    self.assertAlmostEqual(speed, leg.speed * pose.motion, places=5)
                    self.assertAlmostEqual(
                        pose.distance, math.hypot(pose.x - leg.x, pose.y - leg.y)
                    )

    def test_stopped_spectator_follows_cars_without_moving_feet(self):
        spectator = next(w for w in self.walkers if w.trackside and w.role == "fan")
        leg = spectator.legs[0]
        now = leg.duration + 1 - spectator.phase
        step = sample(spectator, now)
        base = rotation(step.angle)
        base[:3, 3] = step.x, step.y, self.terrain.sample(step.x, step.y)
        poses = []
        for side in (-1, 1):
            x, y, z, _ = base @ (11 * side, 14, 0, 1)
            car = SimpleNamespace(
                x=x, y=y, z=z, speed=21, heading=step.angle, number=8, vacant=False
            )
            poses.append(_pose(spectator, step, base, StaffAttention(now, (car,))))
        left, right = poses
        self.assertGreater(left[1, 1, 0] - right[1, 1, 0], 0.6)
        np.testing.assert_array_equal(left[2:], right[2:])

    def test_shadows_and_colour_reuse_pose_and_replay_seeks_rebuild_it(self):
        uploads = []

        def mesh(vertices):
            uploads.append(len(vertices))
            part = SimpleNamespace(render=lambda: None)
            return part, part

        group = Pedestrians(SimpleNamespace(_mesh=mesh), self.track, self.terrain)
        self.assertLess(len(uploads), 25 * 15)
        visitor = group.walkers[0]
        step = sample(visitor, 20)
        z = self.terrain.sample(step.x, step.y)
        camera = np.eye(4)
        camera[:3, 3] = (-step.x, -step.y, -z - 1)

        def draw(frame, layer):
            transforms = []
            matrix = SimpleNamespace(write=transforms.append)
            planes = np.vstack((camera[3] + camera[:3], camera[3] - camera[:3]))
            group.draw(matrix, camera, planes, layer, frame)
            return transforms

        frame = StaffAttention(20, ())
        shadow = draw(frame, 1)
        self.assertTrue(shadow)
        self.assertIn(0, group.transforms)
        self.assertLess(len(group.transforms), 6)
        self.assertEqual(shadow, draw(frame, 0))
        self.assertNotEqual(shadow, draw(StaffAttention(23, ()), 0))
        self.assertEqual(shadow, draw(StaffAttention(20, ()), 0))
        camera[:3, 3] = 5000
        self.assertEqual(draw(frame, 0), [])
