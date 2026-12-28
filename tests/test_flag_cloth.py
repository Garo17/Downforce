"""Signal cloth stays attached and responds to the local air, not the camera."""

import math
import unittest
from types import SimpleNamespace

import numpy as np

from downforce.flag_cloth import Cloth, _grid, air_load, traffic
from downforce.marshal_mesh import signal_parts
from downforce.storm import Conditions
from tests.test_marshal_mesh import _check_mesh


def _car(x=10, y=-3, speed=65):
    return SimpleNamespace(
        number=7, x=x, y=y, z=0, speed=speed, heading=0, vacant=False
    )


class ClothTests(unittest.TestCase):
    def setUp(self):
        self.cloth = Cloth()
        self.mesh = signal_parts(0, True)[-1][None]
        self.model = np.eye(4, dtype="f4")[None]

    def sample(self, t, wind=(0, 0), cars=()):
        conditions = Conditions(t, cloud_wind=wind)
        return self.cloth.sample(
            t, ((0, 0),), self.mesh, self.model, conditions, traffic(cars, conditions)
        )

    def test_wake_is_local_directional_and_delayed(self):
        def load(car):
            return air_load((0, 0, 2), 3, (0, 0), 0, traffic([car], None))

        fast = load(_car())
        self.assertGreater(fast[0], 0.8)
        self.assertGreater(fast[1], 0)
        self.assertLess(load(_car(x=2, speed=13))[0], 0.10)
        self.assertLess(load(_car(x=0))[0], 0.05)
        for car in (_car(x=-12), _car(y=20), _car(x=100), _car(speed=0)):
            self.assertEqual(load(car), (0, 0, 0))
        self.assertFalse(traffic([_car()], Conditions(0, in_pits=(7,))))
        reverse = _car(x=-10)
        reverse.heading = math.pi
        self.assertAlmostEqual(load(reverse)[0], -fast[0])

    def test_crosswind_changes_fly_but_never_hoist_or_strip_lengths(self):
        a = _grid(self.sample(0, (1, 0)))
        b = _grid(self.sample(1, (-1, 0)))
        for grid in (a, b):
            np.testing.assert_array_equal(grid[:, 0], _grid(self.mesh)[:, 0])
            lengths = np.linalg.norm(np.diff(grid, axis=1), axis=-1)
            np.testing.assert_allclose(lengths, 1.26 / 16, atol=1e-6)
        self.assertGreater((a[:, -1, :, 0] - b[:, -1, :, 0]).mean(), 0.25)

    def test_cloth_keeps_momentum_then_settles_and_resets_on_rewind(self):
        # First let the free edge settle under gravity.
        start = self.sample(-1.5)
        for i in range(-89, 1):
            calm = self.sample(i / 60)
        self.sample(1 / 60, cars=(_car(),))
        wake = self.sample(2 / 60, cars=(_car(),))
        np.testing.assert_array_equal(wake, self.sample(2 / 60, cars=(_car(),)))
        after = self.sample(3 / 60)

        def distance(mesh):
            return np.linalg.norm(mesh[:, :, :3] - calm[:, :, :3], axis=-1).max()

        self.assertGreater(distance(after), distance(wake))
        self.assertGreater(distance(after), 0.03)
        for i in range(4, 91):
            quiet = self.sample(i / 60)
        self.assertLess(distance(quiet), 0.001)
        np.testing.assert_array_equal(self.sample(-1.5), start)

    def test_overlapping_wakes_keep_normals_finite(self):
        for i in range(10):
            wave = self.sample(i / 30, (1.4, 0.3), [_car()] * 26)
            data = wave[0]
            data.setflags(write=False)
            _check_mesh(self, data)
