"""Set selection, reservations and pit-wall draft isolation."""

import unittest

import pygame as pg

from downforce.strategy_sheet import StrategySheet
from tests import test_weekend


class TyreStoreTests(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_early_reservations_and_exact_picks_belong_to_one_driver(self):
        a, d, w = self.app, self.d, self.w
        a.key(pg.K_i)
        self.click("rack-S01")
        a.key(pg.K_q)
        self.click("rack-SS01")
        self.click("hold-race")
        self.click("close-store")
        self.assertEqual(w.allocation.sets[0]["S01"].reserve, "qualifying")
        self.assertEqual(w.allocation.sets[1]["S01"].reserve, "")
        self.click("practice")
        self.click("store-0")
        self.click("rack-S01")
        self.assertNotIn("fit-set", [cmd for cmd, *_ in d.buttons()])
        a.key(pg.K_RETURN)
        self.assertIsNotNone(d.store)
        a.key(pg.K_DOWN)
        self.assertEqual(d.store.code, "S02")
        self.click("fit-set")
        self.assertEqual(w.picks, ["S02", None])
        self.click("set-0-0-0")
        self.assertIsNone(w.picks[0])
        self.click("back-entry")
        self.click("qualify")
        self.click("store-0")
        self.click("rack-S01")
        self.click("fit-set")
        self.assertEqual(w.picks[0], "S01")
        self.assertEqual(w.settings[0][0], 1)
        a.key(pg.K_i)
        self.click("rack-SS01")
        self.assertNotIn("fit-set", [cmd for cmd, *_ in d.buttons()])
        a.key(pg.K_8)
        self.click("rack-SS01")
        self.click("fit-set")
        self.assertEqual(w.picks, ["S01", "SS01"])

    def test_used_life_driver_holds_and_cancelled_changes(self):
        w, d = self.w, self.d
        self.click("sky-dry")
        used = w.allocation.sets[0]["H02"]
        used.tread.wear[4] = 0.95
        used.age, used.km, used.cycles = 20, 32, 3
        used.history.append("practice")
        self.click("strategy")
        self.click("store")
        self.click("rack-H02")
        self.click("hold-race")
        self.click("fit-set")
        self.assertEqual(d.editor.selected.set_id, "H02")
        self.assertTrue(any("tyre life" in s for s in d.editor.preview()[2]))
        self.click("discard")
        self.assertIsNone(d.plans[0][0].set_id)
        self.assertFalse(used.reserve)
        self.click("store")
        self.click("rack-H02")
        self.click("fit-set")
        self.assertEqual(d.plans[0][0].set_id, "H02")
        self.click("store")
        self.click("store-auto")
        self.assertIsNone(d.plans[0][0].set_id)
        self.assertEqual(d.plans[0][0].compound, 0)

    def test_damaged_sets_and_duplicate_bookings_are_blocked(self):
        d = self.d
        d.weekend.allocation.sets[0]["H02"].pressure.flat("FL")
        self.click("strategy")
        self.click("store")
        self.click("rack-H02")
        self.assertNotIn("fit-set", [name for name, *_ in d.buttons()])
        self.click("rack-H01")
        self.click("fit-set")
        self.click("add")
        self.click("store")
        self.click("rack-H01")
        self.assertNotIn("fit-set", [name for name, *_ in d.buttons()])
        self.click("rack-H03")
        self.click("fit-set")
        self.click("tyre-4")
        self.assertIsNone(d.editor.selected.set_id)
        self.click("commit")
        self.assertIsNone(d.editor)

    def test_attack_preset_fits_stock_but_a_manual_overbooking_needs_a_change(self):
        d = self.d
        d.laps = 50
        d._forecast("dry")
        self.click("strategy")
        self.click("preset-2")
        sheet = d.editor
        self.assertIsInstance(sheet, StrategySheet)
        self.assertEqual([row.compound for row in sheet.stops], [2, 2, 2, 1, 1])
        self.assertIn("adjusted", sheet.message)
        self.assertEqual(len({s.code for s in sheet.projected()}), 5)
        self.click("pick-3")
        self.click("tyre-2")
        self.click("commit")
        self.assertIs(d.editor, sheet)
        self.assertEqual(sheet.j, 3)
        self.click("tyre-1")
        self.click("commit")
        self.assertIsNone(d.editor)

    def test_live_store_and_final_report_cannot_replace_a_fitted_set(self):
        a, d = self.app, self.d
        a.want_3d = False
        self.click("sky-dry")
        self.click("lights")
        self.assertEqual(d.key(pg.K_i), "position")
        a.key(pg.K_b)
        self.click("now")
        a.key(pg.K_i)
        self.click("rack-" + d.gp.stints[0].set_id)
        self.assertNotIn("fit-set", [name for name, *_ in d.buttons()])
        self.click("rack-W02")
        self.click("fit-set")
        self.click("commit")
        self.assertEqual(d.gp.pits.plans[0][0].set_id, "W02")
        d.phase = "result"
        a.key(pg.K_i)
        self.assertTrue(d.store.review)
        self.click("driver-1")
        self.click("rack-H01")
        self.assertFalse({"fit-set", "store-auto", "hold-race"} & {c for c, *_ in d.buttons()})
        self.click("close-store")
        self.assertIsNone(d.store)
