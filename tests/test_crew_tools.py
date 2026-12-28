"""The moving pit tools use the same parts as the static crew studies."""

import unittest

import numpy as np

from downforce import crew_tools as tools
from downforce.car_mesh import _Mesh


class CrewToolTests(unittest.TestCase):
    def test_static_and_articulated_assemblies_match(self):
        for assembly, flag, moving in (
            (tools.front_jack, "handle", tools.jack_handle),
            (tools.wheel_gun, "socket", tools.gun_socket),
        ):
            with self.subTest(part=flag):
                whole, frame, joint = _Mesh(), _Mesh(), _Mesh()
                assembly(whole)
                assembly(frame, **{flag: False})
                moving(joint)
                expected = np.concatenate((frame.finish(), joint.finish()))
                np.testing.assert_array_equal(whole.finish(), expected)

    def test_moving_gun_keeps_hose_connected_without_twisting_or_shearing(self):
        for side in (-1, 1):
            for direction in (-1, 1):
                end = (0, 2.5 * direction, 0.014)
                previous = None
                for t in np.linspace(0, 1, 21):
                    start = (2 * t - 1, (1 + t) * direction, 0.24 - 0.05 * t)
                    links = tools.hose_links(start, end, side)
                    self.assertEqual(links.shape, (16, 4, 4))
                    self.assertTrue(np.isfinite(links).all())
                    base = links[:, :3, 3]
                    tip = base + links[:, :3, 2]
                    np.testing.assert_allclose(base[0], start)
                    np.testing.assert_allclose(tip[:-1], base[1:], atol=1e-8)
                    np.testing.assert_allclose(tip[-1], end, atol=1e-8)
                    self.assertGreaterEqual(base[:, 2].min(), 0.011)
                    self.assertGreater(((base[:, 0] - start[0]) * side).max(), 0.1)

                    axes = links[:, :3, :3].copy()
                    lengths = np.linalg.norm(axes[:, :, 2], axis=1)
                    self.assertTrue((lengths > 0).all())
                    self.assertAlmostEqual(lengths.sum(), 2.5, delta=0.05)
                    axes[:, :, 2] /= lengths[:, None]
                    np.testing.assert_allclose(np.linalg.det(axes), 1)
                    np.testing.assert_allclose(np.linalg.norm(axes, axis=1), 1)
                    if previous is not None:
                        self.assertTrue(((previous * axes).sum(axis=1) > 0.9).all())
                    previous = axes
