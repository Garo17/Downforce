"""Supplier agreements, team cash, engine custody and the weekend boundary."""

import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.championship import Season
from downforce.draw import H, W, font
from downforce.engine_pool import BUDGET
from downforce.era_desk import EraDesk
from downforce.race_save import snapshot
from downforce.season_weekend import checkpoint, open_round
from tests.test_career import finish, register
from tests.test_championship import race
from tests.test_era_career import winter

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


def reload_career(c):
    return Career._decode(json.dumps(c.to_dict(), allow_nan=False))


class Agreements(unittest.TestCase):
    def test_registration_prices_both_cars_and_records_competitors(self):
        c = Career(17)
        register(c)
        balance = c.funds
        c.sign_supplier("bellini-w")
        self.assertEqual(c.funds, balance - 79)
        self.assertEqual(c.era.engines[0].code, "V12")
        self.assertTrue(all(c.era.contracts))
        self.assertEqual(c.era.peak(0), 480)
        signed = c.to_dict()
        with self.assertRaises(ValueError):
            c.sign_supplier("adler")
        self.assertEqual(signed, reload_career(c).to_dict())
        finish(c)
        original = c.supplier_keys
        c.advance()
        c = reload_career(c)
        self.assertIsNone(c.supplier)
        self.assertEqual(c.history[0].supplier_keys, original)
        self.assertEqual(c.stock.day, 0)
        c.sign_supplier("hartwell")
        self.assertEqual(c.supplier.layout, "V8")

    def test_wage_protection_and_contract_induction_lock(self):
        c = winter(1987)
        c.sign_supplier("kessler")
        self.assertTrue(c.turbo)
        panel = EraDesk(c)
        self.assertNotIn("atmospheric", {cmd for cmd, *_ in panel.buttons()})
        with self.assertRaises(ValueError):
            c.set_turbo(False)
        c = Career(99)
        register(c)
        c.funds = c.reserved + 17
        with self.assertRaises(ValueError):
            c.sign_supplier("bellini")
        c.sign_supplier("hartwell")
        self.assertEqual(c.season.engine_allocation().funds[0], 1000)
        with self.assertRaises(ValueError):
            c.order_engine(0, 0, "Replace")
        self.assertEqual((c.stock.jobs, c.available), ([], 1))

    def test_budget_and_day_roll_only_at_accepted_classification(self):
        c = Career(37)
        c.sign_supplier("hartwell")
        register(c)
        start = c.funds
        for i in range(2):
            gp, q = race(c.season)
            gp.engines = c.season.engine_allocation()
            gp.engines.work(0, i + 1, "Fit")
            gp.engines.current(0).km = 12 + i
            gp.race.done = False
            before = json.dumps(c.to_dict())
            with self.assertRaises(ValueError):
                c.record(gp, q)
            self.assertEqual(json.dumps(c.to_dict()), before)
            gp.race.done = True
            c.record(gp, q)
            self.assertEqual(c.stock.pool.current(0).km, 12 + i)
            self.assertEqual(gp.engines.funds[0], BUDGET - 1200)
            c = reload_career(c)
        self.assertEqual((start - c.funds, c.workshop_credit, c.stock.day), (3, 600, 21))
        self.assertEqual(c.stock.pool.units[0][1].km, 12)

    def test_rebuild_and_exchange_cross_short_gap_and_save(self):
        c = Career(222)
        c.sign_supplier("bellini")
        register(c)
        c.record(*race(c.season))
        unit = c.stock.pool.units[0][1]
        unit.block, unit.km = 0.45, 55
        c.exchange_engines(0, 1, 2)
        c.order_engine(1, 2, "Rebuild")
        c.order_engine(0, 0, "Replace")
        c = reload_career(c)
        c.record(*race(c.season))
        self.assertTrue(c.stock.pool.issue(1, 2, "Fit"))
        self.assertEqual(len(c.stock.jobs), 2)
        c = reload_career(c)
        c.record(*race(c.season))
        self.assertEqual(c.stock.jobs, [])
        u = c.stock.pool.units[1][2]
        self.assertEqual((u.serial, u.severity, u.km), ("07-2", 0, 55))
        self.assertEqual(c.stock.pool.current(0).serial, "07-4")
        self.assertEqual(reload_career(c).stock.retired[0].serial, "07-1")

    def test_previous_season_without_stock_and_new_standalone_carryover(self):
        s = Season(31)
        s.record(*race(s))
        data = json.loads(json.dumps(s.to_dict()))
        del data["engine_stock"]
        s = Season.from_dict(data)
        self.assertEqual(s.stock.day, 14)
        gp, q = race(s)
        gp.engines = s.engine_allocation()
        gp.engines.current(1).km = 42.5
        gp.engines.current(3).bearings = 0.21
        s.record(gp, q)
        another = Season.from_dict(json.loads(json.dumps(s.to_dict())))
        self.assertEqual(another.engine_allocation().current(1).km, 42.5)
        self.assertEqual(another.engine_allocation().current(3).bearings, 0.21)
        self.assertEqual(another.engine_allocation().funds[0], BUDGET)

    def test_contract_and_job_corruption_rejected(self):
        c = Career(19)
        register(c)
        c.sign_supplier("adler")
        c.order_engine(0, 1, "Replace")
        for edit in (
            lambda d: d["suppliers"].__setitem__(0, "durand"),
            lambda d: d["suppliers"].__setitem__(1, "unknown"),
            lambda d: d.update(workshop_credit=1000),
            lambda d: d["season"]["engine_stock"].update(day=14),
            lambda d: d["season"]["engine_stock"]["jobs"][0].update(cost=5),
            lambda d: d["season"].pop("engine_stock"),
        ):
            data = json.loads(json.dumps(c.to_dict()))
            edit(data)
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(data))


class SignedWeekend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def test_signed_weekend_resumes_with_factory_queue_and_original_stock(self):
        c = Career(1967, weather="dry")
        c.sign_supplier("adler-w")
        register(c)
        c.stock.pool.units[0][1].block = 0.4
        c.order_engine(0, 1, "Rebuild")
        c.exchange_engines(0, 0, 0)
        d = open_round(c.season, ASSETS)
        d.weekend.grid = SimpleNamespace(
            times=[[31.0 + i, 32.0 + i, 33.0 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        d.engines.work(1, 2, "Fit")
        d.start()
        for _ in range(480):
            d.gp.step()
        c.season.checkpoint = checkpoint(d)
        c = reload_career(c)
        with self.assertRaises(ValueError):
            c.order_engine(0, 2, "Replace")
        other = open_round(c.season, ASSETS)
        self.assertEqual(other.gp.team_engine.code, "F12")
        self.assertEqual(other.gp.engines.current(0).serial, "08-1")
        self.assertTrue(other.gp.engines.issue(0, 1, "Fit"))
        for _ in range(90):
            d.gp.step()
            other.gp.step()
        self.assertEqual(snapshot(d.gp), snapshot(other.gp))
        self.assertEqual(c.stock.pool.current(0).km, 0)
        self.assertEqual(c.stock.day, 0)
        c.season.checkpoint = None
        restarted = open_round(c.season, ASSETS)
        self.assertEqual(restarted.engines.funds[0], BUDGET)
        self.assertEqual(restarted.engines.fitted[:2], [0, 0])
        self.assertEqual(len(c.stock.jobs), 1)
