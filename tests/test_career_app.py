"""Career controls, live weekend persistence and the change of season."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.career import Career
from downforce.championship import CALENDAR, Season
from downforce.draw import H, W, font
from downforce.grand_prix import FIELD
from downforce.identity import PAINTS, current
from tests.test_championship import race


class CareerAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.path = self.home / "career.json"

    def launch(self):
        a = self.app = App(self.window, self.home)
        self.key(pg.K_k)
        self.assertEqual(a.state, "season")
        self.assertIs(a.book, a.career)
        return a

    def key(self, key, char=""):
        self.app.event(pg.event.Event(pg.KEYDOWN, key=key, unicode=char, mod=0))
        self.assertEqual(self.app.ttl, 0, self.app.notice)

    def click(self, *commands):
        a = self.app
        for cmd in commands:
            buttons = {name: pg.Rect(rect) for name, rect, *_ in a.buttons()}
            self.assertIn(cmd, buttons, f"Missing {cmd} on {a.book.page}")
            a.mouse = buttons[cmd].center
            a.draw()
            a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=a.mouse))
            self.assertEqual(a.ttl, 0, a.notice)
        a.draw()

    def test_found_sign_develop_and_resume_without_changing_standalone_save(self):
        season = Season(99)
        season.record(*race(season))
        old = self.home / "season.json"
        season.save(old)
        before = old.read_bytes()

        a = self.launch()
        self.assertEqual(a.book.page, "found")
        self.click("name")
        for letter in "Morrow Works":
            self.key(ord(letter.lower()), letter)
        self.key(pg.K_RETURN)
        self.assertFalse(a.muted)  # The name field consumes keyboard shortcuts.
        self.assertEqual(a.book.name, "Morrow Works")
        with patch("downforce.career_book.random.randrange", return_value=1967):
            self.click("paint-1", "origin-0", "length-1", "climate-dry", "damage-off", "create")
        c = a.book.career
        self.assertEqual(c.teams[0], "Morrow Works")
        self.assertEqual(c.paint, 1)
        self.assertEqual(c.market.seats[:2], [None, None])

        # Choose car 08 first to check that a second vacant seat keeps the requested entry.
        for seat, driver in ((1, 5), (0, 2)):
            self.click(f"recruit-{seat}")
            self.assertEqual(a.book.seat, seat)
            self.click(f"candidate-{driver}")
            if seat == 0:
                self.click("salary:-5", "bonus:1", "years:1")
                self.assertNotIn("sign", [cmd for cmd, *_ in a.buttons()])
                self.assertIsNone(c.market.seats[seat])
                self.click("match")
            self.click("sign")
            self.assertEqual(a.book.page, "office")
            self.assertEqual(c.market.seats[seat].driver, driver)
        self.assertEqual(c.market.seats[0].years, 2)
        self.assertEqual(c.market.seats[0].bonus, 1)
        initial = c.funds
        price = c.price("engine")
        self.click("works", "develop-engine", "approve")
        self.assertEqual(c.designs[0].engine, 1)
        self.assertEqual(c.funds, initial - price)
        self.click("office", "register", "lock")
        self.assertFalse(c.winter)
        self.assertEqual(a.book.page, "calendar")
        entries = c.market.entries
        self.assertNotEqual(entries, FIELD)
        self.click("enter-round")
        self.assertEqual(a.canvas.get_at((56, 234))[:3], PAINTS[c.paint][1])
        self.key(pg.K_f)
        a.update(20, {})
        self.assertEqual(a.desk.phase, "times", a.notice)
        qualifying = a.desk.weekend.grid
        self.assertEqual(qualifying.field, entries)
        self.assertEqual(qualifying.designs, tuple(c.designs))
        self.click("to-grid", "lights")
        gp = a.desk.gp
        self.assertEqual(gp.field, entries)
        self.assertEqual(gp.teams, c.teams)
        self.assertEqual(gp.start, qualifying.order)
        self.assertEqual(gp.designs, tuple(c.designs))
        a.update(12, {})
        elapsed = gp.steps
        self.assertGreater(elapsed, 0)
        a.event(pg.event.Event(pg.QUIT))
        self.assertFalse(a.running)

        a = self.launch()
        self.assertEqual(a.book.page, "office")
        self.assertEqual(a.book.career.teams, c.teams)
        self.click("calendar", "enter-round")
        self.assertTrue(a.desk.paused)
        a.update(4, {})
        self.assertEqual(a.desk.gp.steps, elapsed)
        self.assertEqual(a.desk.gp.field, entries)
        self.assertEqual(a.desk.gp.designs, tuple(c.designs))
        self.assertEqual(a.desk.weekend.grid.times, qualifying.times)
        self.assertEqual(a.canvas.get_at((78, 525))[:3], PAINTS[c.paint][1])
        self.click("freeze", "rate-16")
        a.update(10, {})
        self.assertEqual(a.desk.phase, "result", a.notice)
        self.click("drivers", "teams", "calendar", "office")
        self.assertEqual(a.book.page, "office")
        saved = Career.load(self.path)
        self.assertIsNone(saved.season.checkpoint)
        self.assertEqual(len(saved.season.records), 1)
        self.assertEqual(saved.season.records[0].grid, tuple(qualifying.order))
        self.assertEqual(saved.market.entries, entries)
        self.assertEqual(sum(r.points for r in saved.season.standings(True)), 25)
        self.click("candidate-2")
        self.assertNotIn("sign", [cmd for cmd, *_ in a.buttons()])
        self.click("office", "works", "develop-chassis", "approve", "office")
        saved = Career.load(self.path)
        self.assertEqual(saved.pending, ("chassis", 3))
        self.assertEqual(saved.designs[0].chassis, 0)
        self.click("garage")
        self.key(pg.K_c)
        self.assertIs(a.book, a.championship)
        self.assertEqual(a.book.season.records, season.records)
        self.assertEqual(old.read_bytes(), before)
        self.assertEqual(current().field, FIELD)

    def test_open_winter_sign_rival_and_view_previous_lineup(self):
        c = Career(1967, "Venture", 2)
        c.sign(0, 2, 70, 0, 2)
        c.sign(1, 5, 70, 0, 1)
        c.register()
        previous = c.market.entries
        for _ in CALENDAR:
            c.record(*race(c.season))
        c.save(self.path)
        a = self.launch()
        self.click("close-year", "advance")
        c = a.book.career
        self.assertEqual(c.year, 1968)
        self.assertEqual(c.market.seats[0].years, 1)
        self.assertIsNone(c.market.seats[1])
        self.assertEqual(c.history[0].champion, previous[0].name)
        rival = c.market.seats[2].driver
        funds = c.funds
        self.click("recruit-1", f"candidate-{rival}")
        if not c.market.quote(*a.book.terms).accepted:
            self.click("match")
        buyout = c.market.quote(*a.book.terms).buyout
        self.assertGreater(buyout, 0)
        self.click("sign", "register", "lock")
        self.assertEqual(c.funds, funds - buyout)
        self.assertEqual(c.market.seats[1].driver, rival)
        self.assertEqual(len(set(c.market.entries)), 6)
        self.assertFalse(c.season.records)
        self.click("office", "archive", "past-0", "annual")
        self.key(pg.K_ESCAPE)
        self.click("drivers")
        with a.book.context() as historical:
            self.assertEqual(historical.year, 1967)
            self.assertEqual([e.name for e in historical.field], [e.name for e in previous])
        self.assertTrue(a.book.season.complete)
        self.click("calendar", "archive", "office")
        with a.book.context() as active:
            self.assertEqual(active.year, 1968)
            self.assertEqual(active.field, c.market.entries)
        self.assertIs(a.book.season, c.season)
        self.assertEqual(Career.load(self.path).market.entries, c.market.entries)

    def test_delegate_one_race_or_stop_before_the_first_flag(self):
        c = Career(44, laps=1, weather="dry", reliability="off")
        for slot in (0, 1):
            c.sign(slot, slot, 20, 0, 1)
        c.register()
        c.save(self.path)
        a = self.launch()
        self.click("delegate", "all")
        a.update(0, {})
        job = a.book.job
        self.click("stop")
        self.assertTrue(job.practice.done.wait(10))
        self.assertFalse(a.book.season.records)
        self.click("delegate", "one")
        a.update(0, {})
        self.assertTrue(a.book.job.practice.done.wait(20))
        flags = set()
        for _ in range(3000):
            a.update(0, {})
            self.assertFalse(a.ttl, a.notice)
            if not a.book.job:
                break
            phase = "race" if a.book.job.gp else "timed"
            if phase not in flags:
                a.draw()
                flags.add(phase)
        self.assertEqual(flags, {"race", "timed"})
        self.assertEqual(a.book.page, "record")
        self.assertEqual(len(Career.load(self.path).season.records), 1)
        self.assertEqual(sum(d.starts for d in a.book.career.roster().values()), 6)
