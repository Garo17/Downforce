"""V8 exhaust pulse and low tyre haze, sampled on the release clock."""

import os
import unittest
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.pit_approach import SPIN_TIME, distance, lane_pose
from downforce.pit_effects import Effects, effects
from downforce.scene3d import Pose


def launch(seconds):
    car = lane_pose(Pose.sample(0, Car1989(0, 0, 0)), distance(seconds), seconds)
    return list(effects(car, seconds))


class DepartureEffectsTests(unittest.TestCase):
    def test_smoke_birth_positions_follow_tyre_travel_then_stay_on_the_apron(self):
        start, grip, after = (launch(t) for t in (0.1, SPIN_TIME, SPIN_TIME + 0.27))
        for i in (2, 3):
            smoke = start[i].model
            run, duration = smoke[3, 2:]
            self.assertAlmostEqual(duration, SPIN_TIME)
            for u in np.linspace(0, 1, 12):
                self.assertAlmostEqual(run * u**2, distance(SPIN_TIME * u), delta=0.001)
            for frame in (grip, after):
                np.testing.assert_array_equal(smoke[3, 1:], frame[i].model[3, 1:])
        self.assertEqual([p.key for p in launch(SPIN_TIME + 0.8)], [("heat",)] * 2)


@unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
class DeparturePixelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from downforce.renderer3d import _GPU

        cls.gpu = _GPU(None, bytearray(16), 1)
        cls.addClassCleanup(cls.gpu.close)
        cls.fx = Effects(cls.gpu)
        cls.fb = cls.gpu._keep(cls.gpu.ctx.simple_framebuffer((600, 400)))
        # A uniform scene texture against a dark target isolates the area
        # sampled by the heat refraction pass from the underlying scenery.
        cls.scene = cls.gpu._keep(cls.gpu.ctx.texture((600, 400), 3, bytes([150]) * 720000))
        cls.scene.use(0)
        cls.fb.use()

    def frame(self, seconds, effect, depth=1):
        self.fb.clear(0, 0, 0, depth=depth)
        # Overhead at 100 pixels per metre. Centre heat shots on the pipes,
        # while smoke shots stay fixed over the pit stall.
        x = distance(seconds) - 2.6 if effect == "heat" else -1.03
        matrix = np.array(((1 / 3, 0, 0, -x / 3), (0, 0.5, 0, 0), (0, 0, -0.1, 0), (0, 0, 0, 1)))
        view = SimpleNamespace(matrix=matrix, eye=(0, 0, 1))
        self.fx.draw(view, [p for p in launch(seconds) if p.key == (effect,)])
        self.assertTrue(self.fb.depth_mask)
        self.assertEqual(self.gpu.ctx.error, "GL_NO_ERROR")
        return np.frombuffer(self.fb.read(components=3), "u1").reshape(400, 600, 3)[:, :, 0]

    def test_smoke_blooms_at_both_contacts_and_dissipates_behind_the_car(self):
        plume = self.frame(0.45, "smoke")
        for half in (plume[:200], plume[200:]):
            self.assertGreater(np.count_nonzero(half), 100)
            self.assertLess(half.max(), 210)
        self.assertFalse(plume[180:220].any())
        self.assertGreater(plume.sum(), 3 * self.frame(0.12, "smoke").sum())
        self.assertLess(self.frame(1.15, "smoke").sum(), 0.1 * plume.sum())
        np.testing.assert_array_equal(self.frame(0.45, "smoke"), plume)

    def test_exhaust_blast_spreads_from_pipes_then_fades(self):
        pulse = self.frame(0.23, "heat")
        self.assertGreater(pulse.sum(), 2 * self.frame(0.07, "heat").sum())
        self.assertGreater(pulse.sum(), self.frame(0.91, "heat").sum())
        self.assertFalse(self.frame(0.23, "heat", depth=0).any())
