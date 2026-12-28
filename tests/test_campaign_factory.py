"""Factory works orders and lap tests from the GP1 campaign."""

import json
import math
import os
import unittest
from copy import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pygame as pg

from downforce.aero_desk import AeroDesk
from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.championship import CALENDAR
from downforce.draw import H, W, font, text
from downforce.driver_learning import circuit_key
from downforce.factory import DEPARTMENTS, PRODUCTION
from downforce.paddock.ruleset import configure
from downforce.production import CHECK_COST
from downforce.research import TEST_FEE
from downforce.venue_course import CHICANE
from tests.campaign_fixture import ASSETS, campaign, result

VENUE = "Sable Quay"


class CampaignFactoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.book = CareerBook(self.home, ASSETS)
        self.surface = pg.Surface((W, H))

    def press(self, *keys, desk=None):
        desk = self.book if desk is None else desk
        for key in keys:
            command = desk.key(key)
            self.assertIsNotNone(command, pg.key.name(key))
            desk.action(command)

    def start(self):
        self.book.career = c = campaign(self.home, register=False)
        self.book.show("office")
        self.assertTrue(self.book.headquarters)
        return c

    def test_campaign_keyboard_orders_parts_and_carries_the_factory_into_winter(self):
        c = self.start()
        funds, reserves, annual = c.funds, c.reserved, c.factory.annual
        original_rate = c.factory.rate(2)
        original_staff = c.factory.teams[2].staff[2]
        self.press(pg.K_v)
        for i, name in enumerate(DEPARTMENTS):
            with self.subTest(department=name):
                self.press(pg.K_1 + i)
                self.assertEqual(self.book.factory.department, i)
                self.book.draw(self.surface, (-1, -1))

        hire = c.factory_plan("hire", 2, 2)
        self.press(pg.K_3, pg.K_LEFT, pg.K_RETURN, pg.K_ESCAPE)
        self.assertEqual(c.funds, funds)
        self.press(pg.K_RETURN, pg.K_RETURN)
        self.assertEqual(c.factory.teams[2].staff[2], original_staff + 1)
        self.assertEqual(c.funds, funds - hire.cost)
        self.assertEqual(c.factory.annual, annual + 3)

        upgrade = c.factory_plan("upgrade", 1)
        self.press(pg.K_TAB, pg.K_2, pg.K_RETURN, pg.K_RETURN)
        self.assertEqual(c.factory.levels[1], 1)
        self.assertGreater(c.factory.rate(2), original_rate)
        self.assertEqual(c.factory.annual, annual + 4)
        self.assertEqual(c.reserved, reserves + c.factory.annual - annual)
        self.assertEqual(c.available, funds - hire.cost - upgrade.cost - c.reserved)

        self.press(pg.K_ESCAPE, pg.K_RETURN)
        self.assertEqual(self.book.page, "register")
        self.press(pg.K_RETURN, pg.K_ESCAPE, pg.K_v, pg.K_F7, pg.K_n, pg.K_RIGHT)
        self.assertEqual(self.book.page, "parts")
        order = self.book.parts.order
        self.assertEqual(order.method, 1)
        due = c.parts.eta(c, order)
        self.assertGreater(due, 2)
        available = c.available
        self.press(pg.K_RETURN)
        self.assertEqual(c.available, available - order.cost)
        self.assertEqual(c.due_round(PRODUCTION[0]), due)
        self.assertEqual(Career.load(self.book.path).parts.pending(0), order)

        for _ in range(due - 2):
            result(c)
            self.assertEqual(c.parts.pending(0), order)
            self.assertTrue(all(part.number != order.number for part in c.parts.rows[0]))
        result(c)
        self.assertIsNone(c.parts.pending(0))
        self.assertEqual(len(c.season.records) + 1, due)
        self.press(pg.K_DOWN)
        part = self.book.parts.part
        self.assertEqual(part.number, order.number)
        self.assertFalse(part.inspected)
        available = c.available
        self.press(pg.K_i)
        self.assertTrue(part.inspected)
        self.assertEqual(c.available, available - CHECK_COST)
        self.assertEqual(Career.load(self.book.path).parts, c.parts)

        knowledge = c.factory.teams[2].knowledge
        while not c.season.complete:
            result(c)
        self.press(pg.K_ESCAPE, pg.K_ESCAPE, pg.K_RETURN)
        self.assertEqual(self.book.page, "close")
        self.press(pg.K_RETURN)
        loaded = Career.load(self.book.path)
        self.assertEqual(loaded.year, 1968)
        self.assertTrue(loaded.winter)
        self.assertEqual(loaded.factory, c.factory)
        self.assertEqual(loaded.factory.teams[2].staff[2], original_staff + 1)
        self.assertEqual(loaded.factory.teams[2].knowledge, knowledge)
        self.assertEqual(loaded.factory.levels[1], 1)
        self.assertEqual(loaded.factory.annual, annual + 4)
        self.assertFalse(loaded.factory.jobs)

    def test_research_wings_and_tunnel_run_on_the_prepared_campaign_circuit(self):
        config = configure()
        config.venues[VENUE] = config.venues.pop(config.calendar[0])
        config.calendar[0] = VENUE
        (self.home / "gp1.json").write_text(
            json.dumps({"calendar": config.calendar, "venues": config.venues}), encoding="utf-8",
        )
        course = self.home / "circuits" / f"{VENUE}.png"
        course.parent.mkdir()
        course.write_bytes((ASSETS / "Goldstone.png").read_bytes())
        drainage = pg.Surface(pg.image.load(course).get_size())
        drainage.fill((128, 128, 128))
        pg.image.save(drainage, course.with_suffix(".drainage.png"))

        c = self.start()
        c.world.venues.finance(c, VENUE, "Chicane")
        c.register()
        while not c.season.complete:
            result(c)
        c.advance()
        self.assertEqual(c.season.calendar[0], VENUE)
        self.assertEqual(c.season.register.layouts[VENUE], CHICANE)
        track = c.season.circuit(ASSETS)
        self.assertEqual(track.path, course)
        self.assertEqual(len(track.works_markers), 1)
        self.assertTrue({"kerbs", "drainage"}.issubset(track.layers))

        self.press(pg.K_r, pg.K_3, pg.K_TAB, pg.K_RETURN, pg.K_RETURN)
        funds = c.funds
        self.press(pg.K_t)
        trial = self.book.research.trial
        self.assert_trial_circuit(trial, track)
        # _Run.step bounds each car to 240 simulated seconds. A slow host can
        # take more than 30 wall-clock seconds to finish these two real laps.
        self.assertTrue(trial.run_slice(math.inf))
        wrong_circuit = copy(trial)
        wrong_circuit.track_name = CALENDAR[0]
        with self.assertRaises(ValueError):
            c.research.validate(c, 2, wrong_circuit)
        self.book.update()
        study = c.research.studies[2]
        self.assertEqual(study.test.circuit, 0)
        self.assertEqual(study.test.candidate_ms, round(1000 * trial.fitted.lap))
        self.assertEqual(c.funds, funds - TEST_FEE)
        with patch("downforce.career_pages.text", wraps=text) as drawn:
            self.book.draw(self.surface, (-1, -1))
        self.assertIn(f"{VENUE}   /   Test", [call.args[1] for call in drawn.call_args_list])
        self.assertEqual(Career.load(self.book.path).research, c.research)

        c.aero.commission(c, "aero")
        aero = AeroDesk(ASSETS, self.book)
        self.assertEqual(aero.track, VENUE)
        self.assertIn(VENUE.upper(), [label for _, _, label, *_ in aero.buttons()])
        self.press(pg.K_RIGHT, desk=aero)
        self.assertEqual(aero.track, c.season.calendar[1])
        aero.action("circuit-0")
        self.press(pg.K_t, desk=aero)
        self.assert_trial_circuit(aero.trial, track)
        self.assertTrue(aero.trial.run_slice(math.inf))
        aero.update()
        self.assertEqual(aero.page, "report")

        self.press(pg.K_ESCAPE, pg.K_n, pg.K_RETURN, pg.K_SPACE, pg.K_t, desk=aero)
        self.assert_trial_circuit(aero.trial, track)
        self.assertTrue(aero.trial.run_slice(math.inf))
        aero.update()
        record = aero.tunnel.result
        self.assertEqual(record.track, VENUE)
        self.assertEqual(record.laps, (aero.trial.bare.lap, aero.trial.fitted.lap))
        self.assertEqual(Career.load(self.book.path).tunnel.runs, [record])

        old_save = c.to_dict()
        old_save["tunnel"][0]["track"] = CALENDAR[0]
        legacy_run, = Career._decode(json.dumps(old_save)).tunnel.runs
        self.assertEqual(legacy_run.track, CALENDAR[0])
        self.assertFalse(c.tunnel.current(c, legacy_run))

        for seat in range(2):
            if c.market.seats[seat] is None:
                signed = {deal.driver for deal in c.market.seats if deal}
                driver = next(d for d in c.world.invitation.candidates(c) if d.id not in signed)
                c.sign(seat, driver.id, max(30, driver.ask), 0, 1)
        c.register()
        while not c.season.complete:
            result(c)
        c.advance()
        self.book.save()
        self.assertEqual(Career.load(self.book.path).tunnel.runs, [record])

    def assert_trial_circuit(self, trial, track):
        actual = trial._run.road.track
        self.assertEqual(trial.track_name, VENUE)
        self.assertEqual(actual.path, track.path)
        self.assertEqual(actual.works_markers, track.works_markers)
        self.assertEqual(circuit_key(actual), circuit_key(track))
