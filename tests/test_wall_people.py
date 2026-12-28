"""Pit wall poses are sampled in local desk coordinates, independently of FPS."""

import unittest
from math import sin

import numpy as np

from downforce import wall_people as crew
from downforce.constructors_1989 import TEAMS


class WallPeopleTests(unittest.TestCase):
    def test_kit_reuses_shared_meshes_and_accepts_gp_colours(self):
        team = TEAMS[0]
        gp = team._replace(base=0x1782BA, trim=0xF3F4FC)
        for index in range(4):
            kit = crew.rig(team, index)
            self.assertIs(kit, crew.rig(team, index))
            self.assertEqual(list(kit), list(crew.pose(index, 0, "watch", 0, 0)))
            self.assertIs(kit["left_shoe"], kit["right_shoe"])
            for mesh in kit.values():
                self.assertFalse(mesh.flags.writeable)
                self.assertTrue(np.isfinite(mesh).all())
            self.assertFalse(np.array_equal(kit["torso"], crew.rig(gp, index)["torso"]))
        faces = {crew._profile(t, i) for t in TEAMS for i in range(4)}
        self.assertEqual(len(faces), 52)

    def test_principals_have_distinct_sculpts_that_survive_a_repaint(self):
        shapes = set()
        for team in TEAMS:
            with self.subTest(team=team.code):
                head = crew.rig(team, 0)["head"]
                shapes.add(head[:, :3].tobytes())
                self.assertFalse(head.flags.writeable)
                self.assertTrue(np.isfinite(head).all())
                self.assertLess(head[:, 2].max(), 0.27)
        self.assertEqual(len(shapes), len(TEAMS))
        for team in TEAMS[:3]:
            repainted = team._replace(base=0x1782BA, trim=0xF3F4FC)
            before, after = (crew.rig(t, 0)["head"] for t in (team, repainted))
            np.testing.assert_array_equal(before[:, :6], after[:, :6])
            self.assertFalse(np.array_equal(before[:, 6:9], after[:, 6:9]))

    def test_wall_clothing_and_hands_have_consistent_surface_normals(self):
        # Cover both principal outfits and the three different staff stations.
        for team, index in ((TEAMS[1], 0), *((TEAMS[0], i) for i in range(4))):
            parts = crew.rig(team, index)
            for name in (
                "torso",
                "head",
                "right_upper_arm",
                "right_forearm",
                "left_hand",
                "right_hand",
            ):
                with self.subTest(team=team.code, index=index, part=name):
                    mesh = parts[name]
                    normals = mesh[:, 3:6]
                    np.testing.assert_allclose(
                        np.linalg.norm(normals, axis=1), 1, atol=1e-6
                    )
                    a, b, c = mesh[:, :3].reshape(-1, 3, 3).transpose(1, 0, 2)
                    facing = np.cross(b - a, c - a)
                    average = normals.reshape(-1, 3, 3).mean(axis=1)
                    self.assertTrue((np.einsum("ij,ij->i", facing, average) > 0).all())

    def test_gestures_hold_feet_and_keep_arms_clear_of_furniture(self):
        for index in range(4):
            parts = crew.rig(TEAMS[0], index)
            rest = crew.pose(index, 0, "watch", 0, 0)
            for action in ("watch", "approach", "box", "pass", "win", "out", "radio"):
                for t in (0, 0.23, 0.62, 1.42, 2.97, 3.26, 3.5, 6.7):
                    pose = crew.pose(index, t * 1.37, action, t, sin(t * 4))
                    for side in ("left_", "right_"):
                        self.assertTrue(
                            np.array_equal(pose[side + "shoe"], rest[side + "shoe"])
                        )
                    transforms = np.array([m for k, m in pose.items() if k != "wire"])
                    np.testing.assert_allclose(np.linalg.det(transforms), 1, atol=1e-5)
                    for part in (
                        "left_hand",
                        "right_hand",
                        "left_forearm",
                        "right_forearm",
                        "head",
                    ):
                        model = pose[part]
                        x, y, z = (
                            parts[part][:, :3] @ model[:3, :3].T + model[:3, 3]
                        ).T
                        self.assertFalse(((y > 0.04) & (z < 1)).any())
                        if index in (1, 2):
                            self.assertFalse(
                                (
                                    (abs(x) < 0.345)
                                    & (y > 0.255)
                                    & (z < 1.47)
                                    & (z > 1.14)
                                ).any()
                            )

    def test_earpiece_and_push_to_talk_reach_their_targets(self):
        for index in (1, 2):
            for action in ("box", "radio"):
                for t in (0.5, 1.25, 2.95):
                    p = crew.pose(index, 13 + t, action, t, 0)
                    fingertip = p["right_hand"] @ (-0.0285, 0.091, -0.021, 1)
                    np.testing.assert_allclose(
                        fingertip, (0.40, 0.215, 1.044, 1), atol=1e-6
                    )
                    palm = p["head"] @ (-0.165, 0, 0.114, 1)
                    np.testing.assert_allclose(p["left_hand"][:, 3], palm, atol=1e-6)
                    cable = p["wire"] @ (0, 0.18, 0, 1)
                    np.testing.assert_allclose(
                        cable, p["head"] @ (*crew._CUP, 1), atol=1e-6
                    )

    def test_timekeeper_writes_on_sheet_and_watch_runs_on_race_clock(self):
        def sample(now):
            p = crew.pose(3, now, "watch", 0, 0)
            nib = p["right_hand"] @ (*crew._NIB, 1)
            relative = np.linalg.inv(p["left_hand"]) @ p["needle"]
            return nib, relative

        nibs = np.array([sample(t)[0] for t in np.arange(0, 5.2, 0.04)])
        self.assertGreater(np.ptp(nibs[:, 0]), 0.13)
        self.assertLess(np.max(np.abs(nibs[:, 0])), 0.14)
        self.assertLess(np.max(np.abs(nibs[:, 1] - 0.35)), 0.15)
        self.assertGreaterEqual(nibs[:, 2].min(), 1.01)
        self.assertLess(nibs[:, 2].min(), 1.014)
        self.assertGreater(nibs[:, 2].max(), 1.03)
        self.assertFalse(np.allclose(sample(15)[1], sample(0)[1]))
        np.testing.assert_allclose(sample(60)[1], sample(0)[1], atol=1e-6)

    def test_reaction_and_approach_follow_current_event(self):
        def at(action, gaze=0):
            return crew.pose(0, 11.4, action, 1.25, gaze)

        self.assertGreater(at("win")["left_hand"][2, 3], 1.80)
        self.assertGreater(at("pass")["right_hand"][2, 3], 1.74)
        self.assertLess(at("out")["head"][2, 1], -0.3)
        self.assertLess(at("approach", -1)["head"][0, 1], -0.70)
        self.assertGreater(at("approach", 1)["head"][0, 1], 0.70)
        for key, value in at("watch").items():
            np.testing.assert_array_equal(
                value, crew.pose(0, 11.4, "pass", 3.5, 1)[key]
            )
