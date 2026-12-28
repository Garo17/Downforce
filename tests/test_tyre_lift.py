"""Wheel-to-glove contact and planted mechanic articulation."""

import unittest
from itertools import product
from math import pi

import numpy as np

from downforce import crew_rig, tyre_lift
from downforce import garage_mesh as garage
from downforce import pedestrian_mesh as people
from downforce.car_mesh import tyre_half_width


def _tip(matrix, length):
    return matrix[:3, 3] + length * matrix[:3, 1]


class TyreLiftTest(unittest.TestCase):
    def test_empty_and_loaded_endpoints_match_across_pickup_and_stack(self):
        for pivot in (None, (-pi, 0.32), (pi, 0.71)):
            idle = people.pose(2, "fan", 0, 0, 1.4, pivot=pivot)
            for front in (False, True):
                empty, waiting = tyre_lift.pose(
                    2, 1.4, front, 0.75, 0.75, 0, 0, pivot=pivot
                )
                loaded, raised = tyre_lift.pose(
                    2, 1.4, front, 0.75, 0.75, 1, 1, pivot=pivot
                )
                before_setting_down, over_stack = tyre_lift.pose(
                    2, 1.4, front, 0.68, 0.15, 1, 1, pivot=pivot
                )
                self.assertEqual(list(empty), list(idle))
                self.assertEqual(list(loaded), list(idle))
                np.testing.assert_array_equal(list(empty.values()), list(idle.values()))
                np.testing.assert_array_equal(
                    list(loaded.values()), list(before_setting_down.values())
                )
                np.testing.assert_array_equal(raised, over_stack)
                np.testing.assert_array_equal(waiting, (0, 0.75, 0.75))
                for prefix, _ in garage._SIDES:
                    np.testing.assert_array_equal(
                        loaded[prefix + "shoe"], idle[prefix + "shoe"]
                    )

    def test_gloves_stay_on_the_slick_and_other_parts_clear_it(self):
        for variant, front, height in product(range(8), (False, True), (0.15, 0.75)):
            rig = garage.rig(variant, 0x216BA7, "tyres")
            radius = 0.306 if front else 0.344
            half_width = tyre_half_width(front, True) * 0.978
            for lift in np.linspace(0, 1, 13):
                bones, centre = tyre_lift.pose(
                    variant, 0.3, front, 0.68, height, 1, lift
                )
                self.assertEqual(centre.dtype, np.float32)
                for name, matrix in bones.items():
                    points = (
                        rig[name][:, :3] @ matrix[:3, :3].T + matrix[:3, 3] - centre
                    )
                    edge = np.linalg.norm(points[:, :2], axis=1) - radius
                    face = np.abs(points[:, 2]) - half_width
                    clearance = np.maximum(edge, face).min()
                    if name.endswith("_hand"):
                        self.assertGreater(clearance, -0.024)
                        self.assertLess(clearance, 0)
                        side = -1 if name.startswith("left_") else 1
                        self.assertGreater(side * matrix[0, 3], 0.25)
                    else:
                        self.assertGreaterEqual(
                            clearance, 0, (variant, front, height, lift, name)
                        )

    def test_grasp_and_raise_are_continuous_and_preserve_limb_lengths(self):
        for variant, front, height in product(range(8), (False, True), (0.15, 0.75)):
            size = people._LOOKS[variant].size
            idle = people.pose(variant, "fan", 0, 0, 0.3)
            phases = np.linspace(0, 1, 41)
            steps = [(grip, 0) for grip in phases] + [(1, lift) for lift in phases[1:]]
            frames = []
            for grip, lift in steps:
                bones, centre = tyre_lift.pose(
                    variant, 0.3, front, 0.75, height, grip, lift
                )
                frame = np.array(list(bones.values()))
                frames.append(frame)
                self.assertEqual(frame.dtype, np.float32)
                np.testing.assert_allclose(
                    np.swapaxes(frame[:, :3, :3], 1, 2) @ frame[:, :3, :3],
                    np.broadcast_to(np.eye(3), (len(bones), 3, 3)),
                    atol=1e-6,
                )
                for prefix, _ in garage._SIDES:
                    shoe = bones[prefix + "shoe"]
                    np.testing.assert_array_equal(shoe, idle[prefix + "shoe"])
                    ankle = shoe[:3, 3] + 0.086 * size.leg * shoe[:3, 2]
                    for part, length, end in (
                        (
                            "thigh",
                            crew_rig.THIGH * size.leg,
                            bones[prefix + "shin"][:3, 3],
                        ),
                        ("shin", crew_rig.SHIN * size.leg, ankle),
                        (
                            "upper_arm",
                            crew_rig.UPPER_ARM * size.arm,
                            bones[prefix + "forearm"][:3, 3],
                        ),
                        (
                            "forearm",
                            crew_rig.FOREARM * size.arm,
                            bones[prefix + "hand"][:3, 3],
                        ),
                    ):
                        np.testing.assert_allclose(
                            _tip(bones[prefix + part], length), end, atol=2e-7
                        )
                if lift == 0:
                    np.testing.assert_allclose(centre, (0, 0.75, height), atol=3e-8)
            self.assertLess(
                np.linalg.norm(np.diff(frames, axis=0), axis=(-1, -2)).max(), 0.19
            )


if __name__ == "__main__":
    unittest.main()
