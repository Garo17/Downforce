"""Wheel crew continuity and tool contact when two cars share the box."""

import unittest
from itertools import chain, product, takewhile

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import NAVY
from downforce.crew_mesh import SOCKET
from downforce.crew_motion import _LOOSEN, WheelChange, _at, _proportions
from downforce.pit3d import Pose, Work, _service
from downforce.pit_carrier import carrier
from downforce.pit_gunner import _gun
from downforce.scene3d import WHEEL_NAMES

_CAR = Pose.sample(0, Car1989(0, 0, 0))
_KITS = ((NAVY, True), (NAVY, True, "catgirls"))
_STEP = 1 / 60


def _queued(t, previous_flat=None):
    progress = t / 7
    job = Work(
        _CAR, "service", progress, 2, progress, True, None, None, t, extended=True
    )
    change = _service(job)
    change.previous_flat = previous_flat
    return change


def _frame(i, kit, change, flat):
    base = _at(0, 0)
    local = change.corner(i)
    gun = takewhile(
        lambda part: "/Hose" not in part.name, _gun(i, kit, base, change, True, flat)
    )
    return {
        part.name.split(" ", 1)[1]: part.model
        for part in chain(
            gun,
            carrier(i, kit, base, local, flat, False),
            carrier(i, kit, base, local, flat, True),
        )
    }


class PitWheelHandoverTests(unittest.TestCase):
    def test_handover_and_trailing_boot_finish_continuously(self):
        for i, kit, old_flat in product(range(4), _KITS, (False, True)):
            with self.subTest(corner=WHEEL_NAMES[i], kit=kit, previous_flat=old_flat):
                previous = WHEEL_NAMES[i] if old_flat else None
                last = WheelChange(1)
                last.next_car = True
                first = _frame(i, kit, _queued(0, previous), not old_flat)
                for name, model in _frame(i, kit, last, old_flat).items():
                    np.testing.assert_allclose(
                        first[name], model, atol=2e-6, err_msg=name
                    )
                before = _frame(i, kit, _queued(0.64 - 1e-5, previous), not old_flat)
                after = _frame(i, kit, _queued(0.64 + 1e-5, previous), not old_flat)
                for name in ("fitter/left_shoe", "fitter/right_shoe"):
                    np.testing.assert_allclose(
                        before[name], after[name], atol=1e-4, err_msg=name
                    )

    def test_removers_step_and_reach_without_losing_support_or_extending_limbs(self):
        for i, kit, incoming_flat in product(range(4), _KITS, (False, True)):
            with self.subTest(
                corner=WHEEL_NAMES[i], kit=kit, incoming_flat=incoming_flat
            ):
                frames = [
                    _frame(i, kit, _queued(t * _STEP), incoming_flat)
                    for t in range(31, 64)
                ]
                for name in frames[0]:
                    models = np.array([frame[name] for frame in frames])
                    if name.endswith(("upper_arm", "forearm")):
                        self.assertLess(
                            np.linalg.norm(models[:, :3, 1], axis=1).max(), 1.001, name
                        )
                    if name.startswith("remover/") and name.endswith(("shoe", "hand")):
                        travel = np.linalg.norm(
                            np.diff(models[:, :3, 3], axis=0), axis=1
                        )
                        self.assertLess(travel.max(), 0.10, name)
                toe = (0, 0.212 * _proportions(kit).leg, 0, 1)
                for frame in frames:
                    for role in ("remover", "fitter", "gun"):
                        left = frame[f"{role}/left_shoe"] @ toe
                        right = frame[f"{role}/right_shoe"] @ toe
                        self.assertAlmostEqual(min(left[2], right[2]), 0, places=6)

    def test_first_socket_follows_the_raised_hub_with_both_gloves_seated(self):
        for i, kit, flat in product(range(4), _KITS, (False, True)):
            with self.subTest(corner=WHEEL_NAMES[i], kit=kit, incoming_flat=flat):
                phase = _LOOSEN[i] + 0.008
                t = max(phase * 7, 0.64 + phase / 0.4)
                change = _queued(t)
                frame = _frame(i, kit, change, flat)
                radius = 0.306 if i < 2 else 0.344
                hub = radius * (0.67 if flat else 1) + change.lift
                self.assertAlmostEqual(frame["gun/Socket"][2, 3], hub, places=6)
                for side, x, y, z in (
                    ("left", -0.028, -0.277, -0.084),
                    ("right", 0.02, -0.14, -0.055),
                ):
                    grip = frame["gun/Wrench"] @ (
                        x,
                        SOCKET[1] + y,
                        radius + 0.055 + z,
                        1,
                    )
                    np.testing.assert_allclose(
                        frame[f"gun/{side}_hand"][:, 3], grip, atol=1e-6
                    )
