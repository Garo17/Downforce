"""Shared human meshes and Adelaide signal placement without an OpenGL context."""

import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce import finish_flag
from downforce.adelaide import CIRCUIT
from downforce.adelaide_event import _MOTION, _POSTS, RaceControl, Signals, _stand
from downforce.goldstone import _Mesh, _Site
from downforce.marshal_mesh import (
    ELBOW,
    FINISH_MOTION,
    _brace,
    marshal,
    signal_arm,
    signal_parts,
    signal_tick,
    signalling_arm,
    signalling_body,
    waiting,
)
from downforce.race_control import Neutral
from downforce.scene3d import Pose
from downforce.spectator_events import Moment
from downforce.storm import Conditions
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.vehicle import Car


def _check_mesh(test, data):
    test.assertEqual(data.dtype, np.float32)
    test.assertFalse(data.flags.writeable)
    test.assertTrue(np.isfinite(data).all())
    np.testing.assert_allclose(np.linalg.norm(data[:, 3:6], axis=1), 1, atol=2e-6)
    faces = data.reshape(-1, 3, 10)
    a, b, c = faces[:, :, :3].transpose(1, 0, 2)
    cross = np.cross(b - a, c - a)
    test.assertTrue(((cross * faces[:, :, 3:6].mean(axis=1)).sum(axis=1) > 0).all())


