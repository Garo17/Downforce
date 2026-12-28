"""Registration of pit textures with painted stations and tyre contact paths."""

import os
import unittest

import numpy as np

from downforce import pit_surface
from downforce.adelaide_lane import BOXES
from downforce.car_mesh import _Mesh
from downforce.pit3d import _apron
from downforce.pit_approach import FAST_LANE, lane_y
from downforce.vehicle import Car


def sample(pixels, rect, s, y):
    left, top, width, height = rect
    return pixels[int((y - top) * pixels.shape[0] / height), int((s - left) * pixels.shape[1] / width)]


class PitSurfaceTests(unittest.TestCase):
    def test_traffic_paint_and_box_guides_are_separate(self):
        image = pit_surface.markings()
        self.assertLessEqual(max(image.shape), 8192)
        self.assertTrue(image.flags.c_contiguous)

        def paint(s, y):
            return sample(image, pit_surface.PIT, s, y)

        for box in BOXES:
            self.assertGreater(paint(box, 12.9)[0], 230)
            self.assertGreater(paint(box, 16.8)[0], 230)
            self.assertGreater(paint(box - 3, 15.5)[0], 230)
            self.assertFalse(paint(box, 15.5).any())
        self.assertGreater(paint(-195, 14.8)[1], 230)
        self.assertGreater(paint(0, 12)[1], 230)
        self.assertGreater(paint(-205, 12.75)[0], 230)
        self.assertGreater(paint(108, 6.2)[0], 230)
        self.assertFalse(paint(111, 6.2).any())
        # Keep both edges clean outside the pit map, including at the merge.
        self.assertFalse(image[[0, -1]].any())
        self.assertFalse(image[:, [0, -1]].any())

    def test_wear_follows_both_tyres_through_the_turn_and_release(self):
        image = pit_surface.service_wear()
        np.testing.assert_array_equal(image, pit_surface.service_wear())

        def wear(s, y):
            return sample(image, pit_surface.SERVICE, s, y)

        for s in (-92, -31, -20, 0, 15, 30, 85):
            for side in (-Car.HALF_TRACK, Car.HALF_TRACK):
                self.assertGreater(wear(s, lane_y(s) + side), 110)
                self.assertGreater(wear(s, FAST_LANE + side), 110)
        self.assertEqual(wear(0, 0), 0)
        self.assertEqual(wear(0, FAST_LANE), 0)
        self.assertLess(wear(0, Car.HALF_TRACK + 0.23), wear(0, Car.HALF_TRACK))

    def test_service_finishes_stay_on_the_floor_in_both_layouts(self):
        for extended, delivery in ((True, False), (False, False), (False, True)):
            vertices = _apron(0x115599, extended, delivery=delivery)
            floor = vertices[(vertices[:, 9] > 1) & (vertices[:, 9] < 1.5)]
            self.assertLess(floor[:, 2].max(), 0.01)
            expected = {pit_surface.PAINT}
            if extended:
                expected.update((pit_surface.CONCRETE, pit_surface.TARMAC))
            else:
                expected.add(pit_surface.COMPACT)
            self.assertEqual(set(floor[:, 9]), expected)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_standalone_service_material_is_stable_and_leaves_untagged_faces_flat(self):
        from downforce.renderer3d import _GPU

        gpu = _GPU(None, bytearray(4))
        self.addCleanup(gpu.close)
        gpu.noise.use(8)
        gpu.car_fb.use()
        gpu.car_fb.clear(depth=1)
        gpu.dynamic.use(1)
        gpu.dynamic.use(2)
        program = gpu.main
        for name in ("model", "camera", "sun_static", "sun_cars"):
            program[name].write(gpu.identity)
        program["direction"].value = program["to_eye"].value = (0, 0, 1)
        program["brightness"].value = 1
        program["surface"].value = 4
        target = gpu._keep(gpu.ctx.simple_framebuffer((256, 256)))
        target.use()

        def render(tag):
            mesh = _Mesh()
            mesh.face(0x939393, [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], tag)
            target.clear()
            gpu._mesh(mesh.finish())[0].render()
            self.assertEqual(gpu.ctx.error, "GL_NO_ERROR")
            return np.frombuffer(target.read(), "u1").reshape(256, 256, 3)[:, :, 0]

        self.assertEqual(np.ptp(render(.07)), 0)
        slab = render(pit_surface.COMPACT)
        self.assertGreater(slab.std(), 6)
        self.assertLess(slab[31:33].mean(), slab[60:72].mean() - 20)
        np.testing.assert_array_equal(slab, render(pit_surface.COMPACT))
