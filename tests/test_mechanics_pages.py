"""Career pit crew controls through the actual app event dispatcher."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.career import Career
from downforce.draw import H, W, font
from downforce.mechanics import COSTS, ROLES
from tests.test_career import register
from tests.test_championship import race


class MechanicsPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(
            os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}
        )
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.path = self.home / "career.json"
        Career(331, "Wren Racing").save(self.path)
        self.app = App(self.window, self.home)
        self.press(pg.K_k)
        self.book = self.app.book
        self.c = self.book.career

    def press(self, *keys):
        for key in keys:
            self.app.event(pg.event.Event(pg.KEYDOWN, key=key, unicode="", mod=0))
            self.assertEqual(self.app.ttl, 0, self.app.notice)

    def buttons(self):
        buttons = {}
        for cmd, box, *_ in self.app.buttons():
            rect = pg.Rect(box)
            self.assertTrue(self.app.canvas.get_rect().contains(rect), cmd)
            self.assertEqual(rect.collidelist(list(buttons.values())), -1, cmd)
            buttons[cmd] = rect
        return buttons

    def click(self, *cmds):
        for cmd in cmds:
            buttons = self.buttons()
            self.assertIn(cmd, buttons, self.book.page)
            self.app.mouse = buttons[cmd].center
            self.app.draw()
            self.app.event(
                pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=self.app.mouse)
            )
            self.assertEqual(self.app.ttl, 0, self.app.notice)

    def test_personnel_entry_reserve_promotion_and_keyboard_swap(self):
        self.click("staff", "mechanics")
        self.assertEqual(self.book.page, "mechanics")
        self.assertTrue(
            all(f"mechanics:row-{i}" in self.buttons() for i in range(len(ROLES)))
        )
        old = self.c.mechanics.members[:]
        self.click("mechanics:row-6", "mechanics:swap", "mechanics:row-2")
        self.assertEqual(self.c.mechanics.members, old)
        self.click("mechanics:swap")
        expected = old[:]
        expected[2], expected[6] = expected[6], expected[2]
        self.assertEqual(Career.load(self.path).mechanics.members, expected)
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.book.page, "staff")
        self.press(pg.K_ESCAPE, pg.K_u, pg.K_UP, pg.K_KP_ENTER, pg.K_DOWN, pg.K_RETURN)
        expected[0], expected[7] = expected[7], expected[0]
        self.assertEqual(Career.load(self.path).mechanics.members, expected)
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.book.page, "office")

    def test_training_review_cancel_confirm_and_saved_lock(self):
        self.press(pg.K_u, pg.K_1)
        self.assertEqual(set(self.buttons()), {"mechanics:cancel", "mechanics:confirm"})
        funds = self.c.funds
        before = self.c.mechanics.record()
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.c.mechanics.record(), before)
        self.assertEqual(self.c.funds, funds)
        self.click("mechanics:train-drill", "mechanics:confirm")
        saved = Career.load(self.path)
        self.assertEqual(saved.funds, funds - COSTS["drill"])
        self.assertGreater(saved.mechanics.cohesion, before["cohesion"])
        self.assertTrue(saved.mechanics.trained)
        for job in COSTS:
            self.assertNotIn(f"mechanics:train-{job}", self.buttons())
        self.press(pg.K_3)
        self.assertIsNone(self.book.mechanics.pending)
        register(self.c)
        self.c.record(*race(self.c.season))
        self.assertIn("mechanics:swap", self.buttons())
        funds = self.c.funds
        self.press(pg.K_3, pg.K_RETURN)
        saved = Career.load(self.path)
        self.assertEqual(saved.funds, funds)
        self.assertTrue(saved.mechanics.trained)
        self.assertEqual(len(saved.season.records), 1)

    def test_no_budget_and_checkpoint_allow_inspection_only(self):
        self.press(pg.K_u)
        with patch.object(self.c, "funds", self.c.reserved):
            self.assertNotIn("mechanics:train-drill", self.buttons())
            self.assertNotIn("mechanics:train-checks", self.buttons())
            self.assertIn("mechanics:train-rest", self.buttons())
        register(self.c)
        with patch.object(self.c.season, "checkpoint", {"round": 1}):
            self.click("mechanics:row-5")
            self.assertNotIn("mechanics:swap", self.buttons())
            self.assertTrue(
                all(f"mechanics:train-{job}" not in self.buttons() for job in COSTS)
            )
            self.press(pg.K_RETURN, pg.K_3)
            self.assertEqual(self.book.mechanics.row, 5)
            self.assertIsNone(self.book.mechanics.source)
            self.assertIsNone(self.book.mechanics.pending)
        self.click("calendar")
        self.assertEqual(self.book.page, "calendar")

    def test_failed_training_save_can_be_retried_without_second_payment(self):
        self.press(pg.K_u, pg.K_2)
        funds = self.c.funds
        with (
            patch.object(self.c, "save", side_effect=OSError),
            self.assertRaises(OSError),
        ):
            self.book.action("mechanics:confirm")
        self.assertIsNone(self.book.mechanics.pending)
        self.assertIn("retry-save", self.buttons())
        self.click("retry-save")
        saved = Career.load(self.path)
        self.assertEqual(saved.funds, funds - COSTS["checks"])
        self.assertTrue(saved.mechanics.trained)
