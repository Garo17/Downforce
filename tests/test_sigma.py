"""The imported driver belongs only to the #07 DF-89."""

import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import Car1989
from downforce.damage3d import parts
from downforce.drive import AdelaideSession
from downforce.driver_1989_mesh import (
    STEERING_RATIO,
    helmet_pose,
    sigma_helmet,
    sigma_visor,
    wheel_turn,
)
from downforce.scene3d import Pose, transforms
from downforce.sigma import DriverRig
from downforce.track import Track
from downforce.trackside import DriverCloseup
from downforce.vehicle import Car

ASSET = Path(__file__).resolve().parents[1] / "downforce/data/sigma_1989.npz"


class SigmaTests(unittest.TestCase):
    def test_driver_follows_only_the_1989_seven(self):
        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = lambda data, dynamic=False: (
            (data, None, Mock()) if dynamic else (data, None)
        )
        list(parts(gpu, Pose.sample(0, Car(0, 0, 0)), 0))
        list(parts(gpu, Pose.sample(1, Car1989(0, 0, 0)), 0))
        pose = Pose.sample(0, Car1989(4, 9, 1.2))
        list(parts(gpu, replace(pose, vacant=True), 0))
        gpu.sigma_driver.assert_not_called()
        p = replace(pose, steering=0.12, speed=35, elapsed=21)
        objects = list(parts(gpu, p, 0))
        angle = p.steering * STEERING_RATIO
        gpu.sigma_driver.assert_called_once_with(angle, p.speed, p.elapsed, False)
        driver = next(m for mesh, m in objects if mesh is gpu.sigma_driver.return_value)
        self.assertIs(driver, objects[0][1])
        wheel, model = objects[6]
        np.testing.assert_allclose(model, driver @ wheel_turn(angle))
        self.assertIs(wheel, list(parts(gpu, pose, 0))[6][0])

        helmeted = replace(p, sigma_helmet=True)
        worn = list(parts(gpu, helmeted, 0))
        gpu.sigma_driver.assert_called_with(angle, p.speed, p.elapsed, True)
        self.assertIs(worn[6][0], wheel)
        self.assertIs(objects[7][0], gpu.sigma.head)
        np.testing.assert_allclose(objects[7][1], driver @ helmet_pose(p))
        self.assertEqual(len(worn), len(objects) + 1)
        shell, head = worn[7]
        self.assertIs(worn[8][0], gpu.sigma.face)
        self.assertIs(worn[8][1], head)
        glass = gpu.bodies["sigma visor"]
        self.assertFalse(any(mesh is glass for mesh, _ in worn))
        self.assertTrue(np.isfinite(shell[0]).all())
        np.testing.assert_allclose(head, driver @ helmet_pose(helmeted))
        self.assertGreater(helmet_pose(helmeted)[1, 0], 0)
        self.assertIs(shell, list(parts(gpu, helmeted, 0))[7][0])
        self.assertIs(glass, gpu.bodies["sigma visor"])
        self.assertEqual(len(list(parts(gpu, p, 0))), len(objects))

        shifting = replace(helmeted, shift_reach=0.9, shift_throw=-0.6)
        self.assertIs(list(parts(gpu, shifting, 0))[7][0], shell)
        gpu.sigma_driver.assert_called_with(
            angle, p.speed, p.elapsed, True, shift_reach=0.9, shift_throw=-0.6
        )
        list(parts(gpu, replace(shifting, shift_reach=0), 0))
        gpu.sigma_driver.assert_called_with(angle, p.speed, p.elapsed, True)

    def test_both_eyes_are_behind_glass_and_clear_of_the_shell(self):
        with np.load(ASSET) as data:
            end = int(data["face_end"])
            self.assertEqual(end % 3, 0)
            self.assertLess(end, int(data["body_start"]))
            face = data["indices"][:end]
            active = data["joints"][face][data["weights"][face] > 0]
            self.assertTrue((data["names"][active] == "fixed").all())
            skin = data["vertices"][face]

        def depth(mesh, y, z):
            # Intersect a line of sight from the front with each triangle.
            a, b, c = mesh[:, :3].reshape(-1, 3, 3).transpose(1, 0, 2)
            u, v = b - a, c - a
            det = u[:, 1] * v[:, 2] - v[:, 1] * u[:, 2]
            det[abs(det) < 1e-10] = np.nan
            y, z = y - a[:, 1], z - a[:, 2]
            s = (y * v[:, 2] - z * v[:, 1]) / det
            t = (z * u[:, 1] - y * u[:, 2]) / det
            hits = (s >= 0) & (t >= 0) & (s + t <= 1)
            return (a[:, 0] + s * u[:, 0] + t * v[:, 0])[hits]

        shell, glass = sigma_helmet(), sigma_visor()
        self.assertTrue(np.isfinite(glass).all())
        self.assertTrue(((glass[:, 9] > 0) & (glass[:, 9] < 0.3)).all())
        for y in (-0.032, 0.032):
            eye = depth(skin, y, 0.757).max()
            self.assertLess(depth(shell, y, 0.757).max(), eye)
            lens = depth(glass, y, 0.757)
            self.assertEqual(len(lens), 1)
            self.assertGreater(lens[0], eye)

    def test_helmet_uses_only_the_suit_and_gloves_below_the_shell(self):
        with np.load(ASSET) as data:
            start = int(data["body_start"])
            self.assertEqual(start % 3, 0)
            body = data["indices"][start:]
            self.assertLess(data["vertices"][body, 2].max(), 0.73)
            self.assertGreater(data["vertices"][body, 0].max(), 0.39)
            names = data["names"][data["joints"][body]]
            active = set(names[data["weights"][body] > 0])
            self.assertTrue({"hand.L", "hand.R"} <= active)
            self.assertFalse(any(name.startswith("hair.") for name in active))

    def test_helmet_toggle_survives_restart_and_restores_cached_hair(self):
        with patch("downforce.drive.Camera"):
            session = AdelaideSession(Track(CIRCUIT), vintage=True)
        session.key(pg.K_j)
        session.cam.grid_time = 0
        session.render3d = Mock(terrain=None)

        def frame():
            self.assertIsNotNone(session._circuit(None, 0), session.view_error)
            return session.render3d.draw.call_args.args[2][0]

        original = frame()
        self.assertFalse(original.sigma_helmet)
        session.key(pg.K_h)
        worn = frame()
        self.assertEqual(worn, replace(original, sigma_helmet=True))
        self.assertTrue(session.cam.driver_closeup)
        session.key(pg.K_h)
        self.assertIs(frame(), original)
        self.assertTrue(worn.sigma_helmet)
        session.key(pg.K_h)
        session.key(pg.K_r)
        self.assertTrue(frame().sigma_helmet)

    def test_seated_asset_and_closeup(self):
        with np.load(ASSET) as data:
            v, i, rgb = data["vertices"], data["indices"], data["rgb"]
        self.assertEqual(rgb.shape[2], 3)
        self.assertEqual(rgb.dtype, np.uint8)
        self.assertEqual(i.size % 3, 0)
        self.assertLess(i.max(), len(v))
        self.assertTrue(np.isfinite(v).all())
        self.assertTrue(((v[:, 6:] >= 0) & (v[:, 6:] <= 1)).all())
        np.testing.assert_allclose(np.linalg.norm(v[:, 3:6], axis=1), 1, atol=2e-6)
        for side in (-1, 1):
            grip = np.array((0.37, 0.125 * side, 0.577))
            self.assertLess(np.linalg.norm(v[:, :3] - grip, axis=1).min(), 0.025)
        car = Pose.sample(0, Car1989(850, 1560, 2.5))
        camera = DriverCloseup(car, (1366, 768))
        head = v[v[:, 2] > 0.69, :3]
        self.assertGreater(len(head), 0)
        clip = camera.matrix @ next(transforms(car)) @ np.c_[head, np.ones(len(head))].T
        self.assertTrue((abs(clip[:3]) < clip[3]).all())

    def test_both_driving_gloves_keep_their_textured_panels(self):
        with np.load(ASSET) as data:
            names = data["names"][data["joints"][:, 0]]
            uv = data["vertices"][:, 6:8]
            atlas = data["rgb"]
        for side in "LR":
            with self.subTest(side=side):
                # A bare-hand export assigns every finger the same solid swatch.
                pixels = uv[names == "hand." + side] * atlas.shape[1::-1]
                x, y = pixels.astype(int).T
                colours = atlas[y, x].astype(int)
                self.assertTrue((colours.max(axis=1) < 80).any())
                self.assertTrue((colours.min(axis=1) > 165).any())
                self.assertTrue(((colours[:, 2] - colours[:, 0]) > 80).any())

    def test_gloves_turn_with_the_rim_and_sleeves_stay_connected(self):
        with np.load(ASSET) as data:
            rig = DriverRig(data)
            joints, weights = data["joints"], data["weights"]
        self.assertLess(joints.max(), len(rig.names))
        np.testing.assert_allclose(weights.sum(axis=1), 1, atol=1e-6)
        hub = (0.37, 0, 0.577, 1)
        for angle in (-2.75, -0.8, 0, 0.8, 2.75):
            rim = wheel_turn(angle)
            np.testing.assert_allclose(rim @ hub, hub, atol=1e-7)
            pose = dict(zip(rig.names, rig.pose(angle, 0, 0), strict=True))
            for sign, suffix in ((-1, ".L"), (1, ".R")):
                hand, forearm = "hand" + suffix, "forearm" + suffix
                glove = pose[hand]
                self.assertTrue(
                    (
                        (joints[:, 0] == rig.names.index(hand)) & (weights[:, 0] == 1)
                    ).any()
                )
                if abs(angle) < 0.9:
                    np.testing.assert_allclose(glove, rim, atol=1e-7)
                # The low hand goes down, even at locks that require feeding the rim.
                grip = glove @ (0.37, sign * 0.125, 0.577, 1)
                if angle:
                    self.assertGreater((0.577 - grip[2]) * sign * angle, 0)
                wrist = (*rig.rest[hand], 1)
                elbow = (*rig.rest[forearm], 1)
                np.testing.assert_allclose(
                    glove @ wrist, pose[forearm] @ wrist, atol=1e-6
                )
                np.testing.assert_allclose(
                    pose[forearm] @ elbow, pose["upper_arm" + suffix] @ elbow, atol=1e-6
                )

    def test_right_glove_reaches_the_shifter_as_left_glove_stays_on_wheel(self):
        with np.load(ASSET) as data:
            rig = DriverRig(data)
        contact = (0.370, 0.125, 0.577, 1)
        elbow = (*rig.rest["forearm.R"], 1)
        wrist = (*rig.rest["hand.R"], 1)
        left = [rig.names.index(name) for name in ("upper_arm.L", "forearm.L", "hand.L")]
        right = [rig.names.index(name) for name in ("upper_arm.R", "forearm.R", "hand.R")]
        for angle in (-2.75, -0.8, 0, 0.8, 2.75):
            driving = rig.pose(angle, 0, 0)
            previous = driving[right[-1]] @ contact
            for reach in np.linspace(0, 1, 21):
                pose = rig.pose(angle, 0, 0, shift_reach=reach, shift_throw=0.7)
                np.testing.assert_array_equal(pose[left], driving[left])
                upper, forearm, glove = pose[right]
                np.testing.assert_allclose(upper @ elbow, forearm @ elbow, atol=1e-6)
                np.testing.assert_allclose(forearm @ wrist, glove @ wrist, atol=1e-6)
                grip = glove @ contact
                self.assertLess(np.linalg.norm(grip - previous), 0.025)
                previous = grip
            np.testing.assert_allclose(grip, (0.304 + 0.022 * 0.7, 0.147, 0.525, 1), atol=1e-6)
            opposite = rig.pose(angle, 0, 0, shift_reach=1, shift_throw=-0.7)
            self.assertLess((opposite[right[-1]] @ contact)[0], grip[0] - 0.025)

    def test_wind_bends_the_ends_and_stops_with_the_car(self):
        with np.load(ASSET) as data:
            rig = DriverRig(data)
            vertices, weights, joints = (
                data["vertices"],
                data["weights"],
                data["joints"],
            )
        tips = (joints[:, 0] == rig.names.index("hair.nape")) & (weights[:, 0] > 0.9)
        rest = vertices[tips, :3]
        self.assertGreater(len(rest), 0)

        def tips_at(speed, clock):
            matrices = rig.pose(0, speed, clock)
            skin = np.einsum("ni,nijk->njk", weights[tips], matrices[joints[tips]])
            return np.einsum("nij,nj->ni", skin[:, :3, :3], rest) + skin[:, :3, 3]

        fast = tips_at(80, 2)
        self.assertLess(fast[:, 0].mean(), tips_at(10, 2)[:, 0].mean() - 0.04)
        self.assertGreater(fast[:, 2].mean(), rest[:, 2].mean() + 0.02)
        self.assertGreater(np.max(abs(tips_at(80, 2.1) - fast)), 0.002)
        np.testing.assert_array_equal(tips_at(80, 2), fast)
        np.testing.assert_allclose(tips_at(0, 2.1), rest, atol=1e-7)
        np.testing.assert_array_equal(
            rig.pose(0, 80, 2)[rig.names.index("fixed")], np.eye(4)
        )

    def test_closeup_restores_camera(self):
        with patch("downforce.drive.Camera"):
            session = AdelaideSession(Track(CIRCUIT), vintage=True)
        session.key(pg.K_j)
        self.assertTrue(session.cam.driver_closeup)
        session.key(pg.K_j)
        self.assertFalse(session.cam.driver_closeup)
        self.assertEqual(session.view_mode, 3)
        session.key(pg.K_j)
        session.key(pg.K_v)
        self.assertFalse(session.cam.driver_closeup)
        self.assertEqual(session.view_mode, 4)
