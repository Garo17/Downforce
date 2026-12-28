"""Live race captions, historical attribution and pit-wall controls."""

import os
import unittest
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from unittest.mock import Mock, patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.championship import CALENDAR, Season
from downforce.commentary import BOOTH, SLIPS, Commentary
from downforce.commentary_words import NAMES, WORDS
from downforce.draw import font
from downforce.grand_prix import FIELD, GrandPrix
from downforce.market import LAST
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.race_save import snapshot
from downforce.season_book import SeasonBook
from downforce.speech_timing import speech_seconds
from downforce.track import Track
from tests.test_career import finish
from tests.test_championship import race

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


class BoothTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(ASSETS / "Goldstone.png"))

    def setUp(self):
        self.gp = GrandPrix(self.practice, 3, 36, order=range(6))
        self.gp.countdown = 0
        self.gp.race.elapsed = 6
        self.booth = Commentary()
        self.booth.prepare(self.gp)

    def test_start_and_comic_aside_are_real_time_and_read_only(self):
        gp = GrandPrix(self.practice, 3, 1967)
        b = self.booth
        self.assertIsNone(b.update(gp, 1))
        gp.countdown = 0
        line = b.update(gp, 0.1)
        self.assertEqual(line.text, b.lead.opening)
        gp.race.elapsed = 20
        self.assertIs(b.update(gp, 0.5), line)
        before = snapshot(gp)
        joke = b.update(gp, 8)
        self.assertEqual(len(b.slips), 1)
        self.assertEqual(joke.presenter, b.lead)
        self.assertEqual(snapshot(gp), before)
        self.assertLess(len(ForkingPickler.dumps(joke)), 500)
        self.assertEqual(b.update(gp, 13).presenter, b.analyst)
        self.assertEqual(len(b.slips), 1)

    def test_stable_lead_change_and_radio_overrides(self):
        r = self.gp.race
        r.order[:2] = [1, 0]
        self.assertIsNone(self.booth.update(self.gp, 0.1))
        r.elapsed += 0.6
        line = self.booth.update(self.gp, 0.1)
        self.assertIn("Bellini", line.text)
        self.assertIsNone(self.booth.update(self.gp, 0.1, radio=True))
        self.assertIsNone(self.booth.active)
        r.winner = 1
        self.assertIsNone(self.booth.update(self.gp, 0.1, radio=True))
        self.assertIn("Bellini", self.booth.update(self.gp, 5).text)

    def test_analyst_drops_verdict_if_lead_changes_while_speaking(self):
        r = self.gp.race
        r.order[:2] = [1, 0]
        self.booth.update(self.gp, 0.1)
        r.elapsed += 1
        self.assertIn("Bellini", self.booth.update(self.gp, 0.1).text)
        r.order[:2] = [0, 1]
        r.elapsed += 40
        self.assertIsNone(self.booth.update(self.gp, 3))

    def test_stale_pass_dropped_and_last_lap_does_not_replay_on_resume(self):
        r = self.gp.race
        r.order[:2] = [1, 0]
        self.booth.update(self.gp, 0.1, True)
        r.elapsed += 1
        self.booth.update(self.gp, 0.1, True)
        r.order[:2] = [0, 1]
        self.assertIsNone(self.booth.update(self.gp, 0.1))
        r.timers[0].laps = 2
        self.assertIn("final lap", self.booth.update(self.gp, 0.1).text)
        self.assertIsNone(Commentary().update(self.gp, 0.1))

    def test_contact_pits_weather_fastest_and_retirement(self):
        gp = self.gp
        b = self.booth
        gp.incidents[(2, 4)] = 6
        self.assertEqual(b.update(gp, 0.1).text, "Contact between Valli and Duret!")
        gp.race.retire(4)
        self.assertIn("Duret is out", b.update(gp, 0.1).text)
        b.clear()
        gp.pits.visits[5] = object()
        self.assertIn("Perrin", b.update(gp, 0.1).text)
        b.clear()
        gp.weather.rain = 0.3
        self.assertIn("Rain", b.update(gp, 0.1).text)
        b.clear()
        gp.fastest = (2, 40)
        self.assertIn("Valli", b.update(gp, 0.1).text)

    def test_previous_round_and_reversed_podium_rivalry(self):
        s = Season(42)
        s.record(*race(s))
        b = Commentary(s)
        b.prepare(self.gp)
        self.assertIn("Arden won the last race at Goldstone", b._memory([0, 1]))
        s.record(*race(s, (1, 0, 2, 3, 4, 5)))
        b = Commentary(s)
        b.prepare(self.gp)
        b.next_slip = 100
        line = b.update(self.gp, 9)
        self.assertIn("Arden beat Bellini at Goldstone", line.text)
        self.assertIn("Bellini hit back at Aleph Park", line.text)
        self.assertEqual(line.presenter, b.analyst)

    def test_career_book_follows_person_after_team_transfer(self):
        c = Career(1967)
        c.sign(0, 5, 70, 0, 1)
        c.sign(1, 0, 24, 0, 3)
        c.register()
        finish(c)
        c.advance()
        free = next(
            d for d in c.market.active if d.ask == 20 and c.market.seat(d.id) is None
        )
        c.sign(0, free.id, 20, 0, 1)
        c.register()
        book = CareerBook(Path("."), ASSETS)
        book.career, book.season = c, c.season
        with patch.object(SeasonBook, "enter", return_value=Mock()):
            b = book.enter().commentary
        gp = GrandPrix(self.practice, 3, 4, field=c.market.entries)
        b.prepare(gp)
        winner = c.market.seat(5)
        self.assertNotEqual(winner, 0)
        self.assertIn(b.names[winner], b._memory([winner, 1]))
        self.assertIsNone(b._memory([0]))
        b.used.add(f"{b.names[winner]} won the last race at Jasmine.")
        self.assertIn("won here", b._memory([winner]))

    def test_caption_controls_and_radio_are_independent(self):
        with patch.dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy"):
            pg.init()
            self.addCleanup(pg.quit)
            self.addCleanup(font.cache_clear)
            dst = pg.display.set_mode((1280, 768))
            d = PitWall(self.practice, 3, 1967, "dry")
            d.start()
            motor = Mock()
            self.assertIn("commentary", {row[0] for row in d.buttons()})
            self.assertEqual(d.commentary.mode, "TEXT")
            self.assertEqual(d.radio.label, "TEAM")
            d.update(0, motor, True)
            d.gp.countdown = 0
            d.update(0, motor, True)
            self.assertIsNotNone(d.commentary.active)
            d.draw(dst, (-1, -1), True)
            d.action(d.key(pg.K_j))
            self.assertEqual(d.commentary.mode, "OFF")
            self.assertIsNone(d.commentary.active)
            d.gp.fastest = (2, 36)
            d.update(0, motor, True)
            d.action(d.key(pg.K_j))
            self.assertEqual(d.commentary.mode, "TEXT")
            d.gp.race.elapsed = 10
            d.update(0, motor, False)
            self.assertIsNone(d.commentary.active)
            d.gp.fastest = (3, 35)
            d.update(0, motor, False)
            self.assertIn("Rehm", d.commentary.active.text)
            self.assertNotIn("commentary", motor.update.call_args.kwargs)
            radio_call = object()
            with patch.object(d.radio, "update", return_value=radio_call):
                d.update(0, motor, False)
            self.assertIs(motor.update.call_args.kwargs["radio"], radio_call)
            self.assertIsNone(d.commentary.active)
            d.action("freeze")
            self.assertIsNone(d.commentary.active)


class CaptionTimingTests(unittest.TestCase):
    def test_era_presenters_and_pronunciations(self):
        self.assertEqual(
            [Commentary(year=y).lead for y in (1967, 1978, 1989)],
            [pair[0] for pair in BOOTH],
        )
        self.assertEqual(len({p.timing for pair in BOOTH for p in pair}), 6)
        self.assertTrue(
            {s.upper() for s in LAST} | {e.short for e in FIELD} <= NAMES.keys()
        )
        for word in [*NAMES, *WORDS, *[s.replace("_", " ") for s in CALENDAR]]:
            self.assertGreater(speech_seconds(word, BOOTH[0][0].timing), 0)
        for pair in BOOTH:
            for p in pair:
                for phrase in (p.opening, p.move, p.verdict, p.opinion):
                    self.assertGreater(
                        speech_seconds(phrase.format(a="Bellini"), p.timing), 0
                    )
        for lines in SLIPS.values():
            for line in lines:
                self.assertGreater(
                    speech_seconds(line.format(a="Arden", b="Rehm"), BOOTH[0][0].timing),
                    0,
                )
