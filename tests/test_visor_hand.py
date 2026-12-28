"""The exterior glove tracks the film and restores its wheel grip in-place."""

import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.aerodynamics import Wing
from downforce.damage3d import parts
from downforce.driver_1989_mesh import helmet_pose
from downforce.driver_head import HeadPose
from downforce.scene3d import Pose
from downforce.sigma import DriverRig
from downforce.vehicle import Car
from downforce.visor import PINCH, RELEASE, Visor
from downforce.visor_hand import SIGMA_TAB, tearoff_contact


class Buffer:
    def __init__(self, vertices):
        self.vertices = vertices.copy()
        self.size = vertices.nbytes
        self.writes = 0

    def write(self, vertices, offset=0):
        first = offset // self.vertices.strides[0]
        self.vertices[first : first + len(vertices)] = vertices
        self.writes += 1


def mesh(data, dynamic):
    buf = Buffer(data)
    return buf, None, buf


def body_buffer(gpu, p):
    return next(parts(gpu, p, 0))[0][0]


class ExteriorTearoffTests(unittest.TestCase):
    def test_left_glove_moves_on_each_chassis_and_resets_after_damage(self):
        gp = replace(Pose.sample(0, Car(0, 0, 0)), wing=Wing(2, 2, 2), skirt="Sliding")
        df89 = Pose.sample(1, Car1989(0, 0, 0, number=8))
        for base in (gp, df89):
            for paddles in (False, True):
                p = replace(base, paddles=paddles)
                with self.subTest(vintage=p.vintage, paddles=p.paddles):
                    gpu = SimpleNamespace(bodies={}, _mesh=mesh)
                    buf = body_buffer(gpu, p)
                    static = buf.vertices.copy()
                    pinch = replace(p, visor=Visor(0.9, 0.8, PINCH))
                    self.assertIs(body_buffer(gpu, pinch), buf)
                    changed = (buf.vertices[:, :3] != static[:, :3]).any(axis=1)
                    self.assertTrue(np.all(static[changed, 1] < 0))
                    self.assertGreater(float(buf.vertices[changed, 2].max()), 0.74)
                    posed = buf.vertices.copy()
                    self.assertEqual(buf.writes, 1)
                    body_buffer(gpu, pinch)
                    self.assertEqual(buf.writes, 1)
                    turned = replace(pinch, head=HeadPose(0.15, 0.05, 0.08, 0.002))
                    body_buffer(gpu, turned)
                    self.assertEqual(buf.writes, 2)
                    self.assertFalse(np.array_equal(buf.vertices[changed], posed[changed]))
                    # A normal return to the wheel restores just the sleeve.
                    body_buffer(gpu, p)
                    self.assertEqual(buf.writes, 3)
                    np.testing.assert_array_equal(buf.vertices, static)
                    body_buffer(gpu, replace(pinch, front=2))
                    np.testing.assert_array_equal(buf.vertices[changed], posed[changed])
                    body_buffer(gpu, p)
                    np.testing.assert_array_equal(buf.vertices, static)

    def test_sigma_reaches_the_turned_helmet_and_keeps_both_sleeve_joints_connected(self):
        asset = Path(__file__).resolve().parents[1] / "downforce/data/sigma_1989.npz"
        with np.load(asset) as data:
            rig = DriverRig(data)
        upper, forearm, hand = (
            rig.names.index(name) for name in ("upper_arm.L", "forearm.L", "hand.L")
        )
        right = rig.names.index("hand.R")
        elbow = (*rig.rest["forearm.L"], 1)
        wrist = (*rig.rest["hand.L"], 1)
        pad = (0.387, -0.116, 0.603, 1)
        for angle in (-0.8, 0.0, 0.8):
            p = SimpleNamespace(speed=46.0, steering=angle / 5.5, long_g=0.7)
            head = helmet_pose(p)
            at_rest = rig.pose(angle, 0, 0)
            for t in np.linspace(PINCH, RELEASE, 9):
                grip = head[:3, :3] @ tearoff_contact(SIGMA_TAB, t) + head[:3, 3]
                matrices = rig.pose(angle, 0, 0, tearoff=t, tearoff_grip=grip)
                np.testing.assert_array_equal(matrices[right], at_rest[right])
                np.testing.assert_allclose(matrices[upper] @ elbow, matrices[forearm] @ elbow, atol=1e-6)
                np.testing.assert_allclose(matrices[forearm] @ wrist, matrices[hand] @ wrist, atol=1e-6)
                np.testing.assert_allclose((matrices[hand] @ pad)[:3], grip, atol=1e-6)
