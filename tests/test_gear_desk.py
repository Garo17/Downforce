"""Gearbox controls, shift points and the reference-car plots."""

import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce import gear_desk
from downforce.draw import H, W, font, text
from downforce.gear_desk import LEFT, PLOT, RIGHT, GearDesk, _curves, _rows
from downforce.gear_setup import (
    FINAL_MAX,
    FINAL_MIN,
    PADDLE_YEAR,
    SIX_YEAR,
    GearSetup,
    factory,
    preset,
    preview,
    ratio_bounds,
)
from downforce.track import Track
from downforce.vehicle import Car


def _scaled(pos):
    return pos[0] * 2, pos[1] * 2


def _press(page, x, y):
    event = pg.event.Event(pg.MOUSEBUTTONDOWN, pos=(x / 2, y / 2), button=1)
    return page.adjust(event, _scaled)


def _move(page, x):
    event = pg.event.Event(pg.MOUSEMOTION, pos=(x / 2, 0))
    return page.adjust(event, _scaled)


class GearControls(unittest.TestCase):
    def test_keyboard_traverses_all_gears_final_and_differential(self):
        page = GearDesk("garage", None)
        for i in range(page.count + 4):
            self.assertEqual(page.row, i)
            page.select(page.key(pg.K_RIGHT))
            page.key(pg.K_DOWN)
        self.assertEqual(page.row, 0)
        edited = GearSetup((380, 269, 205, 165, 135), 331, 35, 20, 50)
        self.assertEqual(page.pair, (edited, GearSetup()))
        for _ in range(9):
            page.key(pg.K_UP)
            page.select(page.key(pg.K_LEFT))
        self.assertIsNone(page.pair)
        self.assertEqual(page.key(pg.K_ESCAPE), "gear-back")
        self.assertEqual(page.key(pg.K_RETURN), "gear-fit")
        self.assertEqual(page.key(pg.K_KP_ENTER), "gear-fit")

    def test_ratios_stop_at_neighbouring_gears_and_drag_releases(self):
        page = GearDesk("garage", None)
        for i, y in enumerate(_rows(5)[:5]):
            low, high = ratio_bounds(page.current, i)
            self.assertTrue(_press(page, LEFT, y))
            self.assertEqual(page.current.ratios[i], low)
            self.assertTrue(_move(page, RIGHT + 500))
            self.assertEqual(page.current.ratios[i], high)
            page.adjust(pg.event.Event(pg.MOUSEBUTTONUP, button=1), _scaled)
            self.assertFalse(_move(page, LEFT))
        for i, (field, low, high) in enumerate(
            (
                ("final", FINAL_MIN, FINAL_MAX),
                ("power", 0, 100),
                ("coast", 0, 100),
                ("preload", 0, 200),
            )
        ):
            self.assertTrue(_press(page, LEFT, _rows(5)[5 + i]))
            self.assertEqual(getattr(page.current, field), low)
            self.assertTrue(_move(page, RIGHT))
            self.assertEqual(getattr(page.current, field), high)
            page.adjust(pg.event.Event(pg.WINDOWFOCUSLOST), _scaled)
            self.assertFalse(_move(page, LEFT))

    def test_shift_point_drag_lengthens_ratio_and_keeps_axis_until_release(self):
        page = GearDesk("gp", None)
        original = page.current
        x = page._points()[-1]
        self.assertTrue(_press(page, x, PLOT.top))
        self.assertEqual(page.row, 4)
        self.assertEqual(page.current, original)
        start = page._span()
        self.assertTrue(_move(page, x + 100))
        self.assertEqual(page._span(), start)
        self.assertLess(page.current.ratios[-1], original.ratios[-1])
        self.assertGreater(page.current.speeds[-1], original.speeds[-1])
        page.adjust(pg.event.Event(pg.MOUSEBUTTONUP, button=1), _scaled)
        self.assertGreater(page._span(), start)
        self.assertTrue(_press(page, page._points()[1], PLOT.top))
        self.assertTrue(_move(page, -200))
        self.assertEqual(page.current.ratios[1], ratio_bounds(original, 1)[1])
        page.select(page.key(pg.K_8))
        self.assertFalse(_move(page, RIGHT))
        self.assertEqual(page.current, original)

    def test_year_gates_counts_and_shift_type_and_preserves_other_settings(self):
        for year in (SIX_YEAR - 1, SIX_YEAR, PADDLE_YEAR - 1, PADDLE_YEAR):
            page = GearDesk("season", None, year=year)
            cmds = {cmd for cmd, *_ in page.buttons()}
            self.assertEqual("count-6" in cmds, year >= SIX_YEAR)
            self.assertEqual("paddles" in cmds, year >= PADDLE_YEAR)
            self.assertEqual(page.key(pg.K_p) is not None, year >= PADDLE_YEAR)
            self.assertIsNone(page.key(pg.K_1))
            page.select("paddles")
            page.select("step-5-up")
            page.select("step-8-up")
            page.select("count-6")
            self.assertEqual(page.count, 6 if year >= SIX_YEAR else 5)
            page.select(page.key(pg.K_g))
            self.assertEqual(page.count, 4)
            self.assertEqual(page.row, 7)
            self.assertEqual(
                page.current,
                replace(factory(4), final=331, preload=50, paddles=year >= PADDLE_YEAR),
            )
            page.select(page.key(pg.K_r))
            self.assertIsNone(page.pair)

    def test_circuit_choice_copy_and_independent_practice_recall(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        initial = (replace(factory(6), paddles=True), factory(4))
        best = [None, GearSetup(coast=65)]
        page = GearDesk("gp", initial, year=PADDLE_YEAR, track=track, recall=best)
        self.assertIsNone(page.key(pg.K_b))
        self.assertNotIn("best", [cmd for cmd, *_ in page.buttons()])
        page.select(page.key(pg.K_1))
        fitted = replace(preset(track, 6), paddles=True)
        self.assertEqual(page.pair, (fitted, factory(4)))
        page.select(page.key(pg.K_c))
        self.assertEqual(page.pair, (fitted, fitted))
        page.select(page.key(pg.K_TAB))
        page.select(page.key(pg.K_b))
        self.assertEqual(page.pair, (fitted, best[1]))
        page.select(page.key(pg.K_r))
        page.select(page.key(pg.K_7))
        self.assertEqual(page.pair, (fitted, GearSetup()))
        self.assertEqual(initial, (replace(factory(6), paddles=True), factory(4)))
        self.assertEqual(best, [None, GearSetup(coast=65)])

    def test_curves_match_the_reference_car_and_draw_the_redline_drops(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
            self.addCleanup(font.cache_clear)
        dst = pg.Surface((W, H))
        page = GearDesk("garage", None, year=PADDLE_YEAR)
        for count in (4, 5, 6):
            page.select(f"count-{count}")
            setup = page.current
            curves = _curves(setup)
            self.assertEqual(len(curves), count)
            for i, curve in enumerate(curves):
                self.assertEqual(curve[0], preview(setup, i, Car.IDLE_RPM))
                self.assertEqual(curve[-1], preview(setup, i, Car.REDLINE_RPM))
            with patch.object(gear_desk, "text", wraps=text) as spy:
                self.assertTrue(page.draw(dst, (page._points()[0], PLOT.top)))
            labels = [call.args[1] for call in spy.call_args_list]
            for speed in setup.speeds:
                self.assertIn(f"{speed * 3.6:.1f}", labels)
            for a, b in zip(setup.speeds, setup.speeds[1:]):
                self.assertIn(f"{Car.REDLINE_RPM * (1 - a / b):,.0f}", labels)
            self.assertEqual(page.current, setup)
            page.select(f"step-{count}-up")
            self.assertNotEqual(curves, _curves(page.current))
