"""Control ranges, two-car edits and the route from setup to the race."""

import unittest

import pygame as pg

from downforce.geometry import FIELDS, LIMITS
from downforce.geometry_desk import PRESETS, X0, X1
from downforce.ground_effect import FloorGrid
from downforce.suspension import factory
from downforce.suspension_desk import SuspensionDesk
from tests import test_suspension_desk as rates


class AlignmentControls(unittest.TestCase):
    def setUp(self):
        self.page = SuspensionDesk("garage", None, FloorGrid(1967, False))
        self.page.select("geometry")

    def test_range_and_increment_per_wheel(self):
        p = self.page
        for i, field in enumerate(FIELDS):
            low, high, step = LIMITS[field]
            self.assertEqual(p.alignment.row, i)
            for _ in range(80):
                p.select(p.key(pg.K_LEFT))
            self.assertEqual(getattr(p.current.geometry, field), low)
            p.select(p.key(pg.K_RIGHT))
            self.assertEqual(getattr(p.current.geometry, field), low + step)
            for _ in range(80):
                p.select(p.key(pg.K_RIGHT))
            self.assertEqual(getattr(p.current.geometry, field), high)
            p.select(p.key(pg.K_DOWN))
        self.assertIsNone(p.pair[1])
        p.select("stock")
        self.assertIsNone(p.pair)

    def test_preserve_explicit_rates_and_copy_angles_only(self):
        p = self.page
        p.select("mechanical")
        p.select("preset-1")
        p.select("geometry")
        p.select("alignment-2")
        p.select("stock")
        self.assertEqual(p.pair, (factory(p.floor), None))
        p.select("alignment-0")
        p.select("pick-1")
        p.select("mechanical")
        p.select("preset-2")
        firm = p.current
        p.select("geometry")
        p.select("pick-0")
        p.select("copy")
        p.select("pick-1")
        self.assertEqual(p.current.geometry, PRESETS[0][1])
        self.assertEqual(p.current.rear, firm.rear)
        p.select("angle-4-more")
        self.assertNotEqual(p.pair[0].geometry, p.pair[1].geometry)
        p.select("stock")
        self.assertEqual(p.current, firm)
        self.assertEqual(p.pair[0].geometry, PRESETS[0][1])

    def test_sweep_is_only_a_preview(self):
        p = self.page
        p.select(p.key(pg.K_SPACE))
        p.update(1.5)
        self.assertAlmostEqual(p.alignment.steer, 25)
        p.update(3)
        self.assertAlmostEqual(p.alignment.steer, -25)
        p.select(p.key(pg.K_z))
        self.assertFalse(p.alignment.sweep)
        self.assertEqual(p.alignment.steer, 0)
        self.assertIsNone(p.pair)


class GarageAlignment(unittest.TestCase):
    setUpClass = classmethod(rates.SuspensionAppTests.setUpClass.__func__)
    setUp = rates.SuspensionAppTests.setUp
    click = rates.SuspensionAppTests.click

    def test_cancel_drag_inspect_apply_and_drive(self):
        a = self.app
        self.click("geometry")
        self.click("alignment-1")
        a.key(pg.K_ESCAPE)
        self.assertIsNone(a.suspension)
        a.key(pg.K_l)
        p = a.suspension_desk
        a.key(pg.K_2)
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(X0, 350)))
        self.assertEqual(p.current.geometry.caster, 0)
        a.event(
            pg.event.Event(
                pg.MOUSEMOTION, pos=(X1, 350), rel=(X1 - X0, 0), buttons=(1, 0, 0)
            )
        )
        a.event(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=(X1, 350)))
        self.assertEqual(p.current.geometry.caster, 1200)
        a.key(pg.K_3)
        for _ in range(3):
            a.key(pg.K_d)
        self.click("inspect")
        self.assertEqual(a.inspection.steer, 15)
        self.assertEqual(a.inspection.suspension, p.pair)
        a.key(pg.K_z)
        self.assertEqual(a.inspection.steer, 0)
        a.key(pg.K_ESCAPE)
        a.key(pg.K_s)
        a.key(pg.K_1)
        self.assertEqual(p.current.geometry, PRESETS[2][1])
        a.key(pg.K_RETURN)
        self.assertEqual(a.suspension, p.pair)
        a.key(pg.K_SPACE)
        self.assertIsNotNone(a.session.car.alignment)
        a.session.reset()
        self.assertIsNotNone(a.session.car.alignment)
        a.action("garage")
        a.action("setup")
        a.action("race")
        self.assertIsNotNone(a.session.car.alignment)
        self.assertIsNone(a.session.rival.alignment)
        a.action("garage")

    def test_two_historic_entries_keep_their_own_angles(self):
        a = self.app
        a.key(pg.K_f)
        a.action("year-1982")
        a.key(pg.K_l)
        a.key(pg.K_1)
        a.key(pg.K_8)
        a.key(pg.K_3)
        a.key(pg.K_RETURN)
        a.action("year-1981")
        a.action("ride-0-2")
        a.key(pg.K_3)
        a.update(7, {})
        a.draw()
        cars = a.desk.gp.cars
        self.assertEqual(cars[0].suspension.setup.geometry, PRESETS[0][1])
        self.assertEqual(cars[1].suspension.setup.geometry, PRESETS[2][1])
        self.assertTrue(all(c.alignment is None for c in cars[2:]))
        a.action("garage")
