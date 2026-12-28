"""Full-field timing, camera selection and audio as drivers retire."""

import os
import unittest
from unittest.mock import patch

import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide import CIRCUIT
from downforce.adelaide_gp import AdelaideGP
from downforce.circuit_data import circuit_inputs
from downforce.contact_data import Strike
from downforce.crowd_data import driving_crowd
from downforce.draw import H, W, font, text
from downforce.drive import DT
from downforce.pit_board_data import sample
from downforce.track import Track


class GridSpectatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(
            patch.dict(
                os.environ,
                SDL_VIDEODRIVER="dummy",
                SDL_AUDIODRIVER="dummy",
                DOWNFORCE_SOFTWARE="1",
            )
        )
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.screen = pg.display.set_mode((W, H))
        cls.session = AdelaideGP(Track(CIRCUIT))
        cls.addClassCleanup(cls.session.close)

    def setUp(self):
        self.session.reset()
        self.session.follow(0)

    def test_retirement_switches_car_and_dispatches_once(self):
        s = self.session
        s.countdown = 0
        s.race.retire(0, "Engine failure")
        s.tick(DT, 0, 0, 0)
        self.assertEqual(s.elapsed, s.race.elapsed)
        self.assertEqual(s.focus, s.race.order[0])
        self.assertIs(s.car, s.cars[s.focus])
        self.assertIs(s.pilot, s.race.pilots[s.focus])
        self.assertNotIn(0, dict(s.field()))
        self.assertIn("07", s.notice)
        self.assertGreater(s.ttl, 0)
        s.tick(DT * 3, 0, 0, 0)
        self.assertEqual(len(s.rescue.calls), 1)
        self.assertTrue(next(iter(s.rescue.calls.values())).fire)
        self.assertEqual(len(s.hazards), 1)
        s.reset()
        self.assertFalse(s.hazards or s.rescue.calls or s.race.retired)
        self.assertEqual(len(dict(s.field())), 26)

    def test_camera_wraps_and_boards_skip_retired_cars(self):
        s = self.session
        a, b, c, *others = s.race.order
        s.race.retire(b, "Stranded")
        s.follow(a)
        s.key(pg.K_RIGHTBRACKET)
        self.assertEqual(s.focus, c)
        s.key(pg.K_LEFTBRACKET)
        s.key(pg.K_LEFT)
        self.assertEqual(s.focus, others[-1])
        s.key(pg.K_RIGHT)
        self.assertEqual(s.focus, a)
        boards = {board.number - 7: board for board in sample(s.race)}
        self.assertNotIn(b, boards)
        self.assertEqual((boards[a].behind, boards[c].ahead), ("16M", "16M"))
        self.assertEqual(boards[c].position, 2)

    def test_retired_car_silent_at_both_near_and_distant_microphones(self):
        s = self.session
        index = s.race.order[12]
        retired = s.cars[index]
        listener = Listener("trackside", (retired.x, retired.y, 3))
        self.assertIn(retired, dict(s.nearby(listener)))
        s.race.retire(index, "Accident")
        self.assertNotIn(retired, dict(s.nearby(listener)))
        self.assertNotIn(retired, s.engine_switches())
        s.countdown = 0
        retired.strikes = (Strike("wall", 25, 0, "front", "left"),)
        self.assertFalse(driving_crowd(s, listener).event)
        inputs = circuit_inputs(s, listener, s.car, {s.car: s.team_engine})
        self.assertEqual(len(inputs["distant"]), 24)
        self.assertNotIn(id(retired), [source.identity for source in inputs["distant"]])

    def test_reason_on_tower_and_no_winner_sheet(self):
        s = self.session
        last = s.race.order[-1]
        s.race.retire(last, "Accident")
        s.follow(s.race.order[-2])
        with patch("downforce.adelaide_gp.text", wraps=text) as labels:
            s._tower(self.screen)
            self.assertIn("OUT CRASH", [call.args[1] for call in labels.call_args_list])
        for i in s.race.active:
            s.race.retire(i, "Stranded")
        self.assertFalse(sample(s.race))
        s.key(pg.K_RIGHT)
        s.draw(self.screen, False)
        with patch("downforce.adelaide_gp.text", wraps=text) as labels:
            s.classification(self.screen)
        values = [call.args[1] for call in labels.call_args_list]
        self.assertTrue(any("NO FINISHERS" in value for value in values))
        self.assertEqual(values.count("DNF CRASH"), 1)
        self.assertEqual(values.count("DNF STUCK"), 25)
