"""Driver psychology on the pit wall through the weekend and live radio."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import mind_board as board
from downforce import psychology
from downforce.draw import H, W, text
from tests import test_weekend


class MindBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def labels(self):
        with self.app._programme(), patch.object(board, "text", wraps=text) as printed:
            self.assertEqual(board.report(self.d).get_size(), (W, H))
        return [call.args[1] for call in printed.call_args_list]

    def commands(self):
        return {cmd for cmd, *_ in board.buttons(self.d)}

    def test_garage_shortcut_opens_the_1988_pressure_test(self):
        a = self.app
        a.action("garage")
        a.key(pg.K_INSERT)
        self.d = a.desk
        self.assertEqual((a.state, self.d.menu, self.d.era.year), ("gp", "mind", 1988))
        self.assertIsNone(self.d.season)
        self.assertEqual(self.d.mind_setup, psychology.PRESSURE_TEST)
        self.assertEqual(self.commands(), {"mind-close"})
        self.assertTrue(
            any("Press Esc then R to race" in label for label in self.labels())
        )
        a.key(pg.K_ESCAPE)
        a.key(pg.K_r)
        self.assertTrue(a.practice.done.wait(60))
        a.update(0, {})
        self.assertEqual(self.d.phase, "live")

    def test_reports_are_available_in_every_weekend_phase(self):
        d = self.d
        for phase, caption in (
            ("entry", "GRAND PRIX"),
            ("briefing", "FREE PRACTICE"),
            ("timed", "FREE PRACTICE"),
            ("times", "FREE PRACTICE"),
        ):
            with self.subTest(phase=phase):
                self.assertEqual(d.phase, phase)
                self.app.key(pg.K_INSERT)
                self.assertEqual(d.menu, "mind")
                labels = self.labels()
                for label in (
                    caption,
                    "ATTITUDE",
                    "TRACK CUE",
                    "DRIVER RADIO",
                    "ENGINEER'S NOTE",
                ):
                    self.assertIn(label, labels)
                self.assertEqual(self.commands(), {"mind-close"})
                self.assertFalse(board.action(d, "mind-press-0"))
                self.click("mind-close")
            if phase == "entry":
                d.weekend.briefing(False)
            elif phase == "briefing":
                d.weekend.start()
            elif phase == "timed":
                d.weekend.run.finish()
                d.weekend._classify()

    def test_live_radio_targets_each_car_independently(self):
        d = self.d
        d.formation = False
        d.start()
        d.gp.countdown = 0
        d.gp.race.order.reverse()
        self.app.key(pg.K_INSERT)
        self.assertEqual(d.menu, "mind")
        page, rects = board.report(d), []
        for cmd, box, _ in board.buttons(d):
            rect = pg.Rect(box)
            self.assertEqual(rect.collidelist(rects), -1)
            rects.append(rect)
            board.control(page, d, cmd, True)
        self.click("mind-calm-0")
        self.click("mind-focus-1")
        self.assertEqual(
            [psychology.state(d, i).order for i in range(2)], ["calm", "focus"]
        )
        self.assertNotIn("mind-press-0", self.commands())
        self.click("mind-quiet-0")
        self.assertEqual(
            [psychology.state(d, i).order for i in range(2)], ["quiet", "focus"]
        )
        d.gp.race.retire(0)
        self.assertFalse(any(cmd.endswith("-0") for cmd in self.commands()))
        self.assertFalse(board.action(d, "mind-press-0"))
        self.assertIn("RETIRED", self.labels())
        self.assertIn("CHANNEL CLOSED", self.labels())

    def test_radio_and_observations_show_words_without_hidden_values(self):
        example = SimpleNamespace(
            name="Sample Driver",
            mood="On edge",
            cue="Car closing",
            report="Rushed the last corner.",
            quote="He's right on my gearbox.",
            advice="Give him a simple target.",
            order="calm",
            response="Understood",
            remaining=43.21,
            cooldown=11.76,
        )
        with patch.object(psychology, "state", return_value=example):
            labels = self.labels()
        for label in (
            example.mood,
            example.cue,
            example.report,
            f"“{example.quote}”",
            example.advice,
            example.response,
        ):
            self.assertIn(label, labels)
        for label in labels:
            self.assertNotIn("43", label)
            self.assertNotIn("11", label)

    def test_mouse_reaches_psychology_without_hiding_other_buttons(self):
        for stage in ("entry", "live"):
            with self.subTest(phase=stage):
                if stage == "live":
                    self.d.classic = True
                    self.d.start()
                buttons = self.app.buttons()
                box = next(pg.Rect(r) for cmd, r, *_ in buttons if cmd == "mind")
                self.assertFalse([k for k, r, *_ in buttons if k != "mind" and box.colliderect(r)])
                self.click("mind")
                self.assertEqual(self.d.menu, "mind")
                self.click("mind-close")

    def test_first_frame_advice_airs_even_before_the_start(self):
        d = self.d
        d.classic = True
        d.start()
        self.app.key(pg.K_INSERT)
        self.click("mind-press-0")
        self.click("mind-close")
        first = d.radio.update(d.gp, 0.01)
        self.assertEqual(first.text, "SEVEN, PICK UP THE PACE.")
        self.assertEqual(d.gp.cars[1].mind.order, "quiet")

    def test_grid_inherits_last_outing_but_restarts_use_original_grid_state(self):
        d = self.d
        d.classic = True
        d.weekend.briefing(True)
        d.weekend.start()
        q = d.weekend.run
        for i, c in enumerate(q.cars):
            c.mind.confidence = 0.3 + i * 0.1
            c.mind.pressure = 0.9
        q.active.clear()
        d.weekend._classify()
        d.entry_sheet()
        d.start()
        for car, before in zip(d.gp.cars, q.cars, strict=True):
            self.assertEqual(car.mind.confidence, before.mind.confidence)
            self.assertLess(car.mind.pressure, before.mind.pressure)
        d.gp.cars[0].mind.tell("press")
        d.gp.cars[0].mind.incident()
        d.start()
        self.assertEqual(d.gp.cars[0].mind.order, "quiet")
        self.assertEqual(d.gp.cars[0].mind.confidence, 0.3)

