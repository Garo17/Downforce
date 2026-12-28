"""Two independent setup sheets, roller traces and the fitted pit-wall readout."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import brake_board
from downforce.brake_desk import LEFT, RIGHT, ROWS, BrakeDesk, _trace
from downforce.brake_setup import FIELDS, LIMITS, BrakeSetup
from downforce.draw import text
from tests import test_weekend


class BrakeControls(unittest.TestCase):
    def test_arrows_traverse_each_scale_in_legal_steps(self):
        page = BrakeDesk("garage", None)
        for field in FIELDS:
            low, high, step = LIMITS[field]
            for _ in range(30):
                page.select(page.key(pg.K_LEFT))
            for value in range(low, high + 1, step):
                self.assertEqual(getattr(page.current, field), value)
                page.select(page.key(pg.K_RIGHT))
            self.assertEqual(getattr(page.current, field), high)
            page.key(pg.K_DOWN)
        self.assertEqual(page.row, 0)
        self.assertEqual(page.pair, (BrakeSetup(72, 120, 5, 5), BrakeSetup()))
        page.select(page.key(pg.K_r))
        self.assertIsNone(page.pair)

    def test_scaled_drag_clamps_and_releases_on_focus_or_car_change(self):
        page = BrakeDesk("garage", None)

        def scaled(pos):
            return pos[0] * 2, pos[1] * 2

        def press(row):
            down = pg.event.Event(
                pg.MOUSEBUTTONDOWN, pos=(LEFT / 2, ROWS[row] / 2), button=1
            )
            self.assertTrue(page.adjust(down, scaled))

        motion = pg.event.Event(pg.MOUSEMOTION, pos=(RIGHT, 0))
        press(1)
        self.assertEqual(page.current.pressure, 70)
        mid = pg.event.Event(pg.MOUSEMOTION, pos=((LEFT + RIGHT) / 4, 0))
        self.assertTrue(page.adjust(mid, scaled))
        self.assertEqual(page.current.pressure, 95)
        page.adjust(motion, scaled)
        self.assertEqual(page.current.pressure, 120)
        for event in (pg.WINDOWFOCUSLOST, pg.MOUSEBUTTONUP):
            press(3)
            page.adjust(pg.event.Event(event, button=1), scaled)
            self.assertFalse(page.adjust(motion, scaled))
            self.assertEqual(page.current.rear, 1)
        press(2)
        page.select(page.key(pg.K_8))
        self.assertFalse(page.adjust(motion, scaled))
        self.assertEqual(page.current, BrakeSetup())

    def test_presets_copy_reset_and_per_car_practice_recall(self):
        initial = (BrakeSetup(55), BrakeSetup(65))
        best = [None, BrakeSetup(63, 90, 4, 3)]
        page = BrakeDesk("gp", initial, recall=best)
        self.assertIsNone(page.key(pg.K_b))
        self.assertNotIn("best", [cmd for cmd, *_ in page.buttons()])
        page.select("best")
        self.assertEqual(page.pair, initial)
        choices = set()
        for key in (pg.K_1, pg.K_2, pg.K_3):
            page.select(page.key(key))
            choices.add(page.current)
            self.assertEqual(page.pair[1], initial[1])
        self.assertEqual(len(choices), 3)
        page.select(page.key(pg.K_c))
        self.assertEqual(page.pair, (page.current, page.current))
        page.select(page.key(pg.K_8))
        page.select(page.key(pg.K_b))
        self.assertEqual(page.current, best[1])
        page.select(page.key(pg.K_r))
        page.select(page.key(pg.K_7))
        self.assertIn(page.current, choices)
        self.assertEqual(page.key(pg.K_ESCAPE), "brake-back")
        self.assertEqual(page.key(pg.K_KP_ENTER), "brake-fit")
        self.assertEqual(initial, (BrakeSetup(55), BrakeSetup(65)))
        self.assertEqual(best, [None, BrakeSetup(63, 90, 4, 3)])

    def test_bench_responds_to_material_bias_pressure_and_each_duct(self):
        front, rear = _trace("Iron", BrakeSetup())
        self.assertEqual(front[0], 20)
        self.assertGreater(front[20], front[100])
        self.assertGreater(max(front), max(rear))
        f, r = _trace("Iron", BrakeSetup(front=5))
        self.assertLess(max(f), max(front))
        self.assertEqual(r, rear)
        f, r = _trace("Iron", BrakeSetup(rear=1))
        self.assertEqual(f, front)
        self.assertGreater(max(r), max(rear))
        f, r = _trace("Iron", BrakeSetup(bias=48))
        self.assertLess(max(f), max(front))
        self.assertGreater(max(r), max(rear))
        f, r = _trace("Iron", BrakeSetup(pressure=70))
        self.assertLess(max(f), max(front))
        self.assertLess(max(r), max(rear))
        self.assertNotEqual(_trace("Carbon", BrakeSetup()), (front, rear))


class BrakeWeekend(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_practice_sheet_cancel_fit_and_live_report(self):
        a = self.app
        a.want_3d = False
        self.click("practice")
        a.key(pg.K_F2)
        self.click("step-0-down")
        self.click("brake-back")
        self.assertIsNone(self.d.brake_setup)
        self.click("brake-setup")
        self.click("step-1-down")
        self.click("step-2-up")
        self.click("pick-1")
        self.click("step-0-up")
        self.click("step-3-down")
        self.click("brake-fit")
        pair = (BrakeSetup(60, 95, 4, 3), BrakeSetup(61, 100, 3, 2))
        self.assertEqual(self.d.brake_setup, pair)
        self.click("launch")
        run = self.w.run
        self.assertEqual(tuple(c.brakes.setup for c in run.cars[:2]), pair)
        readings = [c.brakes.to_dict() for c in run.cars]
        with patch.object(brake_board, "text", wraps=text) as spy:
            a.key(pg.K_F2)
            a.draw()
        self.assertEqual(self.d.menu, "brakes")
        self.assertEqual([c.brakes.to_dict() for c in run.cars], readings)
        for i, spec in enumerate(pair):
            labels = [c.args[1] for c in spy.call_args_list if c.args[2] // 640 == i]
            self.assertIn(f"BIAS  {spec.bias}% FRONT", labels)
            self.assertIn(f"{spec.pressure} BAR", labels)
            self.assertIn(f"DUCTS  F{spec.front}  R{spec.rear}", labels)
