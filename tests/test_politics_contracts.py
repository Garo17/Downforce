"""Annual driver status and the winter market consequences of team orders."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.career import Career
from downforce.draw import TEAL, H, W, font
from downforce.market import Deal, Market
from tests.test_market import championship, reload_market


class MarketPoliticsTests(unittest.TestCase):
    def test_role_is_optional_in_old_saves_and_locks_with_the_grid(self):
        market = Market(2)
        for role in [None, True, 0.0, "1", 2, -2]:
            with self.subTest(role=role):
                with self.assertRaises(ValueError):
                    market.leader = role
                with self.assertRaises(ValueError):
                    Market.from_dict(dict(market.to_dict(), leader=role))
        market.leader = 1
        self.assertEqual(reload_market(market).leader, 1)
        market.sign(0, 0, 20, 0, 1)
        market.sign(1, 1, 20, 0, 1)
        market.lock()
        locked = reload_market(market)
        self.assertEqual(locked.leader, 1)
        with self.assertRaises(ValueError):
            locked.leader = 0
        older = locked.to_dict()
        del older["leader"]
        self.assertEqual(Market.from_dict(older).leader, -1)

    def test_dissatisfied_drivers_ask_for_more_with_deals_honoured(self):
        current = Market(2)
        current.sign(0, 0, 30, 0, 1)
        current.sign(1, 1, 30, 0, 2)
        current.leader = 0
        current.lock()
        normal = reload_market(current)
        season = championship()
        normal.advance(season)

        season.politics_setup = {"satisfaction": [0.35, 0.18]}
        current.advance(season)
        self.assertEqual(current.leader, -1)
        self.assertIsNone(current.seat(0))
        self.assertEqual(current.seats[1], Deal(1, 30, 0, 1))
        self.assertEqual(current.quote(0, 0, 20, 0, 1).counter, normal.drivers[0].ask + 6)
        self.assertEqual(current.quote(1, 1, 30, 0, 2).counter, normal.quote(1, 1, 30, 0, 2).counter + 10)
        self.assertTrue(current.quote(1, 1, 30, 0, 1).accepted)
        self.assertTrue(any("team orders" in line for line in current.news))
        self.assertFalse(any("Rivals approach" in line for line in current.news))
        self.assertEqual(reload_market(current).to_dict(), current.to_dict())

    def test_rivals_prioritise_unhappy_free_agents_and_leave_cheap_replacements(self):
        current = Market(2)
        for seat in (0, 1):
            current.sign(seat, seat, 20, 0, 1)
        current.lock()
        normal, twin = reload_market(current), reload_market(current)
        season = championship()
        normal.advance(season)
        self.assertIsNone(normal.seat(0))

        season.politics_setup = {"satisfaction": [0.18, 0.17]}
        current.advance(season)
        twin.advance(season)
        self.assertEqual(twin.to_dict(), current.to_dict())
        self.assertEqual(reload_market(current).to_dict(), current.to_dict())
        self.assertEqual(current.seats[:2], [None, None])
        for driver in current.drivers[:2]:
            self.assertIn(current.seat(driver.id), range(2, 6))
            self.assertIn(f"Rivals approach {driver.name} after a breakdown in team relations.", current.news)
        self.assertGreaterEqual(sum(d.ask == 20 and current.seat(d.id) is None for d in current.active), 2)


class ContractPageTests(unittest.TestCase):
    def test_change_status_on_the_entry_sheet_and_reopen_locked_career(self):
        env = {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}
        with patch.dict(os.environ, env), tempfile.TemporaryDirectory() as folder:
            pg.init()
            self.addCleanup(pg.quit)
            self.addCleanup(font.cache_clear)
            home = Path(folder)
            career = Career(2)
            career.sign(0, 0, 20, 0, 1)
            career.sign(1, 1, 20, 0, 1)
            career.save(home / "career.json")
            app = App(pg.display.set_mode((W, H)), home)
            app.key(pg.K_k)
            app.action("register")
            self.assertEqual(app.book.page, "register")
            options = {cmd: pg.Rect(rect) for cmd, rect, *_ in app.buttons() if cmd.startswith("status:")}
            self.assertEqual(set(options), {"status:-1", "status:0", "status:1"})
            for role in (-1, 0, 1):
                target = options[f"status:{role}"]
                app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=target.center))
                app.mouse = (0, 0)
                app.draw()
                self.assertEqual(app.canvas.get_at((target.left + 3, target.top + 3))[:3], TEAL)
                self.assertEqual(Career.load(app.book.path).market.leader, role)
            app.key(pg.K_RETURN)
            self.assertEqual(app.book.page, "calendar")
            resumed = Career.load(app.book.path)
            self.assertTrue(resumed.market.locked)
            self.assertEqual(resumed.market.leader, 1)
            app.action("office")
            app.draw()
            self.assertFalse(any(cmd.startswith("status:") for cmd, *_ in app.buttons()))
