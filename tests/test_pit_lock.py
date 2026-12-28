"""Centre-lock movement and service geometry, sampled without a GPU."""

import unittest
from dataclasses import replace
from math import pi
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import NAVY
from downforce.car_mesh import wheel_mesh
from downforce.crew_motion import _LOOSEN, _TIGHTEN, WheelChange, _gun
from downforce.damage3d import parts
from downforce.pit_lock import centre_lock
from downforce.scene3d import WHEEL_NAMES, Pose, rotation, transforms, tyre_half_width


class CentreLockTests(unittest.TestCase):
    def test_rolling_lock_tracks_the_spinning_wheel_without_contact_data(self):
        wheel = rotation(0.22, 0.81, -0.14)
        wheel[:3, 3] = (1.65, -0.76, 0.31)
        wheel[3] = (0.13, 0.71, -0.306, 0.019)
        original = wheel.copy()
        for corner in range(4):
            side = 1 if corner % 2 else -1
            offset = side * 0.91 * tyre_half_width(corner < 2, True)
            for p in (-0.05, 1.09):
                lock = centre_lock(corner, WheelChange(p), wheel, rotation())
                np.testing.assert_array_equal(lock.model[3], [0, 0, 0, 1])
                np.testing.assert_allclose(lock.model[:3, 1], -side * wheel[:3, 1])
                np.testing.assert_allclose(
                    lock.model[:3, 3], wheel[:3, 3] + offset * wheel[:3, 1], atol=1e-6
                )
        np.testing.assert_array_equal(wheel, original)

    def test_each_nut_stays_in_its_own_socket_through_the_exchange(self):
        car = Pose.sample(0, Car1989(0, 0, 0))
        for i, name in enumerate(WHEEL_NAMES):
            loose, tight = _LOOSEN[i], _TIGHTEN[i]
            base = rotation(pi if i % 2 else 0)
            base[0, 3] = list(transforms(car))[i + 1][0, 3]
            for p, depth in (
                (loose, 0),
                (loose + 0.0235, 0.003),
                (0.29, 0.006),
                (0.499, 0.006),
                (0.501, 0.006),
                (tight, 0.006),
                (tight + 0.0235, 0.003),
            ):
                change = WheelChange(p)
                wheel = list(transforms(replace(car, z=change.lift)))[i + 1]
                change.position_wheel(wheel, i)
                gun = _gun(i, (NAVY, True), base, change, True, False)
                socket = next(part.model for part in gun if part.name.endswith("/Socket"))
                nut = centre_lock(i, change, wheel, socket)
                self.assertIn(name, nut.name)
                np.testing.assert_allclose(nut.model[:3, :3], socket[:3, :3])
                np.testing.assert_allclose(
                    nut.model[:3, 3], socket[:3, 3] - depth * socket[:3, 1], atol=1e-6
                )

    def test_only_service_rims_have_an_open_bore(self):
        for front in (False, True):
            for wet in (False, True):
                on_track = wheel_mesh(front, wet, vintage=True)
                spare = wheel_mesh(front, wet, vintage=True, servicing=True)
                radius = np.hypot(spare[:, 0], spare[:, 2])
                old_radius = np.hypot(on_track[:, 0], on_track[:, 2])
                self.assertAlmostEqual(radius.min(), 0.022)
                self.assertLess(old_radius.min(), 0.022)
                np.testing.assert_array_equal(spare[radius > 0.044], on_track[old_radius > 0.044])
            self.assertIs(wheel_mesh(front), wheel_mesh(front, servicing=True))

    def test_spindles_and_rims_have_independent_gpu_buffers_in_the_box(self):
        gpu = Mock(bodies={})
        gpu._mesh.side_effect = lambda data, dynamic=False: (
            (data, None, Mock()) if dynamic else (data, None)
        )
        pose = Pose.sample(0, Car1989(0, 0, 0))
        track = list(parts(gpu, pose, 0))
        box = list(parts(gpu, pose, 0, servicing=True))
        calls = gpu._mesh.call_count
        again = list(parts(gpu, pose, 0))
        self.assertEqual(gpu._mesh.call_count, calls)
        self.assertGreater(len(box[-1][0][0]), len(track[-1][0][0]))
        for i in (1, 2, 3, 4, -1):
            self.assertIsNot(track[i][0][0], box[i][0][0])
            self.assertIs(track[i][0][0], again[i][0][0])
