"""DF-89 exterior lighting, using the real inspection and moving shadow passes."""

import os
import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_mesh import _Mesh
from downforce.cockpit_lighting import light_camera
from downforce.damage3d import parts
from downforce.grime import Grime
from downforce.renderer3d import _GPU
from downforce.scene3d import Pose
from downforce.storm import Conditions
from downforce.tyre_1989 import FRESH, Tyre
from downforce.vehicle import Car
from downforce.visor import Visor


class ExteriorLightingTests(unittest.TestCase):
    def test_shadow_volume_follows_the_car_at_circuit_coordinates(self):
        for sun in ((-1.45, -0.1, 0.5), (0.03, 0.02, 0.95), (0.65, 0.32, 0.87)):
            a = np.array((2780.0, 4215.0, 6.0))
            b = a + (21.3, -17.2, 2.8)
            light = light_camera(sun, a, 8.0)
            np.testing.assert_allclose(light @ (*a, 1), (0, 0, 0, 1), atol=0.0001)
            for offset in ((2.42, 0.92, -0.4), (-2.0, -0.7, 0.5)):
                np.testing.assert_allclose(
                    light @ (*(a + offset), 1),
                    light_camera(sun, b, 8.0) @ (*(b + offset), 1),
                    atol=0.00015,
                )
            np.testing.assert_allclose((light @ (*sun, 0))[:2], 0.0, atol=1e-6)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_sun_and_steering_move_shadows_and_restore_the_previous_frame(self):
        w, h = 864, 510
        pixels = bytearray(w * h * 4)
        gpu = _GPU(None, pixels)
        self.addCleanup(gpu.close)
        floor = _Mesh()
        floor.box((0.0, 0.0, -0.05), (20.0, 20.0, 0.1), 0xAAAAAA, 0.05)
        ground = gpu._mesh(floor.finish())

        def stage(view, paint):
            yield ground, np.eye(4)
            for car in view.poses:
                yield from parts(gpu, car, paint)

        gpu.pit_box = SimpleNamespace(parts=stage)
        # Top-down view. The floor either side of the tyres is never
        # covered by bodywork, so only cast shadows can change there.
        view = SimpleNamespace(
            inspection=True,
            mode=0,
            origin=(0.0, 0.0),
            altitude=0.0,
            eye=(0.0, 0.0, 1.0),
            size=(w, h),
            matrix=np.diag((0.32, 0.54, -0.12, 1.0)),
        )
        pose = Pose.sample(2, Car1989(0, 0, 0, number=9))
        classic = Pose.sample(0, Car(0, 0, 0))

        def draw(car, side=1, teammate=None):
            view.poses = (car,) if teammate is None else (car, teammate)
            gpu.draw(view, None, 0, Conditions(0, sun=(0.16, 1.3 * side, 1.0)))
            self.assertEqual(gpu.ctx.error, "GL_NO_ERROR")
            return np.frombuffer(pixels, "u1").reshape(h, w, 4)[:, :, :3].astype("i2")

        original = draw(classic)
        self.assertIsNone(gpu.car_atlas)
        first = draw(pose)
        atlas = gpu.car_atlas
        other = draw(pose, -1)
        for strip in (np.s_[8:95], np.s_[415:502]):
            self.assertGreater(np.count_nonzero(abs(first[strip] - other[strip]) > 12), 400)
        turned = draw(replace(pose, steering=0.32))
        self.assertGreater(np.count_nonzero(abs(turned[:95] - first[:95]) > 8), 50)
        # The two front wheels share a mesh. Age only the front left, then
        # rotate an isolated flat spot from the road into this overhead view.
        used = Tyre((0.2, 0.6, 0.95), (0.1, 0.3, 0.6), (0, 0.1, 0.2))
        scrubbed = draw(replace(pose, tyres=(used, *FRESH[1:])))
        change = np.any(abs(scrubbed - first) > 5, axis=2)
        self.assertGreater(change.sum(), 300)
        self.assertFalse(change[h // 2 :].any() or change[:, : w // 2].any())
        locked = replace(pose, tyres=(Tyre(spot=1.0), *FRESH[1:]))
        np.testing.assert_array_equal(draw(locked), first)
        top = draw(replace(locked, wheel_spin=np.pi))
        self.assertGreater(np.count_nonzero(abs(top - draw(replace(pose, wheel_spin=np.pi))) > 10), 150)
        np.testing.assert_array_equal(draw(pose), first)
        worn = replace(pose, grime=Grime(0.7, 0.5, 0.8, 0.9))
        dirty = draw(worn)
        fresh = draw(replace(worn, grime=worn.grime._replace(wheels=0.0)))
        self.assertGreater(np.count_nonzero(abs(dirty - fresh) > 6), 500)
        self.assertGreater(np.count_nonzero(abs(fresh - first) > 8), 2000)
        np.testing.assert_array_equal(first[:95], dirty[:95])
        np.testing.assert_array_equal(dirty, draw(worn))
        draw(replace(pose, front=1, wet=True, puncture="RL", brake_glow=(0.8,) * 4))
        np.testing.assert_array_equal(first, draw(pose))
        np.testing.assert_array_equal(original, draw(classic))
        self.assertIs(gpu.car_atlas, atlas)

        # Teammates share wheel meshes. Marking one must leave the entire
        # other car unchanged, whichever assembly the GPU draws first.
        view.matrix = np.diag((0.30, 0.35, -0.12, 1.0))
        a, b = replace(pose, y=-1.35), replace(pose, number=10, y=1.35)
        pair = draw(a, teammate=b)
        one = draw(replace(a, grime=worn.grime), teammate=b)
        two = draw(a, teammate=replace(b, grime=worn.grime))
        changed_a = np.any(abs(pair - one) > 6, axis=2)
        changed_b = np.any(abs(pair - two) > 6, axis=2)
        self.assertGreater(min(changed_a.sum(), changed_b.sum()), 2000)
        self.assertFalse(np.any(changed_a & changed_b))

        # Look directly into the shield from the front. Check both the
        # smoked eye port and SIGMA's separate transparent, moving helmet.
        view.eye = (1, 0, 0)
        view.matrix = np.array(
            ((0, 2.1, 0, 0), (0, 0, -3.4, 2.4), (-0.14, 0, 0, 0), (0, 0, 0, 1))
        )
        for n in (7, 9):
            driver = replace(Pose.sample(n - 7, Car1989(0, 0, 0, number=n)), sigma_helmet=n == 7)
            clean = draw(driver)
            marked = draw(replace(driver, visor=Visor(1, 1)))
            pulling = draw(replace(driver, visor=Visor(1, 1, 0.54)))
            self.assertGreater(np.count_nonzero(abs(marked - clean) > 10), 80)
            self.assertGreater(np.count_nonzero(abs(pulling - marked) > 12), 3000)
            # A second blend of clear glazing can round one colour level differently.
            np.testing.assert_allclose(clean, draw(replace(driver, visor=Visor(layer=1))), atol=1)
