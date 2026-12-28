"""Headless checks for Adelaide's timing-line observation room."""

import random
import unittest
from types import SimpleNamespace

import numpy as np

from downforce import tower_mesh
from downforce.adelaide import CIRCUIT, cross_sections
from downforce.adelaide_pits import garage
from downforce.goldstone import _Mesh, _Site
from downforce.race_officials import RaceOfficials, _official, _pose, tower_transform
from downforce.terrain import Terrain
from downforce.track import Track
from tests.test_marshal_mesh import _check_mesh


class OfficialsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.road, cls.normal, _ = cross_sections(cls.track)
        cls.resources = []

        def upload(data):
            cls.resources.append(data)
            return data

        cls.room = RaceOfficials(SimpleNamespace(_mesh=upload), cls.track, cls.terrain)

    def test_room_is_seated_on_the_existing_roof_and_faces_the_track(self):
        base = tower_transform(self.road, self.normal, self.terrain)
        np.testing.assert_array_equal(base, self.room.base)
        np.testing.assert_allclose(base[:2, 1], -self.normal[8], atol=1e-6)
        self.assertAlmostEqual(np.linalg.det(base), 1, places=6)
        mesh = _Mesh()
        bay = _Site(mesh, self.road[8] + 24.25 * self.normal[8], -self.normal[8])
        garage(bay, random.Random(1), True)
        mesh.foundation(0, bay.ox, bay.oy)
        roof = mesh.vertices(self.terrain)[:, 2].max()
        structure = self.room.room[:, :3]
        self.assertAlmostEqual(base[2, 3] + structure[:, 2].min(), roof, delta=0.001)
        foot = structure[structure[:, 2] == structure[:, 2].min()]
        offset = (base[:2, 3] - (bay.ox, bay.oy)) @ base[:2, :2]
        self.assertTrue((np.abs(foot[:, :2] + offset) < (15, 5.415)).all())
        self.assertLess(np.linalg.norm(structure, axis=1).max(), 7.5)

    def test_clock_and_all_flag_states_reuse_uploaded_meshes(self):
        count = len(self.resources)
        for data in self.resources:
            _check_mesh(self, data)
        phases = ("racing", "yellow", "double", "safety", "in", "red", "restart", "green")
        displays = []
        for phase in phases:
            frame = self.room.frame(phase, 0)
            self.assertIs(frame[1][0], tower_mesh.message(phase, True))
            displays.append(frame[1][0].tobytes())
            on = frame[1][0]
            off = self.room.frame(phase, 0.63)[1][0]
            if phase in ("green", "racing", "red"):
                self.assertIs(on, off)
            else:
                self.assertFalse(np.array_equal(on[:, 6:9], off[:, 6:9]))
                np.testing.assert_array_equal(on[:, :6], off[:, :6])
        self.assertEqual(len(set(displays)), len(phases))
        clock = self.room.frame("racing", 15)[3][1]
        np.testing.assert_allclose(clock[:3, 2], self.room.base[:3, 0], atol=1e-6)
        self.assertEqual(count, len(self.resources))

    def test_motion_replays_from_the_clock_including_mirror_passes(self):
        first = self.room.frame("safety", 2.38)
        self.assertIs(first, self.room.frame("safety", 2.38))
        later = self.room.frame("racing", 103.19)
        for staff in range(3):
            head = _official(staff)["head"]
            a, b = [next(m for data, m in parts if data is head) for parts in (first, later)]
            self.assertFalse(np.allclose(a, b))
        for (m, a), (n, b) in zip(first, self.room.frame("safety", 2.38), strict=True):
            self.assertIs(m, n)
            np.testing.assert_array_equal(a, b)

    def test_headset_contact_pointing_arc_and_arm_lengths(self):
        calling = _pose(0, "safety", 2.4)
        cup = calling["head"] @ (-0.157, -0.016, 0.095, 1)
        np.testing.assert_allclose(calling["left_hand"][:, 3], cup, atol=1e-6)
        self.assertGreater(calling["right_hand"][0, 3], 0.68)
        palm = _official(0)["right_hand"][:, :3]
        for t in np.linspace(0, 7.34, 112):
            for index in range(3):
                pose = _pose(index, "double", t)
                for bone in ("left_forearm", "right_forearm", "left_upper_arm", "right_upper_arm"):
                    self.assertAlmostEqual(np.linalg.det(pose[bone]), 1, delta=1e-5)
                if index == 0:
                    hand = pose["right_hand"]
                    fingers = palm @ hand[:3, :3].T + hand[:3, 3]
                    in_screen = np.abs(fingers - (0.466, 0.644, 1.18)) < (0.178, 0.154, 0.147)
                    self.assertFalse(in_screen.all(axis=1).any())
