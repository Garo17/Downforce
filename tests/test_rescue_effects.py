"""Check the actual plume pixels, including turns of the extinguisher nozzle."""

import os
import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from downforce.rescue_effects import Effects, Plume


@unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
class PlumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from downforce.renderer3d import _GPU

        cls.gpu = _GPU(None, bytearray(16), 1)
        cls.addClassCleanup(cls.gpu.close)
        cls.fx = Effects(cls.gpu)
        cls.fb = cls.gpu._keep(cls.gpu.ctx.simple_framebuffer((400, 300)))
        cls.fb.use()
        # Orthographic side view, 50 pixels per metre. The engine is at
        # (200, 200) on screen and the end of the nozzle at (350, 175).
        matrix = np.array(
            ((0.25, 0, 0, 0), (0, 0, -1 / 3, 2 / 3), (0, -0.1, 0, 0), (0, 0, 0, 1))
        )
        cls.view = SimpleNamespace(matrix=matrix, eye=(0, 1, 0))
        cls.plume = Plume((0, 0, 1), (3, 0, 1.5), 1.0, 0.0, 3.5)

    def frame(self, plume, depth=1.0):
        self.fb.clear(0.5, 0.5, 0.5, depth=depth)
        self.fx.draw(self.view, (plume,))
        self.assertTrue(self.fb.depth_mask)
        self.assertEqual(self.gpu.ctx.error, "GL_NO_ERROR")
        return np.frombuffer(self.fb.read(components=3), "u1").reshape(300, 400, 3)

    def test_fire_is_animated_depth_tested_and_reproducible(self):
        first = self.frame(self.plume)
        self.assertGreater(first[150:200, 180:220, 0].max(), 220)
        self.assertLess(first[30:130, 155:255].mean(), 95)
        self.assertFalse(
            np.array_equal(first, self.frame(replace(self.plume, elapsed=4)))
        )
        np.testing.assert_array_equal(first, self.frame(self.plume))
        hidden = self.frame(self.plume, depth=0)
        np.testing.assert_array_equal(hidden, self.frame(replace(self.plume, heat=0)))

    def test_spray_follows_nozzle_even_after_the_fire_goes_out(self):
        right = replace(self.plume, heat=0, spray=1)
        left = replace(right, nozzle=(-3, 0, 1.5))
        for plume, x in ((right, 310), (left, 90)):
            frame = self.frame(plume)
            self.assertGreater(frame[155:200, x].max(), 200)
            self.assertGreater(frame[180:220, 180:220].mean(), 178)
            self.assertLess(frame[155:200, 400 - x].max(), 135)
        idle = replace(right, nozzle=None)
        np.testing.assert_array_equal(
            self.frame(idle), self.frame(replace(right, spray=0))
        )
