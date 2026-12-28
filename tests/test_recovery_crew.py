"""The animated ground crew and lifting gear share the crane's race clock."""

import unittest
from types import SimpleNamespace

import numpy as np

from downforce.recovery import Recovery
from downforce.recovery_cranes import HOOK_HEIGHT
from downforce.recovery_crew import RecoveryCrew, _meshes
from downforce.scene3d import rotation
from tests.test_marshal_mesh import _check_mesh


class RecoveryCrewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names = {id(mesh): name for name, mesh in _meshes().items()}
        gpu = SimpleNamespace(_mesh=lambda data: cls.names[id(data)])
        cls.crew = RecoveryCrew(gpu, SimpleNamespace(sample=lambda x, y: 4.0))
        cls.pickup = np.array([127.4, -265.9, 4.0])
        cls.heading = 1.22

    def frame(self, age, side=1, *, raised=0, swing=0, spotter=False):
        job = Recovery(0, 204, 0, 0, side, 204, 0, 5)
        landing = self.pickup + rotation(self.heading)[:3, :3] @ (-3.8, side * 10.5, 0)
        car = self.pickup + swing * (landing - self.pickup) + (0, 0, raised)
        hook = car + (0, 0, HOOK_HEIGHT)
        return self.crew.frame(
            job,
            job.ready + age,
            car,
            self.heading,
            hook,
            self.pickup,
            self.heading,
            landing if spotter else None,
        )

    def test_shared_kit_and_different_helmets(self):
        self.assertIs(_meshes(), _meshes())
        for key, mesh in _meshes().items():
            with self.subTest(part=key):
                _check_mesh(self, mesh)
        self.assertEqual(len({len(_meshes()["head", i]) for i in range(3)}), 3)

    def test_gloves_follow_each_pin_down_on_either_verge(self):
        for side in (-1, 1):
            for age in (3.0, 3.3, 3.55, 3.85):
                frame = self.frame(age, side)
                pins = np.array([m[:3, 3] for k, m in frame if k == "clip"])
                palms = np.array([m[:3, 3] for k, m in frame if k in ("left_hand", "right_hand")])
                self.assertEqual(pins.shape, (4, 3))
                self.assertEqual(palms.shape, (4, 3))
                distance = np.linalg.norm(pins[:, None, :] - palms, axis=-1)
                self.assertLess(distance.min(axis=0).max(), 0.065)
                self.assertEqual(len(set(distance.argmin(axis=0))), 2)

    def test_crew_give_clearance_before_lift_and_stay_on_the_ground(self):
        for side in (-1, 1):
            for age, raise_by in ((6, 0), (7, 1.2), (10, 5.65)):
                frame = self.frame(age, side, raised=raise_by)
                feet = [m for k, m in frame if k == "shoe"]
                self.assertEqual(len(feet), 4)
                # Once the hoist is clear, each rigger walks away. One sole
                # of each pair remains planted throughout the walking gait.
                boot = _meshes()["shoe"][:, :3]
                heights = np.array([(boot @ m[2, :3]).min() + m[2, 3] for m in feet])
                np.testing.assert_allclose(
                    heights.reshape(2, 2).min(axis=1), self.pickup[2], atol=1e-6
                )
                shoes = np.array([m[:3, 3] for m in feet])
                along = (shoes - self.pickup) @ rotation(self.heading)[:3, 0]
                self.assertGreater(np.min(abs(along)), 3.0)
                if age == 6:
                    wave = [m[2, 3] for k, m in frame if k == "right_hand"]
                    self.assertGreater(max(wave) - self.pickup[2], 1.9)

    def test_webbing_follows_the_load_then_releases_on_the_apron(self):
        suspended = self.frame(13, raised=5.65, swing=0.5, spotter=True)
        belts = [m for k, m in suspended if k == "belt"]
        self.assertEqual(len(belts), 14)
        top = next(m[:3, 3] for k, m in suspended if k == "link")
        ends = [b[:3, 3] + b[:3, 1] for b in belts]
        joins = np.linalg.norm(np.array(ends) - top, axis=1) < 0.15
        self.assertEqual(joins.sum(), 4)
        self.assertEqual(sum(k == ("head", 2) for k, m in suspended), 1)
        free = self.frame(22, swing=1, spotter=True)
        self.assertEqual(sum(k == "belt" for k, m in free), 8)
        self.assertFalse(self.frame(-4))
        self.assertFalse(self.frame(27))

    def test_replay_and_joint_lengths(self):
        first = self.frame(3.3)
        for t in np.linspace(-3, 12, 100):
            for name, model in self.frame(t):
                self.assertTrue(np.isfinite(model).all())
                if name in ("shin", "thigh", "upper_arm", "forearm"):
                    self.assertAlmostEqual(np.linalg.norm(model[:3, 1]), 1.0, delta=0.002)
        for (k, m), (other, replay) in zip(first, self.frame(3.3), strict=True):
            self.assertEqual(k, other)
            np.testing.assert_array_equal(m, replay)
