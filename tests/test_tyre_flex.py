"""The DF-89 carcass deforms around a rigid wheel and a planted tread."""

import os
import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce import shaders
from downforce.car_mesh import wheel_mesh
from downforce.damage3d import parts
from downforce.geometry import Geometry
from downforce.renderer3d import _uniform
from downforce.scene3d import Pose, loaded_wheels, rotation, transforms
from downforce.tyre_flex import pack_flex
from downforce.vehicle import Car


def wheels(pose):
    _, *models = transforms(pose)
    loaded_wheels(pose, models)
    return np.array(models)


class TyreFlexTests(unittest.TestCase):
    def test_pack_preserves_normal_support_heat_and_damaged_corners(self):
        pose = replace(
            Pose.sample(0, Car(0, 0, 0)),
            wheel_spin=1.42,
            brake_glow=(0.5,) * 4,
            alignment=Geometry(-320, -180, 0).sample(0.0),
            puncture="FR",
            rear=-2,
        )
        base = wheels(pose)
        packed = base.copy()
        pack_flex(packed, ((-0.625, 0.34), (1.0, 1.0), (1.0, 1.0), (2.0, -2.0)))
        np.testing.assert_array_equal(packed[:, :3], base[:, :3])
        np.testing.assert_array_equal(packed[:, 3, 2:], base[:, 3, 2:])
        np.testing.assert_array_equal(packed[1:3], base[1:3])
        q = packed[[0, 3], 3, :2]
        code = np.rint(q / 4)
        np.testing.assert_allclose(q - 4 * code, base[[0, 3], 3, :2], atol=2e-5)
        np.testing.assert_array_equal(
            (code - 33) / 32, ((-0.625, 0.34375), (1.0, -1.0))
        )
        pack_flex(base, ((0.001, 0.0),) * 4)
        np.testing.assert_array_equal(base, wheels(pose))

    def test_standard_gp_mesh_can_show_1989_tyre_flex(self):
        pose = Pose.sample(0, Car(0, 0, 0))
        gp89 = replace(pose, tyre_flex=((0.5, -0.25),) * 4)
        gpu = SimpleNamespace(
            bodies={},
            wheels=(object(), object()),
            _mesh=Mock(return_value=(None, None, Mock())),
        )
        plain = np.array([model for _, model in list(parts(gpu, pose, 1))[1:5]])
        deformed = np.array([model for _, model in list(parts(gpu, gp89, 1))[1:5]])
        self.assertFalse(gp89.vintage)
        np.testing.assert_array_equal(plain, wheels(pose))
        np.testing.assert_array_equal(
            deformed[:, 3, :2] - plain[:, 3, :2], [[196, 100]] * 4
        )

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_shader_shears_lower_sidewall_across_passes(self):
        import moderngl as gl

        backend = (
            {"backend": "egl"}
            if sys.platform.startswith("linux") and not os.getenv("DISPLAY")
            else {}
        )
        with gl.create_standalone_context(require=330, **backend) as ctx:
            self.addCleanup(ctx.release)
            framebuffer = ctx.simple_framebuffer((1, 1))
            framebuffer.use()
            colour = ctx.program(
                vertex_shader=shaders.VERTEX, varyings=["gl_Position", "n"]
            )
            depth = ctx.program(vertex_shader=shaders.SHADOW, varyings=["gl_Position"])
            mesh = wheel_mesh(True, vintage=True)
            coords = mesh[:, :3]
            vertices = ctx.buffer(mesh)
            colour_vao = ctx.vertex_array(
                colour,
                [(vertices, "3f 3f 3f 1f", "position", "normal", "colour", "polish")],
                skip_errors=True,
            )
            depth_vao = ctx.vertex_array(depth, [(vertices, "3f 28x", "position")])
            output = ctx.buffer(reserve=len(coords) * 7 * 4)

            def capture(program, vao, matrix, stride):
                program["camera"].write(_uniform(np.eye(4)))
                program["model"].write(_uniform(matrix))
                vao.transform(output, mode=gl.POINTS)
                return np.frombuffer(
                    output.read(len(coords) * stride * 4), dtype="f4"
                ).reshape(-1, stride)

            pose = replace(
                Pose.sample(0, Car(0, 0, 0)),
                deflection=(0.034,) * 4,
                alignment=Geometry(-350, -180, 0).sample(0.0),
                contacts=((0.0, 0.10, 0.18),) * 4,
            )
            road = rotation(y=-0.10, x=0.18)
            for spin in (0.0, 1.4, 3.6):
                base = wheels(replace(pose, wheel_spin=spin))
                packed = base.copy()
                pack_flex(packed, ((0.9, -0.8),) * 4)
                before = capture(colour, colour_vao, base[0], 7)
                after = capture(colour, colour_vao, packed[0], 7)
                np.testing.assert_allclose(
                    after[:, :4], capture(depth, depth_vao, packed[0], 4), atol=1e-6
                )
                delta = (after[:, :3] - before[:, :3]) @ road[:3, :3]
                np.testing.assert_allclose(delta[:, 2], 0, atol=1e-5)
                self.assertGreater(delta[:, 1].max(), 0.01)
                self.assertLess(delta[:, 0].min(), -0.004)
                radial = np.linalg.norm(coords[:, (0, 2)], axis=1)
                np.testing.assert_array_equal(
                    after[radial < 0.17], before[radial < 0.17]
                )
                self.assertGreater(np.abs(after[:, 4:] - before[:, 4:]).max(), 0.015)


if __name__ == "__main__":
    unittest.main()
