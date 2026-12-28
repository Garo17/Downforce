"""The surface finish shares the original triangle stream and wall artwork."""

import os
import unittest

import numpy as np

from downforce.adelaide_scenery import _pit_divider
from downforce.goldstone import CAP, CONCRETE, KERB, _Mesh


def slab_coordinates(vertices):
    code = vertices[:, 9] * float(2**28) - 16
    return np.column_stack(((code // 8 - 512) / 2, code % 2, code % 8 // 2))


class TrackMaterialTests(unittest.TestCase):
    def test_kerb_station_and_profile_preserve_the_original_mesh(self):
        mesh = _Mesh()
        mesh.quad((1934, 0, 0), (1936, 0, 0), (1936, 1, .1), (1934, 1, .1), 0xFFBC1E)
        original = mesh.vertices()
        mesh.slab(KERB, 1934, 1936, 0, .34)
        painted = mesh.vertices()
        np.testing.assert_array_equal(original[:, :9], painted[:, :9])
        np.testing.assert_allclose(slab_coordinates(painted), [
            (1934, 0, KERB), (1936, 0, KERB), (1936, .34, KERB),
            (1934, 0, KERB), (1936, .34, KERB), (1934, .34, KERB),
        ], atol=.002)

    def test_pit_print_is_upright_and_continuous_through_station_zero(self):
        mesh = _Mesh()
        road = np.column_stack((np.arange(-212, 49), np.zeros(261)))
        road = np.roll(road, -212, axis=0)
        _pit_divider(mesh, road, np.tile((0., 1.), (len(road), 1)))
        vertices = mesh.vertices()
        for index, layer, *_ in mesh.posters:
            front = vertices[index * 3:index * 3 + 6]
            np.testing.assert_array_equal(front[:, 8], -1 - layer)
            np.testing.assert_array_equal(front[:, 7], 1 - front[:, 2])
            u, v, kind = slab_coordinates(front).T
            np.testing.assert_array_equal(u, front[:, 0])
            np.testing.assert_array_equal(v, front[:, 2])
            np.testing.assert_array_equal(kind, CONCRETE)
            top = vertices[index * 3 + 12:index * 3 + 18]
            np.testing.assert_array_equal(slab_coordinates(top)[:, 2], CAP)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_mirror_pass_keeps_joints_local_and_untagged_faces_untouched(self):
        from downforce.renderer3d import _GPU

        gpu = _GPU(None, bytearray(4))
        self.addCleanup(gpu.close)
        noise = np.random.default_rng(1967).integers(256, size=(256, 256), dtype="u1")
        field = gpu._keep(gpu.ctx.texture(noise.shape, 1, noise))
        field.build_mipmaps()
        field.use(8)
        program = gpu.main
        program["turbulence"].value = 8
        program["surface"].value = 3
        program["camera"].write(gpu.identity)
        program["model"].write(gpu.identity)
        program["plane"].value = (0, 0, 0, 1)
        target = gpu._keep(gpu.ctx.simple_framebuffer((512, 128)))
        target.use()

        def render(kind=None):
            mesh = _Mesh()
            mesh.quad((-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0), 0xDDDACC)
            if kind is not None:
                mesh.slab(kind, -2, 2)
            target.clear()
            gpu._mesh(mesh.vertices())[0].render()
            self.assertEqual(gpu.ctx.error, "GL_NO_ERROR")
            return np.frombuffer(target.read(), "u1").reshape(128, 512, 3)[:, :, 0]

        original = render()
        concrete = render(CONCRETE)
        kerb = render(KERB)
        self.assertEqual(np.ptp(original), 0)
        self.assertLess(concrete[:12].mean(), concrete[55:90].mean() - 15)
        self.assertLess(concrete[:, 255:257].mean(), concrete[:, 270:300].mean() - 30)
        self.assertGreater(np.std(kerb), 9)
        np.testing.assert_array_equal(concrete, render(CONCRETE))
        np.testing.assert_array_equal(original, render())
