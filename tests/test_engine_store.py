"""Engine inventory, workshop confirmations and end-of-race inspection."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import engine_store
from downforce.draw import H, W, font, text
from downforce.engine_pool import BUDGET, COSTS, JOBS, MINUTES, EnginePool


class EngineStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.font.init()
        cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.canvas = pg.Surface((W, H))

    def setUp(self):
        self.pool = EnginePool()
        self.store = engine_store.EngineStore(SimpleNamespace(phase="entry", engines=self.pool))

    def controls(self):
        boxes = {cmd: pg.Rect(area) for cmd, area, _ in self.store.buttons()}
        self.assertEqual(len(boxes), len(self.store.buttons()))
        for cmd, rect in boxes.items():
            self.assertTrue(self.canvas.get_rect().contains(rect), cmd)
            self.assertEqual(len(rect.collidelistall(list(boxes.values()))), 1, cmd)
        return boxes

    def page(self, hover=None):
        mouse = self.controls()[hover].center if hover else (-1, -1)
        with patch.object(engine_store, "text", wraps=text) as labels:
            self.assertEqual(self.store.draw(self.canvas, mouse), bool(hover))
        return [str(call.args[1]) for call in labels.call_args_list]

    def press(self, key):
        return self.store.action(self.store.key(key))

    def test_spare_inspection_and_fit_are_separate_and_charges_are_shared(self):
        self.assertEqual(self.store.unit.serial, "07-1")
        self.assertNotIn("stock-fit", self.controls())
        self.press(pg.K_DOWN)
        self.assertEqual(self.store.unit.role, "Qualifying")
        self.assertEqual(self.pool.current(0).serial, "07-1")
        before = self.pool.to_dict()
        self.press(pg.K_f)
        self.assertEqual(set(self.controls()), {"stock-confirm", "stock-cancel"})
        self.assertTrue(any("Fit 07-2" in s for s in self.page("stock-confirm")))
        self.store.action("stock-driver-1")
        self.store.action("stock-mode-3")
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.pool.to_dict(), before)
        self.store.action("stock-fit")
        self.press(pg.K_RETURN)
        self.assertEqual(self.pool.fitted[:2], [1, 0])
        self.press(pg.K_8)
        self.assertEqual(self.store.unit.serial, "08-1")
        cost, minutes = COSTS["Fit"]
        self.assertIn(f"£{BUDGET - cost:,}", self.page())
        self.assertIn(f"{MINUTES - minutes} MIN", self.page())
        self.assertTrue(self.press(pg.K_F8))

    def test_one_part_or_rebuild_on_spare_keeps_mileage_and_the_other_car(self):
        u = self.pool.units[0][2]
        u.km, u.seconds, u.overrevs = 83.4, 3735, 4
        u.internals.damage("Valves", 1, "Valve float")
        u.pump, u.bearings, u.block = 0.2, 0.34, 0.13
        self.press(pg.K_UP)
        self.assertNotIn("stock-fit", self.controls())
        page = self.page("stock-part-4")
        for value in ("83.4 KM", "RUN  01:02:15", "OVER-REVS   4", "FAILED"):
            self.assertIn(value, page)
        for k in range(len(JOBS)):
            self.store.action(f"stock-part-{k}")
            self.assertIn(engine_store.PARTS[k], self.page())
        self.store.action("stock-service-4")
        self.assertIn("Replace valves on 07-3 for £2,000 and 25 min?", self.page())
        self.store.action("stock-confirm")
        self.assertFalse(u.failure)
        self.assertIn("stock-fit", self.controls())
        self.assertEqual((u.pump, u.bearings, u.block), (0.2, 0.34, 0.13))
        self.store.action("stock-service-8")
        self.assertTrue(any("Rebuild 07-3" in msg for msg in self.page()))
        self.press(pg.K_RETURN)
        self.assertEqual((u.severity, u.km, u.seconds, u.overrevs), (0, 83.4, 3735, 4))
        self.assertEqual(self.pool.fitted[:2], [0, 0])
        self.assertEqual(self.pool.funds[0], BUDGET - COSTS["Valves"][0] - COSTS["Engine"][0])

    def test_modes_are_per_car_and_change_the_life_estimate(self):
        self.store.action("stock-mode-0")
        self.assertIn("680 KM", self.page())
        self.press(pg.K_8)
        self.store.action("stock-mode-3")
        self.assertEqual(self.pool.modes[:2], [0, 3])
        page = self.page()
        for value in ("113 KM", "85%", "100%", "103%", "106%", "3x"):
            self.assertIn(value, page)
        self.press(pg.K_7)
        self.assertIn("680 KM", self.page())

    def test_poor_budget_and_rechecking_the_quote(self):
        self.pool.current(0).pump = 0.17
        self.store.action("stock-service-7")
        self.pool.minutes[0] = 0
        self.store.action("stock-confirm")
        self.assertEqual(self.pool.current(0).pump, 0.17)
        self.assertIn("Not enough preparation time.", self.page())
        self.assertIn("NO TIME", self.page())
        self.assertNotIn("stock-service-7", self.controls())
        self.pool.minutes[0], self.pool.funds[0] = 90, 200
        self.press(pg.K_DOWN)
        self.assertNotIn("stock-fit", self.controls())
        self.assertIn("Insufficient workshop funds.", self.page())

    def test_result_uses_completed_engine_and_history_without_orders(self):
        final = self.pool.copy()
        final.work(0, 2, "Fit")
        unit = final.current(0)
        unit.internals.damage("Rods", 0.4)
        for k in range(5):
            unit.log(f"Event {k}")
        before = final.to_dict()
        desk = SimpleNamespace(phase="result", engines=self.pool, gp=SimpleNamespace(engines=final))
        self.store = engine_store.EngineStore(desk)
        self.assertEqual(self.store.unit.serial, "07-3")
        self.assertIn("Event 4", self.page("stock-older"))
        self.press(pg.K_LEFT)
        self.assertIn("Event 0", self.page())
        self.assertNotIn("Event 4", self.page())
        self.press(pg.K_RIGHT)
        for cmd in ("stock-service-2", "stock-fit", "stock-mode-1", "stock-confirm"):
            self.assertNotIn(cmd, self.controls())
            self.store.action(cmd)
        self.assertEqual(final.to_dict(), before)
        self.assertTrue(self.press(pg.K_ESCAPE))
