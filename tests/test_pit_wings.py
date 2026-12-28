"""Wing geometry and absolute-clock pit exchange, without an OpenGL context."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.aerodynamics import Wing
from downforce.car_mesh import body_mesh, wing_mesh, wing_start
from downforce.damage import REPAIR_TIME, Health
from downforce.damage3d import _damaged_body, wing_piece
from downforce.pit_wings import WingChange, _assembly
from downforce.scene3d import Pose, transforms
from downforce.vehicle import Car


class WingExchangeTests(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)
        self.car.wing = Wing(3, 2, 3)
        health = Health()
        health.damage.update({"Front wing": 0.65, "Rear wing": 0.23})
        health.cause["Front wing"] = "Left front impact"
        self.pose = Pose.sample(1, self.car, health=health)

    def test_only_the_selected_mesh_changes_in_the_body_buffer(self):
        self.assertEqual((self.pose.front_wing, self.pose.rear_wing), (-2, 1))
        for wing in (Wing(1, 0, 2), Wing(2, 2, 0), self.car.wing, Car1989.wing):
            p = replace(
                self.pose,
                wing=wing,
                pigment=(84, 26, 35),
                sponsors=("WREN", "", "WREN"),
            )
            base = body_mesh(
                p.number, p.pigment, wing, separate_head=True, sponsors=p.sponsors
            )
            block = wing_mesh(p.number, p.pigment, wing, p.sponsors)
            start = wing_start(p, p.pigment, False)
            end = start + len(block)
            np.testing.assert_array_equal(base[start:end], block)
            damaged = _damaged_body(base, replace(p, rear_wing=3), p.pigment, False)
            np.testing.assert_array_equal(base[:start], damaged[:start])
            np.testing.assert_array_equal(base[end:], damaged[end:])
            front = block[:, 0] > 0
            if wing.front:
                np.testing.assert_array_equal(
                    damaged[start:end][front], wing_piece(block, True, -2)
                )
            self.assertFalse(damaged[start:end][~front, :3].any())
            panel = replace(
                p, front=2, rear=-2, detached=("Rear",), front_wing=0, rear_wing=0
            )
            np.testing.assert_array_equal(
                _damaged_body(base, panel, p.pigment, False)[start:end], block
            )

    def test_each_exchange_can_be_sampled_backwards_with_both_hands_on_the_blade(self):
        for wing in (Wing(1, 0, 2), self.car.wing, Car1989.wing):
            p = replace(self.pose, wing=wing, rear_wing=2)
            body = next(transforms(p))
            for front in (True, False):
                if front and not wing.front:
                    continue
                for choice in ("standard", "catgirls", "schoolgirls", "maids"):
                    kit = (0x087562, True, choice)
                    for t in (0.66, 0.335, 0.5, 0.66):
                        swap = WingChange(p, 0, front, t)
                        pose = swap.chassis(p)
                        self.assertEqual(
                            pose.front_wing if front else pose.rear_wing, 3
                        )
                        self.assertEqual(
                            pose.rear_wing if front else pose.front_wing,
                            2 if front else -2,
                        )
                        parts = {
                            part.name: part for part in swap.parts(body, kit, p.vintage)
                        }
                        for kind in ("Used", "Fresh"):
                            blade = parts[f"{swap.name}/{kind}"]
                            if t == 0.5:
                                low = blade.vertices[:, 2].min() + blade.model[2, 3]
                                self.assertGreater(low, 0.10)
                                continue
                            if (kind == "Fresh") != (t > 0.5):
                                continue
                            _, grips = _assembly(blade.key[1:])
                            for j, side in enumerate((-1, 1)):
                                pair = (
                                    grips[j]
                                    if side == swap.direction
                                    else grips[j, ::-1]
                                )
                                for hand, point in zip(
                                    ("left", "right"), pair, strict=True
                                ):
                                    hand = parts[f"{swap.name} {side}/{hand}_hand"]
                                    np.testing.assert_allclose(
                                        hand.model[:3, 3],
                                        (blade.model @ (*point, 1))[:3],
                                        atol=1e-6,
                                    )

    def test_missing_assembly_and_queued_roll_up(self):
        for name in ("Front wing", "Rear wing"):
            p = replace(self.pose, front_wing=-3, rear_wing=3)
            job = SimpleNamespace(
                car=p, repair=name, wait=2, repair_age=0.65, service_age=0.65
            )
            self.assertEqual(WingChange.sample(job, 0).t, 0)
            job.repair_age = job.service_age = REPAIR_TIME[name] * 0.5
            swap = WingChange.sample(job, 0)
            kit = (0x087562, True, "standard")
            names = {part.name for part in swap.parts(np.eye(4), kit, False)}
            self.assertIn(f"{name}/Fresh", names)
            self.assertNotIn(f"{name}/Used", names)
            job.repair_age = job.service_age = REPAIR_TIME[name] * 0.95
            fitted = WingChange.sample(job, 0).chassis(p)
            self.assertEqual(
                (fitted.front_wing, fitted.rear_wing),
                (0, 3) if name == "Front wing" else (-3, 0),
            )
