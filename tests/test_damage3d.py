"""Renderer-only damage, repairs and puddles. No display or context required."""

import unittest
from dataclasses import replace
from itertools import product
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.aerodynamics import Wing
from downforce.car_mesh import body_mesh, wheel_mesh
from downforce.damage import Hazard, Health
from downforce.damage3d import loose_wheels, particles, parts
from downforce.scene3d import WHEEL_NAMES, Pose, transforms, tyre_half_width
from downforce.terrain import Terrain
from downforce.vehicle import Car
from downforce.wheel_loss import LIFETIME, WheelLoss, position


class DamageViewTests(unittest.TestCase):
    def setUp(self):
        self.car = Car(31, 12, 0)
        self.car.vx = 17
        self.car.wing = Wing(2, 2, 2)
        self.health = Health()
        self.terrain = Terrain(SimpleNamespace(width=60, height=28, layers={}))
        self.view = SimpleNamespace(angle=0.6, tilt=0.94, mode=0)

    def pose(self):
        return Pose.sample(0, self.car, self.terrain, self.health, wet=True, elapsed=5.5)

    def test_impacts_persist_in_snapshot_then_vanish_after_service(self):
        self.health.damage.update(Front=0.52, Rear=0.21, Engine=0.62, Brakes=0.69)
        self.health.cause.update(Front="Left front impact", Rear="Right side impact")
        self.health.puncture = "RR"
        self.health.apply(self.car)
        old = self.pose()
        self.health.service(self.car, tuple(self.health.damage), True, 2)
        new = self.pose()
        self.assertEqual((old.front, old.rear, old.puncture), (-2, 1, "RR"))
        self.assertTrue(old.brakes)
        self.assertGreater(old.smoke, 0.55)
        self.assertEqual(
            (new.front, new.rear, new.puncture, new.smoke, new.brakes), (0, 0, None, 0.0, False)
        )
        self.assertEqual(old.wing, new.wing)

    def test_dented_gpu_buffer_is_reused_and_restored(self):
        gpu = Mock(bodies={}, wheels=(object(), object()))
        vbo, gear = Mock(), Mock()
        buffers = iter((vbo, gear))
        gpu._mesh.side_effect = lambda data, dynamic=False: (
            ("body", "shadow", next(buffers)) if dynamic else ("tyre", "shadow")
        )
        clean = self.pose()
        bent = replace(clean, front=-2, rear=1, puncture="RL", brakes=True)
        original = body_mesh(clean.number, 1, clean.wing, separate_head=True)
        self.assertEqual(len(list(parts(gpu, clean, 1))), 7)
        vbo.write.assert_not_called()
        list(parts(gpu, bent, 1))
        vbo.write.assert_called_once()
        dents = vbo.write.call_args.args[0]
        self.assertFalse(np.array_equal(original, dents))
        np.testing.assert_array_equal(
            dents[np.abs(original[:, 0]) < 0.5], original[np.abs(original[:, 0]) < 0.5]
        )
        n = gpu._mesh.call_count
        list(parts(gpu, bent, 1))
        vbo.write.assert_called_once()
        list(parts(gpu, clean, 1))
        self.assertEqual(gpu._mesh.call_count, n)
        self.assertIs(vbo.write.call_args.args[0], original)
        self.assertEqual(vbo.write.call_count, 2)
        self.assertEqual(gear.write.call_count, 3)

    def test_puncture_only_collapses_the_correct_corner(self):
        p = self.pose()
        base = list(transforms(p))
        for i, name in enumerate(WHEEL_NAMES):
            changed = list(transforms(replace(p, puncture=name)))
            for j in range(4):
                if i == j:
                    self.assertLess(changed[j + 1][2, 3], base[j + 1][2, 3] - 0.09)
                else:
                    np.testing.assert_array_equal(base[j + 1], changed[j + 1])

    def test_wheel_loss_omits_one_mesh_and_leans_toward_its_hub(self):
        car = Car1989(20, 12, 0)
        gpu = Mock(bodies={}, wheel_draws=set())
        gpu._mesh.side_effect = lambda _, dynamic=False: (object(), object(), Mock()) if dynamic else (
            object(), object()
        )
        intact = list(parts(gpu, Pose.sample(1, car), 1))
        for i, corner in enumerate(WHEEL_NAMES):
            with self.subTest(corner=corner):
                event = WheelLoss(corner, 5, car.x, car.y, 0, 12, 2, 3, 0, 0.25, False)
                car.wheel_loss = event
                snapshot = Pose.sample(1, car, elapsed=5.5)
                car.wheel_loss = None
                self.assertIs(snapshot.wheel_loss, event)
                self.assertEqual(snapshot.missing_wheel, i)
                damaged = list(parts(gpu, snapshot, 1))
                self.assertEqual(len(damaged), len(intact) - 1)
                for (mesh, model), (expected_mesh, expected_model) in zip(
                    damaged[1:4], [part for j, part in enumerate(intact[1:5]) if j != i], strict=True,
                ):
                    self.assertIs(mesh, expected_mesh)
                    np.testing.assert_array_equal(model, expected_model)
                hub = (Car.FRONT if i < 2 else -Car.REAR, (-1 if i % 2 == 0 else 1) * Car.HALF_TRACK, 0, 1)
                self.assertLess((damaged[0][1] @ hub)[2], (intact[0][1] @ hub)[2] - 0.035)

    def test_loose_wheel_replays_with_or_without_its_car_in_the_field(self):
        event = WheelLoss("RR", 5, 31, 12, 0, 9, 2, 3, 0, 0.25, True)
        gpu = Mock(bodies={}, wheel_draws=set(), terrain=self.terrain)
        gpu._mesh.return_value = (object(), object())
        pose = replace(Pose.sample(1, Car1989(20, 12, 0)), wheel_loss=event)
        frame = SimpleNamespace(loose_wheels=((pose.number, pose.vintage, event),))

        def model(age):
            [(mesh, matrix, number, vintage, corner)] = loose_wheels(gpu, (), frame, event.elapsed + age)
            self.assertEqual((number, vintage, corner), (8, True, 3))
            np.testing.assert_allclose(matrix[:2, 3], position(event, age), atol=2e-6)
            [(other, replay, *_)] = loose_wheels(gpu, (pose,), None, event.elapsed + age)
            self.assertIs(mesh, other)
            np.testing.assert_array_equal(matrix, replay)
            return matrix

        start = model(0)
        air = model(0.3)
        rest = model(LIFETIME - 0.5)
        self.assertGreater(air[2, 3], start[2, 3] + 0.4)
        self.assertAlmostEqual(rest[2, 3], tyre_half_width(False, True), places=5)
        self.assertAlmostEqual(abs(rest[2, 1]), 1.0)
        np.testing.assert_array_equal(rest, model(LIFETIME - 0.25))
        self.assertEqual(list(loose_wheels(gpu, (), frame, event.elapsed + LIFETIME)), [])

    def test_wets_and_flats_touch_the_road_on_a_bent_axle(self):
        for i, name in enumerate(WHEEL_NAMES):
            side = 1 if i % 2 else -1
            for wet, flat, level in product((True, False), (True, False), (0, 1, 2)):
                tyre = wheel_mesh(i < 2, wet, flat)
                self.assertTrue(np.isfinite(tyre).all())
                for angle in (0.0, 0.42, 1.21):
                    p = replace(
                        self.pose(),
                        wet=wet,
                        front=side * level,
                        rear=side * level,
                        puncture=name if flat else None,
                        wheel_spin=angle,
                    )
                    wheel = list(transforms(p))[i + 1]
                    z = tyre[:, :3] @ wheel[2, :3] + wheel[2, 3]
                    self.assertAlmostEqual(z.min(), 0.0, delta=0.005)

    def test_smoke_and_sparks_follow_the_race_clock(self):
        p = self.pose()
        self.assertIsNone(particles(self.view, [p], None, self.terrain))
        for state in [replace(p, smoke=0.76), replace(p, puncture="FR")]:
            first = particles(self.view, [state], None, self.terrain)
            paused = particles(self.view, [state], None, self.terrain)
            later = particles(self.view, [replace(state, elapsed=6.0)], None, self.terrain)
            np.testing.assert_array_equal(first, paused)
            self.assertFalse(np.array_equal(first, later))
            self.assertTrue(np.isfinite(first).all())

    def test_slick_and_debris_use_surface_height_and_expire(self):
        y, x = np.mgrid[:56, :120]
        terrain = Terrain(
            SimpleNamespace(
                width=60, height=28, layers={"height": (x * 0.024 + y * 0.04 + 13).astype("f4")}
            )
        )
        for name in ("oil", "debris"):
            h = Hazard(name, 20, 21, 2, 51, 2, 5)
            current = SimpleNamespace(hazards=(h,), elapsed=20)
            verts = particles(self.view, [], current, terrain)
            self.assertGreater(verts[:, 2].min(), 13)
            self.assertTrue((verts[:, 2] > terrain.sample(*verts[:, :2].T)).all())
            current.elapsed = 52
            self.assertIsNone(particles(self.view, [], current, terrain))
