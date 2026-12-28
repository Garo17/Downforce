"""Exercise the live and timed pit walls without an OpenGL device."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import brake_board
from downforce.brakes import Brakes
from downforce.draw import text
from downforce.grand_prix import GrandPrix
from tests import test_weekend


class BrakeBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_independent_wheels_materials_and_failure(self):
        gp = GrandPrix(self.practice, 3, 1967)
        a = gp.cars[0].brakes = Brakes("Steel")
        a.temperature[:] = [120, 201, 661, 831]
        a.rim[:] = [61, 62, 63, 64]
        a.pad_wear[2] = 0.38
        a.disc_wear[3] = 0.46
        a.refresh()
        b = gp.cars[1].brakes = Brakes("Carbon")
        b.crack[1] = 1
        b.refresh()
        before = a.to_dict(), b.to_dict()
        with patch.object(brake_board, "text", wraps=text) as spy:
            sheet = brake_board.report(gp, "GOLDSTONE")
        self.assertEqual(sheet.get_size(), (1280, 768))
        self.assertEqual(before, (a.to_dict(), b.to_dict()))
        labels = [call.args[1] for call in spy.call_args_list]
        for label in (
            "STEEL DISCS",
            "CARBON DISCS",
            "FAILURE",
            "FAILED",
            "38%",
            "46%",
            "10%",
        ):
            self.assertIn(label, labels)
        self.assertIn("DISC RANGE  125–630°C", labels)
        self.assertIn("CRACK RISK ABOVE 1040°C", labels)
        # Both temperature rows and status must line up beneath their own wheel codes.
        for corner, disc, rim, status in (
            ("FL", "120°C", "61°C", "COLD"),
            ("FR", "201°C", "62°C", "IN RANGE"),
            ("RL", "661°C", "63°C", "FADING"),
            ("RR", "831°C", "64°C", "CRITICAL"),
        ):
            column = spy.call_args_list[labels.index(corner)].args[2]
            values = [
                call.args[1] for call in spy.call_args_list if call.args[2] == column
            ]
            for value in (disc, rim, status):
                self.assertIn(value, values)

    def test_disabled_failures_and_missing_readings(self):
        gp = GrandPrix(self.practice, 3, 1967, reliability="off")
        gp.cars[0].brakes = Brakes("Iron", 720)
        gp.cars[1].brakes = None
        with patch.object(brake_board, "text", wraps=text) as spy:
            brake_board.report(gp, "GOLDSTONE")
        labels = [call.args[1] for call in spy.call_args_list]
        self.assertIn("NO BRAKE READINGS", labels)
        self.assertIn("BRAKE FAILURES OFF", labels)
        self.assertEqual(labels.count("FADING"), 4)
        self.assertNotIn("CRITICAL", labels)

    def test_race_report_switches_and_preserves_manual_pause(self):
        self.click("lights")
        self.app.update(5, {})
        gp = self.d.gp
        before = gp.steps, gp.cars[0].brakes.to_dict()
        self.click("brakes")
        self.assertEqual(self.d.menu, "brakes")
        self.app.draw()
        self.app.update(4, {})
        self.app.key(pg.K_k)
        self.assertEqual(self.d.menu, "climate")
        self.app.key(pg.K_F2)
        self.assertEqual(self.d.menu, "brakes")
        self.app.update(2, {})
        self.app.key(pg.K_F2)
        self.assertFalse(self.d.menu)
        self.assertEqual(before, (gp.steps, gp.cars[0].brakes.to_dict()))
        self.app.update(0.1, {})
        self.assertGreater(gp.steps, before[0])
        self.app.key(pg.K_SPACE)
        self.app.key(pg.K_F2)
        self.click("menu")
        self.assertTrue(self.d.paused)
        self.assertFalse(self.d.menu)

    def test_timed_reports_pause_and_block_race_only_shortcuts(self):
        for qualifying in (False, True):
            self.w.briefing(qualifying)
            self.w.start()
            run = self.w.run
            self.app.update(0.25, {})
            before = run.elapsed
            self.click("brakes")
            self.assertEqual(self.d.menu, "brakes")
            self.assertEqual([row[0] for row in self.app.buttons()], ["menu"])
            for key in (pg.K_g, pg.K_t, pg.K_k, pg.K_b, pg.K_n):
                self.assertIsNone(self.d.key(key))
            self.app.draw()
            self.app.update(10, {})
            self.app.key(pg.K_ESCAPE)
            self.assertFalse(self.d.menu)
            self.assertEqual(run.elapsed, before)
            self.app.key(pg.K_F2)
            self.assertEqual(self.d.menu, "brakes")
            self.app.key(pg.K_F2)
            self.app.update(0.1, {})
            self.assertGreater(run.elapsed, before)
