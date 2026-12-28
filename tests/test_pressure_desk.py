"""Pressure alerts, navigation, and the retained post-session readings."""

import unittest
from types import SimpleNamespace

import pygame as pg

from downforce import pressure_desk, rubber_desk
from downforce.pressure import HOT_PSI
from downforce.stint import WET, Stint
from tests import test_weekend


class PressureReadings(unittest.TestCase):
    def setUp(self):
        self.stint = Stint(1, 3, (17.5, 18.5, 17, 16.5))
        self.gp = SimpleNamespace(
            stints=[self.stint],
            cars=[SimpleNamespace(puncture=None)],
            reliability="normal",
        )
        self.p = self.stint.pressure

    def test_warm_up_target_and_hazard_are_distinct(self):
        self.assertEqual(pressure_desk.summary(self.gp, 0)[0], "WARMING")
        self.p.air[:] = [75] * 4
        self.p.carcass[:] = [90] * 4
        self.p.psi[:] = HOT_PSI
        self.assertEqual(pressure_desk.summary(self.gp, 0)[0], "ON TARGET")
        self.p.psi[3] += 3
        self.assertIn("Lower RR", pressure_desk.summary(self.gp, 0)[2])
        self.p.psi[2] = 20
        self.p.psi[3] = HOT_PSI[3]
        self.assertIn("Raise RL", pressure_desk.summary(self.gp, 0)[2])
        self.p.psi[0] = 13
        self.assertEqual(pressure_desk.summary(self.gp, 0)[0], "FL LOW PSI")
        self.p.psi[0] = 31
        self.assertEqual(pressure_desk.summary(self.gp, 0)[0], "FL HIGH PSI")

    def test_wet_tyres_use_the_current_target(self):
        self.stint.service(WET, 3, 1)
        p = self.stint.pressure
        p.air[:] = [49] * 4
        p.carcass[:] = [58] * 4
        p.psi[:] = [p.target(k) for k in range(4)]
        self.assertLess(p.psi[0], HOT_PSI[0] - 2)
        self.assertEqual(pressure_desk.summary(self.gp, 0)[0], "ON TARGET")

    def test_leak_outranks_casing_and_a_puncture_outranks_a_leak(self):
        self.stint.rubber.risk[0] = 0.85
        self.p.leak[3] = 0.15
        self.p.leak[2] = 0.22
        self.assertEqual(rubber_desk.issue(self.gp, 0, 3)[:2], ("RR", "AIR LEAK"))
        self.assertIn("RL air leak", rubber_desk.advice(self.gp, 0))
        label, _, note = pressure_desk.summary(self.gp, 0)
        self.assertEqual(label, "RL AIR LEAK")
        self.assertIn("0.22 PSI/s", note)
        self.assertIn("Box", note)
        self.assertNotIn("Box", pressure_desk.summary(self.gp, 0, review=True)[2])
        self.gp.cars[0].puncture = "FR"
        self.assertEqual(pressure_desk.summary(self.gp, 0)[0], "FR FLAT")
        self.assertIn("FR puncture", rubber_desk.advice(self.gp, 0))


class PressurePanel(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_race_pressure_preserves_controls_and_selection(self):
        a, d = self.app, self.d
        a.want_3d = False
        self.click("sky-dry")
        self.click("lights")
        a.update(4, {})
        a.key(pg.K_1)
        self.click("tread-pressure")
        self.assertTrue(d.pressure)
        self.assertEqual(d.tread, 0)
        a.key(pg.K_8)
        self.assertEqual(d.tread, 1)
        self.click("tread-pressure")
        self.assertFalse(d.pressure)
        self.assertFalse(d.condition)
        self.assertEqual(d.tread, 1)
        a.key(pg.K_u)
        self.assertTrue(d.condition)
        a.key(pg.K_o)
        self.assertFalse(d.condition)
        self.assertTrue(d.pressure)
        self.click("freeze")
        before = d.gp.stints[1].pressure.to_dict()
        self.click("tread-compare")
        self.click("box-1")
        self.click("discard")
        self.assertTrue(d.pressure)
        self.assertEqual(d.tread, 2)
        a.update(0.25, {})
        self.assertEqual(before, d.gp.stints[1].pressure.to_dict())
        self.click("freeze")
        a.update(0.25, {})
        self.assertNotEqual(before, d.gp.stints[1].pressure.to_dict())
        a.key(pg.K_ESCAPE)
        self.assertIsNone(d.tread)
        a.key(pg.K_y)
        self.assertFalse(d.pressure)

    def test_practice_and_final_readings(self):
        a, d = self.app, self.d
        a.want_3d = False
        self.click("practice")
        self.click("laps-1")
        self.click("launch")
        self.click("tread-pressure")
        self.click("rate-16")
        self.assertTrue(d.pressure)
        a.update(9, {})
        self.assertEqual(d.phase, "times")
        a.key(pg.K_o)
        self.assertTrue(d.pressure)
        self.assertEqual(d.tread, 2)
        self.click("tread-0")
        self.assertGreater(d.tyre_run.stints[0].pressure.carcass[0], 40)
        self.click("tread-condition")
        self.assertFalse(d.pressure)
        self.click("tread-pressure")
        self.click("tread-close")
        self.assertIsNone(d.tread)
        self.click("qualify")
        self.click("launch")
        a.key(pg.K_o)
        self.assertTrue(d.pressure)
        self.click("tread-compare")
        self.click("tread-close")
