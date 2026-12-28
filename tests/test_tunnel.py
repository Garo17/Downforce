"""Wind tunnel model, authorisation, progression, persistence and control paths."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.aerodynamics import Wing
from downforce.app import App
from downforce.career import Career
from downforce.draw import H, W, font
from downforce.ground_effect import Floor
from downforce.tunnel import KEEP, SPEEDS, Run, measure
from downforce.vehicle import Car
from tests.test_era_career import winter
from tests.test_technology import race_round, winter_1968


def constructor():
    c = winter_1968()
    c.aero.commission(c, "aero")
    c.aero.commission(c, "aero-rig")
    return c


def proposal(c, car=0, angle=1):
    wing = c.aero.wings[car]
    return Run(c.year, len(c.season.records)+1, "Goldstone", car, wing, replace(wing, rear=angle),
               c.factory.levels[4], c.ground.ride[car] if c.ground.tunnels else None)


def reopen(c):
    return Career._decode(json.dumps(c.to_dict()))


class WindTunnelTests(unittest.TestCase):
    def test_balances_cover_both_axles_drag_and_the_sprung_floor(self):
        wing = Wing(3, 2, 1, 115)
        floor = Floor(1981, True, 1)
        share = Car.REAR / (Car.REAR + Car.FRONT)
        for speed in SPEEDS:
            v = speed / 3.6
            f = floor.sample(v)
            reading = measure(wing, speed, floor)
            self.assertEqual(reading.front, round(wing.front_force(v) + f.load * share))
            self.assertEqual(reading.rear, round(wing.rear_force(v) + f.load * (1-share)))
            self.assertEqual(reading.drag, round(wing.drag(v) + f.drag))
            self.assertAlmostEqual(reading.bias, 100 * reading.front / reading.load)
            self.assertAlmostEqual(reading.efficiency, reading.load / reading.drag)
        zero = measure(Wing(), 200)
        self.assertIsNone(zero.efficiency)
        self.assertIsNone(zero.bias)

    def test_rental_slot_fee_and_no_unapproved_fitment(self):
        c = constructor()
        before, free = c.aero.wings, c.available
        knowledge = c.factory.teams[0].knowledge
        run = proposal(c)
        c.tunnel.record(c, run)
        self.assertEqual(c.available, free - 6)
        self.assertEqual(c.factory.teams[0].knowledge, knowledge + 2)
        self.assertEqual(c.aero.wings, before)
        self.assertEqual(c.tunnel.remaining(c), 0)
        c = reopen(c)
        self.assertEqual(c.tunnel.find(run), run)
        with self.assertRaisesRegex(ValueError, "Already"):
            c.tunnel.record(c, run)
        c.register()
        with self.assertRaisesRegex(ValueError, "slots"):
            c.tunnel.record(c, proposal(c, 1))
        self.assertEqual(c.available, free - 6)
        race_round(c)
        self.assertEqual(c.tunnel.remaining(c), 1)
        self.assertFalse(c.tunnel.current(c, run))

    def test_internal_tunnel_improves_resolution_and_usage(self):
        c = constructor()
        rented = proposal(c)
        c.tunnel.record(c, rented)
        c.manage_factory("upgrade", 4)
        self.assertEqual(c.tunnel.remaining(c), 1)
        self.assertIn("changed", c.tunnel.issue(c, replace(rented, car=1)))
        internal = proposal(c, 1)
        self.assertLess(internal.fee, rented.fee)
        self.assertLess(internal.resolution, rented.resolution)
        c.tunnel.record(c, internal)
        self.assertEqual(reopen(c).tunnel.runs, [rented, internal])
        for value in internal.station(225):
            self.assertEqual(value.drag % 10, 0)

    def test_protects_the_budget_weekend_and_hardware(self):
        c = constructor()
        run = proposal(c)
        altered = replace(run, candidate=replace(run.candidate, quality=76))
        for invalid in (altered, replace(run, candidate=run.reference), replace(run, level=4)):
            with self.assertRaises(ValueError):
                c.tunnel.record(c, invalid)
        c.season.checkpoint = {"grid": []}
        with self.assertRaisesRegex(ValueError, "between"):
            c.tunnel.record(c, run)
        c.season.checkpoint = None
        c.funds = c.reserved + run.fee - 1
        with self.assertRaisesRegex(ValueError, "funds"):
            c.tunnel.record(c, run)
        self.assertFalse(c.tunnel.runs)

    def test_history_uses_original_floor_and_hardware(self):
        c = winter(1979)
        c.aero.commission(c, "aero")
        c.set_ground(True, (1, 2))
        r = proposal(c, 1)
        c.tunnel.record(c, r)
        c.set_ground(True, (1, 0))
        c = reopen(c)
        self.assertFalse(c.tunnel.current(c, r))
        self.assertEqual(c.tunnel.runs[0].floor, Floor(1979, True, 2))
        self.assertEqual(c.tunnel.runs[0].station(200), r.station(200))

    def test_migration_and_corrupt_records(self):
        c = constructor()
        raw = c.to_dict()
        raw.pop("tunnel")
        self.assertEqual(Career._decode(json.dumps(raw)).tunnel.runs, [])
        c.tunnel.record(c, proposal(c))
        for edit in (lambda r: r.update(ride=1), lambda r: r.update(car=True),
                     lambda r: r.update(level=4), lambda r: r.update(round_no=12),
                     lambda r: r.update(laps=[22.0, -1.0]), lambda r: r.update(track="Unknown"),
                     lambda r: r["candidate"].update(stage=3)):
            raw = c.to_dict()
            edit(raw["tunnel"][0])
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))
        for count in (2, KEEP + 1):
            raw = c.to_dict()
            raw["tunnel"] *= count
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))


class TunnelAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.screen = pg.display.set_mode((W, H))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.path = home / "career.json"
        self.a = App(self.screen, home)

    def key(self, *keys):
        for key in keys:
            self.a.key(key)
            self.assertFalse(self.a.ttl, self.a.notice)
        self.a.draw()

    def click(self, name):
        controls = {cmd: pg.Rect(box) for cmd, box, *_ in self.a.buttons()}
        self.assertIn(name, controls)
        for cmd, rect in controls.items():
            if cmd != name:
                self.assertFalse(controls[name].colliderect(rect), cmd)
        self.a.mouse = controls[name].center
        self.a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=self.a.mouse))
        self.assertFalse(self.a.ttl, self.a.notice)
        self.a.draw()

    def test_free_exhibition_ab_laps_returns_to_report_and_stages_only_one_car(self):
        self.key(pg.K_w)
        self.click("tunnel")
        d = self.a.aero
        t = d.tunnel
        original = d.pair.copy()
        self.key(pg.K_2)
        self.click("front-1")
        self.click("rear-2")
        self.key(pg.K_RETURN)
        self.a.update(1, {})
        self.assertEqual(t.view, "sweep")
        self.key(pg.K_SPACE, pg.K_TAB, pg.K_RIGHT)
        self.assertEqual(t.speed, 225)
        self.assertFalse(t.load_plot)
        self.assertEqual(d.pair, original)
        self.key(pg.K_t)
        self.assertEqual(d.trial.reference, original[1])
        self.assertEqual(d.trial.wing, t.result.candidate)
        self.assertTrue(d.trial.run_slice(90))
        self.a.update(0, {})
        self.assertEqual(d.page, "report")
        self.key(pg.K_RETURN)
        self.assertEqual(t.result.laps, (d.trial.bare.lap, d.trial.fitted.lap))
        self.key(pg.K_l)
        self.click("entry-0")
        self.click("use")
        self.assertEqual(d.page, "setup")
        self.assertEqual(d.pair[0], original[0])
        self.assertEqual(d.pair[1], Wing(2, 1, 2))
        self.assertFalse(self.path.exists())

    def test_factory_cancel_sweep_validation_and_charge_once(self):
        c = constructor()
        c.save(self.path)
        self.key(pg.K_k, pg.K_f)
        self.click("open-tunnel")
        t = self.a.aero.tunnel
        self.key(pg.K_RETURN)
        self.a.update(1.25, {})
        self.key(pg.K_ESCAPE)
        self.assertEqual(t.view, "bench")
        self.assertEqual(c.funds, t.c.funds)
        self.click("start")
        self.a.update(5, {})
        self.assertEqual(t.view, "results")
        self.assertEqual(t.c.funds, c.funds-6)
        self.key(pg.K_t, pg.K_ESCAPE)
        self.assertTrue(self.a.aero.trial.cancelled)
        self.assertIsNone(t.result.laps)
        self.key(pg.K_ESCAPE, pg.K_RETURN)
        self.assertEqual(t.view, "results")
        self.assertEqual(t.c.funds, c.funds-6)
        self.key(pg.K_RETURN)
        self.assertEqual(t.c.aero.wings, c.aero.wings)
        self.key(pg.K_RETURN)
        saved = Career.load(self.path)
        self.assertEqual(saved.aero.wings[0], t.result.candidate)
        self.assertEqual(saved.aero.wings[1], c.aero.wings[1])
        self.assertEqual(saved.tunnel.runs, [t.result])

    def test_save_retry_records_one_fee_and_one_result(self):
        c = constructor()
        c.save(self.path)
        self.key(pg.K_k, pg.K_w, pg.K_n, pg.K_RETURN)
        t = self.a.aero.tunnel
        with patch.object(t.c, "save", side_effect=OSError("full")), self.assertRaises(OSError):
            t.update(6)
        self.assertTrue(t.failed_save)
        self.assertEqual(t.view, "results")
        self.click("retry")
        saved = Career.load(self.path)
        self.assertFalse(t.failed_save)
        self.assertEqual(saved.funds, c.funds - 6)
        self.assertEqual(saved.tunnel.runs, [t.result])

    def test_wingless_opening_year_is_read_only(self):
        c = Career(331)
        c.save(self.path)
        self.key(pg.K_k, pg.K_f, pg.K_n, pg.K_RETURN)
        t = self.a.aero.tunnel
        self.assertIn("1968", t.issue)
        self.assertEqual(t.view, "bench")
        self.key(pg.K_ESCAPE)
        self.assertEqual(self.a.book.page, "factory")
        self.assertEqual(t.c.funds, c.funds)
