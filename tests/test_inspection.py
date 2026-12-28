"""The works garage is a read-only view of both fitted or proposed cars."""

import os
import pickle
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.aero_desk import AeroDesk
from downforce.career import Career
from downforce.draw import H, W, font
from downforce.inspection import ORBIT, STAGE, Bench, Inspection
from downforce.technology import standard


class InspectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        settings.start()
        cls.addClassCleanup(settings.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.dst = pg.display.set_mode((W, H))

    def test_historical_studies_and_input(self):
        page = Inspection()
        self.assertEqual(page.year, 1967)
        for stage in (1, 2, 3, 0):
            page.key(pg.K_w)
            view = pickle.loads(pickle.dumps(Bench(page)))
            a, b = view.poses
            self.assertEqual((a.number, b.number), (7, 8))
            self.assertEqual(a.wing, standard(stage))
            self.assertFalse(b.wing.fitted)
            self.assertLess(a.x, b.x)
            self.assertTrue(np.isfinite(view.matrix).all())
            self.assertEqual(page.year, (1967, 1968, 1968, 1969)[stage])
        page.key(pg.K_2)
        self.assertEqual([p.number for p in Bench(page).poses], [8])
        page.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=STAGE.center))
        page.event(pg.event.Event(pg.MOUSEMOTION, pos=(390, 150)))
        page.event(pg.event.Event(pg.MOUSEBUTTONUP, button=1))
        self.assertIsNone(page.drag)
        self.assertNotEqual((page.angle, page.tilt), ORBIT)
        page.event(pg.event.Event(pg.MOUSEWHEEL, y=2))
        self.assertGreater(page.zoom, 1)
        before = Bench(page).matrix.copy()
        page.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=3, pos=STAGE.center))
        page.event(pg.event.Event(pg.MOUSEMOTION, pos=(390, 150)))
        page.event(pg.event.Event(pg.MOUSEBUTTONUP, button=3))
        self.assertFalse(np.array_equal(before, Bench(page).matrix))
        page.key(pg.K_r)
        self.assertEqual(page.pan, (0, 0))
        self.assertEqual((page.angle, page.tilt), ORBIT)
        self.assertEqual(page.zoom, 1)
        self.assertTrue(page.key(pg.K_ESCAPE))
        self.assertTrue(page.key(pg.K_j))

    def test_career_design_and_wing_proposals(self):
        c = Career(1967, "Amber Works", 2)
        c.sign(0, 0, 30, 0, 3)
        page = Inspection(c)
        self.assertEqual((page.team, page.paint), ("Amber Works", 2))
        self.assertEqual(page.drivers, (c.market.drivers[0].entry.name, "Vacant seat"))
        self.assertEqual(Bench(page).design, c.designs[0])
        page.key(pg.K_w)
        self.assertEqual(page.pair, tuple(c.aero.wings[:2]))

        desk = AeroDesk(Path("circuits"))
        desk.car = 1
        desk.speed = 150
        page = Inspection(aero=desk)
        page.key(pg.K_w)
        self.assertEqual((page.selection, page.speed), (1, 150))
        self.assertEqual(page.pair, tuple(desk.pair))
        self.assertEqual(Bench(page).poses[0].wing, desk.pair[1])
        page.key(pg.K_3)
        self.assertEqual(desk.car, 1)

    @patch.dict(os.environ, DOWNFORCE_SOFTWARE="1")
    @patch("downforce.renderer3d.CircuitRenderer")
    def test_software_plan_without_device(self, renderer):
        page = Inspection()
        page.key(pg.K_w)
        page.draw(self.dst, (0, 0))
        self.assertIn("Software", page.error)
        renderer.assert_not_called()

    @patch.dict(os.environ, DOWNFORCE_SOFTWARE="0")
    @patch("downforce.renderer3d.CircuitRenderer")
    def test_static_view_is_cached_and_device_loss_opens_plan(self, renderer):
        page = Inspection()
        page.draw(self.dst, (0, 0))
        page.draw(self.dst, STAGE.center)
        device = renderer.return_value
        self.assertEqual(device.inspect.call_count, 1)
        device.inspect.side_effect = RuntimeError("device lost")
        page.key(pg.K_t)
        page.draw(self.dst, (0, 0))
        page.close()
        device.close.assert_called_once()
        self.assertIn("device lost", page.error)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    @patch.dict(os.environ, DOWNFORCE_SOFTWARE="0")
    def test_projected_edition_in_both_bays(self):
        page = Inspection()
        self.addCleanup(page.close)
        page.key(pg.K_3)
        frames = []
        for key in (pg.K_r, pg.K_w, pg.K_w, pg.K_w, pg.K_t):
            page.key(key)
            page.draw(self.dst, (0, 0))
            self.assertFalse(page.error, page.error)
            frames.append(pg.surfarray.array3d(page.image))
        for i in range(3):
            # The other side of the garage holds the unchanged control car.
            self.assertGreater(np.count_nonzero(frames[i] != frames[i + 1]), 500)
        self.assertGreater(np.count_nonzero(frames[-1] != frames[0]), 10000)