class MarshalMeshTests(unittest.TestCase):
    def test_finish_uses_both_arms_and_alternates_the_two_low_cuts(self):
        for mesh in finish_flag.meshes():
            _check_mesh(self, mesh)
        tips = []
        for tick in range(FINISH_MOTION):
            pose = finish_flag.pose(tick)
            for sign, (upper, lower) in ((1, pose.right), (-1, pose.left)):
                elbow = upper @ (0, 0.315, 0, 1)
                np.testing.assert_allclose(elbow, lower[:, 3], atol=1e-6)
                palm = lower @ (0, 0.346, 0, 1)
                grip = pose.pole @ finish_flag._grip(sign)
                np.testing.assert_allclose(palm, grip[:, 3], atol=1e-6)
            tips.append(pose.pole @ (0, 0.028, 1.088, 1))
        tips = np.array(tips)
        self.assertGreater(tips[:, 2].max(), 2.15)
        low = tips[tips[:, 2] < 0.8]
        self.assertLess(low[:, 0].min(), -0.65)
        self.assertGreater(low[:, 0].max(), 0.8)
        # Include the join from the last frame to the first.
        delta = np.roll(tips, 1, axis=0) - tips
        self.assertLess(np.linalg.norm(delta, axis=1).max(), 0.16)

    def test_free_glove_stays_on_the_rail_during_a_full_sweep(self):
        for index in (0, 1):
            rail = (*_brace(index), 1)
            for tick in range(_MOTION):
                body = signalling_body(index, tick)
                np.testing.assert_allclose(body @ rail, rail, atol=1e-6)

    def test_resting_forearm_clears_the_finish_rail(self):
        arm = signal_arm(finish=True)[:, :3]
        for second in range(30):
            _, _, pose = waiting(0, 1, second)
            points = arm @ pose[:3, :3].T + pose[:3, 3]
            over_rail = np.abs(points[:, 1] - 0.344) <= 0.03
            self.assertFalse((points[over_rail, 2] < 0.96).any())

    def test_close_grip_loops_out_over_the_rail_and_folds_back_in(self):
        finish, green = [], []
        for tick in range(_MOTION):
            _, glove, _, sheet = signal_parts(math.tau * tick / _MOTION)
            bottom_tie = sheet.reshape(16, 6, 6, 10)[0, -1, -1, :3]
            gap = np.linalg.norm(glove[:, :3] - bottom_tie, axis=1).min()
            self.assertGreater(gap, 0.04)
            self.assertLess(gap, 0.12)
            palm = (*glove[:, :3].mean(axis=0), 1)
            body = signalling_body(0, tick)
            finish.append(body @ signalling_arm(0, tick) @ palm)
            green.append(body @ signalling_arm(0, tick, green=True) @ palm)
        width, reach, height, _ = np.ptp(finish, axis=0)
        self.assertGreater(width, 0.30)
        self.assertGreater(reach, 0.18)
        self.assertGreater(height, 0.45)
        self.assertLess(np.ptp(green, axis=0)[2], height - 0.035)

    def test_posts_keep_independent_time_after_a_seek(self):
        ticks = [signal_tick(s, 10) for s in _POSTS]
        advance = [(signal_tick(s, 10.5) - t) % _MOTION for s, t in zip(_POSTS, ticks)]
        self.assertGreater(len(set(advance)), 1)
        self.assertEqual(ticks, [signal_tick(s, 10) for s in _POSTS])

    def test_fly_follows_through_without_stretching_the_checks(self):
        trail = []
        for tick in range(_MOTION):
            cloth = signal_parts(math.tau * tick / _MOTION, finish=True)[-1]
            # Each cloth panel starts with the two ends of its top edge.
            panels = cloth[:, :3].reshape(16, 6, 6, 3)
            edges = panels[:, :, 1] - panels[:, :, 0]
            np.testing.assert_allclose(
                np.linalg.norm(edges, axis=2), 1.26 / 16, atol=1e-6
            )
            hoist = panels[0, 0, 0] - panels[0, -1, -1]
            trail.append(edges[:, 0].sum(axis=0) @ hoist)
        self.assertLess(min(trail), -0.25)
        self.assertGreater(max(trail), 0.25)

    def test_shoulder_lifts_the_elbow_and_keeps_the_sweep_above_the_fence(self):
        elbows = []
        for tick in range(_MOTION):
            cloth = signal_parts(math.tau * tick / _MOTION)[-1][:, :3]
            for index in (0, 1, 2):
                arm = signalling_body(index, tick) @ signalling_arm(index, tick)
                points = cloth @ arm[:3, :3].T + arm[:3, 3]
                self.assertLess(np.linalg.norm(points - (0, 0, 1.4), axis=1).max(), 3)
                self.assertGreater(points[points[:, 1] < 1.68, 2].min(), 0.75)
                if index == 0:
                    elbows.append(arm @ (*ELBOW, 1))
        self.assertGreater(np.ptp(elbows, axis=0)[2], 0.07)

    def test_each_post_has_a_planted_worker_who_can_look_either_way(self):
        heights = set()
        for index, station in enumerate((0, *_POSTS)):
            with self.subTest(station=station):
                body, head = marshal(index, 1)
                _check_mesh(self, body)
                _check_mesh(self, head)
                feet = body[body[:, 2] == 0, :2]
                self.assertLess(feet[:, 0].min(), -0.1)
                self.assertGreater(feet[:, 0].max(), 0.1)
                self.assertTrue((np.abs(feet) < (0.61, 0.38)).all())
                heights.add(round(float(head[:, 2].max()), 2))
                other_body, other_head = marshal(index, -1)
                np.testing.assert_array_equal(
                    other_body[other_body[:, 2] == 0, :2], feet
                )
                self.assertGreater(head[:, 0].max(), other_head[:, 0].max())
        self.assertGreater(len(heights), 2)

    def test_elbow_stays_joined_and_full_sweep_fits_the_culling_sphere(self):
        for finish in (False, True):
            idle = signal_arm(finish=finish)
            _check_mesh(self, idle)
            for tick in range(_MOTION):
                frame = signal_arm(math.tau * tick / _MOTION, finish)
                _check_mesh(self, frame)
                self.assertGreater(len(frame), len(idle))
                points = frame[:, :3]
                self.assertLess(np.linalg.norm(points - ELBOW, axis=1).min(), 0.073)
                self.assertLess(np.linalg.norm(points - (0, 0, 1.4), axis=1).max(), 3)
                self.assertGreater(points[:, 2].min(), 0)
            np.testing.assert_allclose(
                signal_arm(0, finish), signal_arm(math.tau, finish), atol=1e-6
            )


class MarshalRenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Track(CIRCUIT)
        cls.terrain = Terrain(track)
        gpu = SimpleNamespace(
            _mesh=lambda data, dynamic=False: (
                (Mock(), Mock(), Mock()) if dynamic else (Mock(), Mock())
            )
        )
        cls.control = RaceControl(gpu, track, cls.terrain)

    def test_finish_uses_the_same_two_handed_pose_for_cloth_and_shadows(self):
        control = self.control
        now = next(
            t / 60 for t in range(120) if signal_tick(0, t / 60, "finish") >= _MOTION
        )
        frame = control.frame(Signals(now, True), Conditions(now))
        tick = frame[1][0]
        self.assertGreaterEqual(tick, _MOTION)
        panels = frame.sheets[0][:, :3].reshape(16, 6, 6, 3)
        seam = panels[0, :, 0]
        np.testing.assert_allclose(seam[:, :2], np.tile((0, 0.028), (6, 1)), atol=1e-6)
        edges = panels[:, :, 1] - panels[:, :, 0]
        np.testing.assert_allclose(np.linalg.norm(edges, axis=2), 1.26 / 16, atol=1e-6)
        base = np.frombuffer(control.posts[0], "f4").reshape(4, 4).T
        expected = (base @ finish_flag.pose(tick).pole).T.tobytes()
        camera = np.eye(4)
        camera[:3, 3] = -control.centres[0, :3]
        for layer in (0, 1):
            matrix = Mock()
            torso, upper, lower, grip = [part[layer] for part in control.extra.finish]
            transforms = []

            def record_grip(matrix=matrix, transforms=transforms):
                transforms.append(matrix.write.call_args.args[0])

            grip.render.side_effect = record_grip
            try:
                control.draw(matrix, camera, frame, shadow=bool(layer))
            finally:
                grip.render.side_effect = None
            self.assertEqual(transforms, [expected])
            torso.render.assert_called_once_with()
            self.assertEqual(upper.render.call_count, 2)
            self.assertEqual(lower.render.call_count, 2)
            self.assertIs(control.extra.streams[0][1], frame.sheets[0])

    def test_double_yellow_tracks_the_car_and_replays_the_same_head_in_shadow(self):
        control = self.control
        station = 2831
        base = np.frombuffer(control.posts[station], "f4").reshape(4, 4).T
        signals = Signals(
            12, False, neutral=Neutral("yellow", ((station, "double"),), None, False)
        )
        camera = np.eye(4)
        camera[:3, 3] = -control.centres[control.stations.index(station), :3]

        def exposure(offset):
            x, y = control.road[station + offset]
            car = Car(x, y, 0)
            car.vx = 16
            pose = Pose.sample(0, car, self.terrain, elapsed=12)
            return control.frame(signals, Conditions(12), poses=(pose,))

        def head(frame, shadow=False):
            matrix = Mock()
            transforms = []
            mesh = control.people[station][-1][int(shadow)]
            mesh.render.side_effect = lambda: transforms.append(
                matrix.write.call_args.args[0]
            )
            try:
                control.draw(matrix, camera, frame, shadow=shadow)
            finally:
                mesh.render.side_effect = None
            (transform,) = transforms
            return (
                base[:3, :3].T @ np.frombuffer(transform, "f4").reshape(4, 4).T[:3, :3]
            )

        before = exposure(-16)
        left = head(before)
        right = head(exposure(16))
        self.assertGreater(np.linalg.norm(right - left), 1)
        np.testing.assert_array_equal(left, head(before, shadow=True))

    def test_rescue_crew_react_to_an_unassigned_local_impact_only(self):
        control = self.control
        rescue = control.rescue
        x, y = control.road[1466]
        crash = Moment("crash", 7, x, y)
        quiet = control.frame(None, Conditions(8))
        response = control.frame(None, Conditions(8, crowd_events=(crash,)))
        self.assertFalse(response.plumes)
        for i, station in enumerate(rescue.bases):
            # Each idle pair contributes legs, coat, head and the lead's nozzle.
            for j in (2, 6):
                a, b = quiet.crew[7 * i + j][1], response.crew[7 * i + j][1]
                self.assertEqual(np.array_equal(a, b), station != 1462)

    def test_feet_meet_the_level_platform_on_sloped_ground(self):
        for station, transform in self.control.posts.items():
            placement = np.frombuffer(transform, "f4").reshape(4, 4).T
            mesh = _Mesh()
            site = _Site(mesh, placement[:2, 3], placement[:2, 1])
            _stand(site, station == 0)
            mesh.foundation(0, site.ox, site.oy)
            vertices = mesh.vertices(self.terrain)
            # Find the upward-facing navy deck on the actual terrain mesh.
            deck = vertices[(vertices[:, 5] > 0.99) & (vertices[:, 6] < 0.15)]
            self.assertLess(abs(deck[:, 2] - placement[2, 3]).min(), 0.0001)

    def test_safety_board_and_feet_stay_fixed_while_the_arm_swings(self):
        control = self.control
        station = 313
        post = control.posts[station]
        camera = np.eye(4)
        camera[:3, 3] = -control.centres[control.stations.index(station), :3]
        signals = Signals(
            7, False, neutral=Neutral("safety", ((station, "safety"),), None, False)
        )
        frame = control.frame(signals, Conditions(7))
        legs, _, sleeve, _ = control.people[station]

        def capture(layer):
            matrix = Mock()
            transforms = []

            def record(**kwargs):
                transforms.append(matrix.write.call_args.args[0])

            parts = (legs, sleeve, control.extra.arm, control.extra.boards[False, 1])
            for part in parts:
                part[layer].render.side_effect = record
            try:
                control.draw(matrix, camera, frame, shadow=bool(layer))
            finally:
                for part in parts:
                    part[layer].render.side_effect = None
            return transforms

        for layer in (0, 1):
            feet, upper, forearm, board = capture(layer)
            self.assertEqual(feet, post)
            self.assertEqual(board, post)
            self.assertNotEqual(upper, post)
            self.assertEqual(upper, forearm)

    def test_active_arm_replaces_idle_arm_in_colour_and_shadow(self):
        control = self.control
        station = 133
        hazard = SimpleNamespace(
            x=control.road[station + 1, 0], y=control.road[station + 1, 1]
        )
        frame = control.frame(Signals(5, True), Conditions(5, (hazard,)))
        self.assertEqual(set(frame[1]), {0, station})
        # An orthographic camera tightly centred on this post excludes the line.
        camera = np.eye(4)
        camera[:3, 3] = -control.centres[control.stations.index(station), :3]
        matrix = Mock()
        flags, count = control.extra.arm, control.extra.arm_count
        for layer in (0, 1):
            control.draw(matrix, camera, frame, shadow=bool(layer))
            for part in control.people[station]:
                part[layer].render.assert_called_once_with()
            for part in control.people[0]:
                part[layer].render.assert_not_called()
            control.idle[False][layer].render.assert_not_called()
            flags[layer].render.assert_called_once_with(
                vertices=count, first=frame[1][station] * count
            )
        stream, sheet = control.extra.streams[control.stations.index(station)]
        self.assertIs(sheet, frame.sheets[station])
        stream[2].write.assert_called_once_with(sheet)
        for layer in (0, 1):
            stream[layer].render.assert_called_once_with(vertices=len(sheet))
        control.draw(matrix, camera, control.frame(None, None))
        control.idle[False][0].render.assert_called_once_with()
        flags[0].render.assert_called_once()
