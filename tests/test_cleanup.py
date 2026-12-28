"""Exercise the maintenance crew without starting a window or a GPU."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from downforce import cleanup
from downforce.recovery import Clearance
from tests.test_marshal_mesh import _check_mesh


def _scene(reverse=False, slope=0.0):
    x = np.arange(3780, dtype=float)
    road = np.column_stack((x, np.zeros_like(x)))
    normal = np.tile((0, 1.0), (len(road), 1))
    walls = (np.full_like(x, 8.0), np.full_like(x, 8.0))
    terrain = SimpleNamespace(sample=lambda x, y: 1 + slope * y)
    gpu = SimpleNamespace(_mesh=lambda data: data)
    return cleanup.Cleanup(gpu, road, normal, walls, terrain, reverse)


def _find(parts, target):
    return [pose for model, pose in parts if model is target]


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.scene = _scene()
        self.job = Clearance("debris", 0, 10, 500, -1, 20)
        self.arrival = self.job.started + cleanup.APPROACH

    def test_keep_a_withdrawal_window_on_bends_and_straights(self):
        still = SimpleNamespace(x=501, y=1, vx=0, vy=0)
        fast = SimpleNamespace(x=390, y=110, vx=0, vy=-81)
        clear = SimpleNamespace(x=960, y=0, vx=-80, vy=0)
        self.assertFalse(cleanup.safe_window(self.job, iter([clear, still])))
        self.assertFalse(cleanup.safe_window(self.job, [fast]))
        self.assertTrue(cleanup.safe_window(self.job, [clear]))
        self.assertTrue(cleanup.safe_window(self.job, []))

    def test_shared_kit_and_valid_geometry(self):
        people, tools = cleanup._models()
        self.assertIs(people[0]["left_thigh"], people[1]["right_thigh"])
        self.assertIsNot(people[0]["head"], people[1]["head"])
        for kit in (*people, tools):
            for data in kit.values():
                _check_mesh(self, data)

    def test_brush_contacts_surface_and_grips_follow_handles(self):
        scene = _scene(slope=0.035)
        travel, height = [], []
        for t in np.linspace(0.2, 1.5, 39):
            parts = scene.frame((), [self.job], self.arrival + t)
            (brush,) = _find(parts, scene.tools["brush"])
            x, y, z = brush[:3, 3]
            travel.append(x)
            height.append(z - scene.terrain.sample(x, y))
            for sign in (-1, 1):
                tip = brush @ (sign * 0.29, 0, 0, 1)
                self.assertAlmostEqual(
                    tip[2] - scene.terrain.sample(*tip[:2]), height[-1], places=5
                )
            shafts = _find(parts, scene.tools["shaft"])
            self.assertEqual(len(shafts), 2)
            for key, grip in (("left_hand", 0.94), ("right_hand", 1.256)):
                palms = _find(parts, scene.people[0][key])
                for shaft, hand in zip(shafts, palms, strict=True):
                    np.testing.assert_allclose(
                        hand[:3, 3], shaft[:3, 3] + grip * shaft[:3, 2], atol=0.0001
                    )
        self.assertAlmostEqual(min(height), 0, places=5)
        self.assertGreater(max(height), 0.07)
        self.assertGreater(np.ptp(travel), 0.49)

    def test_absorbent_tips_and_collects_only_on_oil(self):
        oil = replace(self.job, kind="oil")
        p = self.scene.frame((), [oil], self.arrival + 0.8)
        q = self.scene.frame((), [oil], self.arrival + 2.5)
        tools = self.scene.tools
        stream = _find(p, tools["stream"])
        self.assertGreater(len(stream), 6)
        # Clumps are emitted at a constant rate and accelerate away from the rim.
        self.assertTrue((np.diff([m[2, 3] for m in stream], n=2) < 0).all())
        self.assertFalse(_find(q, tools["stream"]))
        self.assertLess(_find(p, tools["pail"])[0][2, 2], 0.3)
        self.assertAlmostEqual(_find(q, tools["pail"])[0][2, 2], 1.0)
        self.assertTrue(_find(q, tools["sand"]))
        self.assertFalse(_find(q, tools["pan"]))
        r = self.scene.frame((), [self.job], self.arrival + 0.8)
        self.assertTrue(_find(r, tools["pan"]))
        self.assertFalse(_find(r, tools["sand"]))
        returning = self.scene.frame((), [self.job], self.job.finished + 1.1)
        np.testing.assert_array_equal(
            _find(returning, tools["fragments"]), _find(returning, tools["pan"])
        )

    def test_pit_straight_route_starts_on_circuit_side_of_divider(self):
        job = replace(self.job, x=20, y=3)
        p = self.scene.frame((), [job], job.started)
        for person in self.scene.people:
            (torso,) = _find(p, person["torso"])
            self.assertLess(torso[1, 3], cleanup.PIT_WALL)
            self.assertGreater(torso[1, 3], job.y)

    def test_recall_mid_stride_and_reverse_course_follow_same_edge(self):
        for reverse in (False, True):
            scene = _scene(reverse)
            for side in (-1, 1):
                job = replace(self.job, y=side * 2, recall=self.job.started + 1.2)

                def placement(now, scene=scene, job=job):
                    parts = scene.frame((), [job], now)
                    return _find(parts, scene.people[0]["torso"])[0]

                self.assertFalse(scene.frame((), [job], job.started - 0.01))
                self.assertFalse(scene.frame((), [job], job.end))
                start = placement(job.started)
                final = placement(job.end - 0.001)
                self.assertAlmostEqual(start[1, 3], side * 7.25)
                np.testing.assert_allclose(start[:3, 3], final[:3, 3], atol=0.0001)
                midway = placement(job.recall)
                np.testing.assert_allclose(
                    midway, placement(job.recall + 0.0001), atol=0.0001
                )
                self.assertLess(abs(midway[1, 3]), 7.2)
                self.assertGreater(abs(midway[1, 3]), 2)
                placement(job.end - 1)
                np.testing.assert_array_equal(midway, placement(job.recall))
