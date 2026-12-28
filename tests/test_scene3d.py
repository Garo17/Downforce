"""CPU-only checks for race snapshots, DF-01 placement and camera projection."""

import math
import pickle
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from downforce.aerodynamics import Wing
from downforce.car_mesh import wheel_mesh
from downforce.clutch import RESTART_TIME, Clutch
from downforce.driver_gestures import note_contact
from downforce.pack import grid
from downforce.scene3d import VIEWS, Pose, Projection, transforms
from downforce.scenery import Camera
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.vehicle import Car
from downforce.visor import Visor

SIZE = (914, 434)


def height_field(shape):
    y, x = np.mgrid[:220, :320] * 0.5 + 0.25
    layer = shape(x, y).astype("f4")
    return Terrain(SimpleNamespace(width=160, height=110, layers={"height": layer}))


class PoseTests(unittest.TestCase):
    def test_contact_gesture_waits_for_the_car_to_settle_and_expires(self):
        car = Car(22, 7, 0)
        car.vx = 28
        note_contact(car, 10.0)
        note_contact(car, 10.4)
        self.assertIsNone(Pose.sample(0, car, elapsed=10.2).gesture)
        pose = Pose.sample(0, car, elapsed=10.6)
        self.assertEqual(pose.gesture.kind, "protest")
        self.assertAlmostEqual(pose.gesture.age, 0.37)
        car._lat_g = 1.1
        self.assertIsNone(Pose.sample(0, car, elapsed=10.6).gesture)
        car._lat_g = 0
        car.visor = Visor(phase=0.4)
        self.assertIsNone(Pose.sample(0, car, elapsed=10.6).gesture)
        car.visor = Visor()
        self.assertIsNone(Pose.sample(0, car, elapsed=12.0).gesture)
        self.assertEqual(pose.gesture.kind, "protest")

    def test_clutch_stall_raises_a_hand_until_restart(self):
        car = Car(22, 7, 0)
        car.clutch = Clutch(stalled=True, restart=RESTART_TIME - 0.5)
        self.assertEqual(Pose.sample(0, car).gesture.kind, "stall")
        car.clutch.stalled = False
        self.assertIsNone(Pose.sample(0, car).gesture)

    def test_snapshot_stays_with_the_car_after_the_next_tick(self):
        car = Car(22, 7, 0)
        car.vx, car.vy = 30, 4
        car.wing = Wing(2, 1, 3)
        pose = Pose.sample(5, car)
        car.x += 1
        car.steering = 0.3
        car.wing = Wing()
        self.assertEqual((pose.number, pose.x, pose.speed, pose.steering), (12, 22, 30, 0))
        self.assertEqual(pose.wing, Wing(2, 1, 3))
        with self.assertRaises(FrozenInstanceError):
            pose.x = 9
        with self.assertRaises(FrozenInstanceError):
            pose.wing.rear = 2

    def test_body_pivots_at_cg_while_all_tyres_keep_contact(self):
        pose = Pose.sample(0, Car(18, 30, math.pi / 2))
        moving = replace(pose, pitch=0.067, roll=0.105, wheel_spin=1.31, steering=0.15)
        body, *wheels = transforms(moving)
        np.testing.assert_allclose(
            body @ (0, 0, Car.CG_HEIGHT, 1), (18, 30, Car.CG_HEIGHT, 1), atol=2e-6
        )
        # With +X pointing down the track, positive pitch lifts the nose and roll dips the left.
        self.assertGreater(body[2, 0], 0)
        self.assertGreater(body[2, 1], 0)
        for i, matrix in enumerate(wheels):
            front = i < 2
            x = 18 + Car.HALF_TRACK * (1 if i % 2 == 0 else -1)
            y = 30 + (Car.FRONT if front else -Car.REAR)
            np.testing.assert_allclose(matrix[:2, 3], (x, y), atol=3e-6)
            tyre = wheel_mesh(front)[:, :3]
            lowest = (tyre @ matrix[2, :3] + matrix[2, 3]).min()
            self.assertAlmostEqual(lowest, 0, delta=0.003)

    def test_steering_changes_only_front_axles_and_spin_preserves_them(self):
        pose = Pose.sample(1, Car(1, 2, 0.8))
        base = list(transforms(pose))
        turned = list(transforms(replace(pose, steering=-0.2)))
        spun = list(transforms(replace(pose, steering=-0.2, wheel_spin=math.pi / 2)))
        np.testing.assert_array_equal([turned[i] for i in (0, 3, 4)], [base[i] for i in (0, 3, 4)])
        for i in range(1, 5):
            angle = pose.heading - (0.2 if i in (1, 2) else 0)
            np.testing.assert_allclose(
                turned[i][:3, 0], (math.cos(angle), math.sin(angle), 0), atol=1e-6
            )
            np.testing.assert_array_equal(turned[i][:, 1], spun[i][:, 1])
            np.testing.assert_allclose(spun[i][:3, 2], turned[i][:3, 0], atol=1e-6)

    def test_tyre_tread_touches_banked_hill_at_any_heading(self):
        terrain = height_field(lambda x, y: 0.165 * x + 0.095 * y + 12)
        for heading in (0, 1.04, math.pi):
            car = Car(62, 42, heading)
            car.steering, car.wheel_spin = 0.18, 1.24
            pose = Pose.sample(0, car, terrain)
            self.assertEqual((car.pitch, car.roll), (0, 0))
            self.assertAlmostEqual(pose.z, terrain.sample(car.x, car.y), places=5)
            body, *wheels = transforms(pose)
            # The chassis rests parallel to the road before the first physics tick.
            normal = np.array([-0.165, -0.095, 1])
            np.testing.assert_allclose(body[:3, 2], normal / np.linalg.norm(normal), atol=1e-5)
            for i, wheel in enumerate(wheels):
                tyre = wheel_mesh(i < 2)[:, :3]
                x, y, z = (tyre @ wheel[:3, :3].T + wheel[:3, 3]).T
                clearance = z - terrain.sample(x, y)
                self.assertAlmostEqual(clearance.min(), 0, delta=0.003)

    def test_terrain_does_not_add_slope_twice_or_change_steering_with_body_roll(self):
        terrain = height_field(lambda x, y: x * 0.10 + y * 0.06)
        car = Car(60, 51, 0)
        car.vx = 15
        car.pitch, car.roll = 0.11, 0.08
        pose = Pose.sample(2, car, terrain)
        self.assertEqual((pose.pitch, pose.roll), (car.pitch, car.roll))
        body, *wheels = transforms(pose)
        np.testing.assert_allclose(
            body @ (0, 0, Car.CG_HEIGHT, 1), (60, 51, pose.z + Car.CG_HEIGHT, 1), atol=1e-5
        )
        other = list(transforms(replace(pose, pitch=-0.02, roll=-0.04)))
        np.testing.assert_array_equal(wheels, other[1:])


class ProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        cls.poses = tuple(Pose.sample(i, car) for i, car in enumerate(grid(cls.track)))

    def camera(self, up=True, zoom=19):
        # Exercise the real software frame calculations without building a landscape.
        with patch("downforce.scenery.landscape", return_value=(None, 1)):
            cam = Camera(self.track, SIZE)
        cam.up = up
        cam.zoom = zoom
        return cam

    def project(self, mode, focus=0, wide=0, size=SIZE, **options):
        return Projection(self.camera(**options), self.poses, focus, VIEWS.index(mode), wide, size)

    def test_overhead_matches_software_for_all_six_focus_choices(self):
        poses = tuple(replace(p, heading=0.61, speed=35) for p in self.poses)
        for up in (True, False):
            for wide in (0, 0.4, 1):
                for i, p in enumerate(poses):
                    cpu = self.camera(up)
                    cpu.frame(p, field=poses, wide=wide)
                    view = Projection(self.camera(up), poses, i, VIEWS.index("OVERHEAD"), wide, SIZE)
                    for other in poses:
                        position = (other.x, other.y)
                        self.assertLess(cpu.screen(position).distance_to(view.screen(position)), 1e-6)

    def test_start_frames_six_cars_and_focus_survives_a_retirement(self):
        for up in (True, False):
            view = self.project("GRANDSTAND", wide=1, zoom=40, up=up)
            for pose in self.poses:
                x, y = view.screen((pose.x, pose.y))
                self.assertTrue(0 < x < SIZE[0] and 0 < y < SIZE[1])
        view = Projection(self.camera(), self.poses[1:], 5, VIEWS.index("CHASE"), 0, SIZE)
        self.assertEqual(view.origin, (self.poses[5].x, self.poses[5].y))

    def test_chase_shortens_distant_objects_and_rejects_points_behind_eye(self):
        view = self.project("CHASE")
        x, y = view.origin
        near, far = view.screen((x, y)), view.screen((x + 25, y))
        self.assertLess(far.y, near.y)
        self.assertAlmostEqual(far.x, near.x)
        self.assertLess(view.screen((x + 25, y + 1)).x - far.x, view.screen((x, y + 1)).x - near.x)
        self.assertLess(view.screen((x, y), 1).y, near.y)
        self.assertLess(view.screen((x - 35, y)).x, 0)

        def depth(distance):
            _, _, z, w = view.matrix @ (x + distance, y, 0, 1)
            return z / w

        self.assertTrue(-1 < depth(0) < depth(25) < depth(800) < 1)

    def test_zoom_changes_scale_and_expansion_preserves_proportions(self):
        x, y = self.poses[0].x, self.poses[0].y

        def span(view):
            return view.screen((x, y)).distance_to(view.screen((x, y + 1)))

        for name in VIEWS:
            small = self.project(name, zoom=10)
            large = self.project(name, zoom=20)
            expanded = self.project(name, zoom=20, size=(1280, 768))
            self.assertGreater(span(large), span(small))
            self.assertAlmostEqual(span(expanded) / span(large), 1280 / SIZE[0])

    def test_grid_labels_follow_elevation_and_the_graphics_worker_never_gets_the_map(self):
        terrain = height_field(lambda x, y: x * 0.2 + y * 0.04 + 5)
        poses = tuple(Pose.sample(i, Car(85 - 4 * i, 60 + (i % 2) * 3, 0), terrain) for i in range(6))
        for mode in range(len(VIEWS)):
            view = Projection(self.camera(zoom=36), poses, 2, mode, 1, SIZE, terrain)
            payload = pickle.dumps(view)
            self.assertLess(len(payload), 2048)
            worker = pickle.loads(payload)
            self.assertEqual(view.altitude, poses[2].z)
            for pose in poses:
                point = (pose.x, pose.y)
                if mode == VIEWS.index("GRANDSTAND"):
                    x, y = view.screen(point)
                    self.assertTrue(0 < x < SIZE[0] and 0 < y < SIZE[1])
                self.assertEqual(worker.screen(point, 1.42), view.screen(point, 1.42))
            # A track hazard between two cars also needs a height.
            for x, y, z in ((poses[2].x, poses[2].y, 1.42), (80.3, 63.2, 0)):
                u, v, _, w = view.matrix @ (x, y, terrain.sample(x, y) + z, 1)
                expected = ((u / w + 1) * SIZE[0] / 2, (v / w + 1) * SIZE[1] / 2)
                np.testing.assert_allclose(view.screen((x, y), z), expected, atol=1e-4)

    def test_chase_eye_and_sight_line_clear_the_crest(self):
        terrain = height_field(lambda x, y: 10 + np.maximum(0, 6 - 0.40 * abs(x - 65)))
        for heading in (0, math.pi):
            car = Car(75, 50, heading)
            pose = Pose.sample(0, car, terrain)
            for zoom in (8, 16, 40):
                view = Projection(self.camera(zoom=zoom), [pose], 0, 1, 0, SIZE, terrain)
                self.assertGreater(view.tilt, 0)
                distance = 0.68 * SIZE[0] / view.ppm
                line = np.linspace(0.05, 1, 40)[:, None] * distance * np.array(view.eye)
                x, y, z = (line + [car.x, car.y, pose.z]).T
                self.assertTrue(np.all(z > terrain.sample(x, y)))
                self.assertGreater(z[-1] - terrain.sample(x[-1], y[-1]), 0.5)
