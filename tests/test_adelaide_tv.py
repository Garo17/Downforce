"""The physical lens, operator and view through the camera share one pan axis."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce import tv_mesh
from downforce.adelaide import CIRCUIT, cross_sections
from downforce.adelaide_tv import Television
from downforce.cockpit import Cockpit
from downforce.goldstone import _Mesh, _Site, scenery_mesh
from downforce.scene3d import Pose
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.vehicle import Car


class CachedBroadcastTests(unittest.TestCase):
    def television(self):
        gpu = SimpleNamespace(_mesh=lambda data: (None, None))
        road = np.column_stack((np.arange(3780), np.zeros(3780)))
        terrain = SimpleNamespace(sample=lambda x, y: x * 0.01 + y * 0.02)
        return Television(gpu, road, terrain, False)

    def test_replay_uses_highest_foot_and_keeps_station_order(self):
        tv = self.television()
        site = _Site(_Mesh(), (209, 8), (0.6, -0.8))
        site.box(0, 0, 0, 3, 4, 1, 0)
        site.mesh.foundation(0, site.ox, site.oy)
        tv.install(site, 209, 7, deck=6)
        tv.press.install(site, 650)
        tv.press.install(site, 206)
        tv.install(site, 643, 0)
        saved = tv.locations()
        self.assertEqual(saved.shape, (4, 8))
        self.assertGreater(saved[0, -1], tv.terrain.sample(site.ox, site.oy))
        restored = self.television()
        restored.restore(saved)
        np.testing.assert_array_equal(restored.locations(), saved)
        self.assertEqual(tuple(restored.posts), (209, 643))
        self.assertEqual(tuple(restored.press.pairs), (650, 206))
        for now in (None, 2.0, 8.5, 21.0):
            for (_, old), (_, new) in zip(
                tv.frame((), now=now), restored.frame((), now=now), strict=True
            ):
                np.testing.assert_array_equal(old, new)

    def test_invalid_table_does_not_install_a_partial_crew(self):
        tv = self.television()
        locations = np.array([(643, 0, 0, 10, 3, 0, 1, 0), (1, -1, 0, 10, 2, 0, 1, 0)], "f8")
        with self.assertRaises(ValueError):
            tv.restore(locations)
        self.assertFalse(tv.posts)
        self.assertFalse(tv.press.pairs)


class BroadcastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Track(CIRCUIT)
        cls.terrain = Terrain(track)
        cls.road, cls.normal, _ = cross_sections(track)
        gpu = SimpleNamespace(_mesh=lambda data: (Mock(), Mock()))
        cls.tv = Television(gpu, cls.road, cls.terrain, False)
        scenery_mesh(track, cls.terrain, television=cls.tv)

    def setUp(self):
        self.tv.frame(())

    def car(self, station, elapsed, number=7, lateral=0, speed=60):
        x, y = self.road[station] + self.normal[station] * lateral
        return SimpleNamespace(
            x=x,
            y=y,
            z=self.terrain.sample(x, y),
            number=number,
            elapsed=elapsed,
            speed=speed,
        )

    def assert_framed(self, post, car):
        self.assertEqual(post.number, car.number)
        target = np.array((car.x, car.y, car.z + 0.54))
        direction = target - post.eye
        np.testing.assert_allclose(
            post.lens[:3, 1], direction / np.linalg.norm(direction), atol=1e-6
        )
        np.testing.assert_array_equal(post.lens[:3, 3], post.eye)
        np.testing.assert_array_equal(post.pan[:3, 0], post.lens[:3, 0])
        np.testing.assert_array_equal(post.pan[:3, 2], (0, 0, 1))

    def test_all_actual_scaffolds_and_jibs_follow_cars_in_three_dimensions(self):
        self.assertEqual(len(self.tv.posts), 15)
        self.assertEqual(
            {s for s, post in self.tv.posts.items() if post.remote}, {643, 1432, 2955}
        )
        for station, post in self.tv.posts.items():
            with self.subTest(station=station):
                self.tv.frame(())
                for offset in range(-75, 45, 3):
                    car = self.car(station + offset, 5 + offset / 60, lateral=1.5)
                    self.tv.frame((car,))
                    self.assert_framed(post, car)
                if not post.remote:
                    self.assertAlmostEqual(
                        post.eye[2] - post.base[2, 3], tv_mesh.AXIS, places=5
                    )

    def test_pack_holds_one_car_then_returns_smoothly_past_other_traffic(self):
        station = 2072
        post = self.tv.posts[station]
        for d in range(-25, 46):
            lead = self.car(station + d, 2 + d / 60)
            second = self.car(station + d - 80, lead.elapsed, number=8)
            state = self.tv.frame((lead, second))
            self.assert_framed(post, lead)
            self.assertIs(state, self.tv.frame((second, lead)))
        outgoing = post.lens.copy()
        angles = [(post.yaw, post.pitch)]
        for step in range(1, 181):
            # Four cars cross the tower's window during the return pan.
            pack = tuple(
                self.car(station - 35 + step - 30 * j, 2.75 + step / 60, 8 + j)
                for j in range(4)
            )
            self.tv.frame(pack)
            self.assertIsNone(post.number)
            if step <= 23:
                np.testing.assert_array_equal(post.lens, outgoing)
            angles.append((post.yaw, post.pitch))
        np.testing.assert_allclose(angles[-1], post.standby)
        steps = np.diff(np.unwrap(angles, axis=0), axis=0)
        speeds = np.linalg.norm(steps, axis=1) * 60
        self.assertLessEqual(max(speeds), 1.5)
        self.assertGreater(max(speeds), 1)
        self.assertLess(max(abs(np.diff(speeds))), 0.1)
        self.assertTrue(np.all(steps[:, 0] <= 1e-8))
        # A fast car already past the waiting lens would outrun the pickup
        # pan. Take the next one and check framing all the way through.
        for d in range(-37, 46):
            car = self.car(station + d, 5.8 + (d + 37) / 60, 13)
            ahead = self.car(station + d + 15, car.elapsed, 12)
            self.tv.frame((ahead, car))
            self.assert_framed(post, car)

    def test_aim_is_local_and_a_parked_car_does_not_block_the_next_one(self):
        tower = self.tv.posts[2072]
        jib = self.tv.posts[643]
        parked = self.car(2072, 1, speed=0)
        self.tv.frame((parked,))
        self.assert_framed(tower, parked)
        first = self.car(2002, 2, 9)
        other = self.car(605, 2, 11)
        self.tv.frame((first, other, parked))
        self.assert_framed(tower, first)
        self.assert_framed(jib, other)
        # Restart elsewhere at the same timestamp, then rewind the replay.
        self.tv.frame((other,))
        self.assertIsNone(tower.number)
        self.tv.frame((parked,))
        self.assert_framed(tower, parked)
        self.assertIsNone(jib.number)

    def test_pickup_selects_only_cars_with_time_to_frame_the_pass(self):
        station = 2072
        post = self.tv.posts[station]
        for speed, expected in ((20, 8), (80, 9)):
            self.tv.frame((self.car(station + 150, 1),))
            pack = tuple(
                self.car(station + d, 1.05, n, speed=speed)
                for n, d in ((7, 48), (8, -20), (9, -60), (10, -90))
            )
            self.tv.frame(pack)
            self.assertEqual(post.number, expected)
            self.tv.frame(())
        self.tv.frame((self.car(station + 150, 2),))
        self.tv.frame((self.car(station + 10, 2.1), self.car(station - 3, 2.1, 8)))
        self.assertIsNone(post.number)
        np.testing.assert_allclose((post.yaw, post.pitch), post.standby)

    def test_replay_seek_cancels_a_return_pan(self):
        post = self.tv.posts[643]
        self.tv.frame((self.car(688, 10),))
        self.tv.frame((self.car(730, 10.7),))
        self.assertIsNone(post.number)
        car = self.car(610, 5)
        self.tv.frame((car,))
        self.assert_framed(post, car)

    def test_reverse_uses_the_other_approach(self):
        self.tv.direction = -1
        self.addCleanup(setattr, self.tv, "direction", 1)
        car = self.car(2150, 5)
        self.tv.frame((car,))
        self.assert_framed(self.tv.posts[2072], car)

    def test_mirror_retains_its_own_driver_and_both_passes_use_the_same_matrices(self):
        station = 2072
        car = Car(*self.road[station], 0)
        pose = Pose.sample(0, car, self.terrain, elapsed=3)
        rear = Cockpit(
            SimpleNamespace(), (pose,), 0, (768, 160), self.terrain, rear=True
        )
        frame = self.tv.frame((rear.driver,))
        self.assert_framed(self.tv.posts[station], pose)
        matrix = Mock()
        for layer in (0, 1):
            matrix.reset_mock()
            self.tv.draw(matrix, np.zeros((6, 4)), frame, layer)
            transforms = matrix.write.call_args_list
            if layer == 0:
                colour = transforms
            else:
                self.assertEqual(colour, transforms)
        self.assertIn(
            unittest.mock.call(self.tv.posts[station].lens.T.tobytes()), colour
        )
        matrix.reset_mock()
        self.tv.draw(matrix, np.tile((0, 0, 0, -1), (6, 1)), frame, 0)
        matrix.write.assert_not_called()

    def test_waiting_operators_vary_independently_with_both_hands_on_controls(self):
        first = self.tv.frame((), now=9)
        after = self.tv.frame((), now=12.75)
        self.assertIs(after, self.tv.frame((), now=12.75))
        glances = []
        for station in (643, 982, 2072):
            post = self.tv.posts[station]
            operator, _, _ = self.tv.operators[station]
            base, body, head = [
                next(matrix for other, matrix in after if other is part)
                for part in operator
            ]
            before = next(matrix for other, matrix in first if other is operator[2])
            self.assertFalse(np.allclose(before, head))
            glances.append(np.linalg.solve(body, head))
            _, y, z = tv_mesh.grip_axis(post.remote)
            for x in (-0.205, 0.205) if post.remote else (-0.31, 0.31):
                grip = np.array((x, y, z, 1))
                np.testing.assert_allclose(body @ grip, base @ grip, atol=1e-6)
            np.testing.assert_allclose((post.yaw, post.pitch), post.standby)
        self.assertFalse(np.allclose(glances[0], glances[1]))
        self.assertFalse(np.allclose(glances[1], glances[2]))

    def test_feet_stay_inside_the_swivel_and_clear_the_fixed_tripod(self):
        for index in range(12):
            tower = tv_mesh.tower(index)
            feet = tower[tower[:, 2] == 0, :2]
            r = np.linalg.norm(feet, axis=1)
            self.assertGreater(r.min(), 0.64)
            self.assertLess(r.max(), 1.23)
            self.assertTrue(np.isfinite(tower).all())
        for remote in (False, True):
            camera = tv_mesh.camera(remote)
            glass = camera[camera[:, 1] > 0.66, :3]
            self.assertGreater(len(glass), 0)
            self.assertTrue(np.isfinite(camera).all())
