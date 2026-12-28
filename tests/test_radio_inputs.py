"""Only current team information reaches the radio, at listening speed."""

import os
import unittest
from dataclasses import FrozenInstanceError
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from unittest.mock import Mock, patch

import pygame as pg

from downforce.draw import font
from downforce.grand_prix import GrandPrix
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.race_save import snapshot
from downforce.radio_clips import duration
from downforce.radio_data import TeamRadio
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track

GOLDSTONE = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"


class RadioInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(GOLDSTONE))

    def setUp(self):
        self.gp = GrandPrix(self.practice, 5, 1967, weather="dry")
        self.gp.countdown = 0
        self.gp.race.elapsed = 5
        self.radio = TeamRadio()
        self.assertIsNone(self.sample())

    def sample(self, seconds=0.04, muted=False):
        return self.radio.update(self.gp, seconds, muted)

    def test_snapshot_safe_half_duplex_and_real_time(self):
        self.gp.set_pace(0, 2)
        before = snapshot(self.gp)
        instruction = self.sample()
        self.assertEqual(instruction.text, "SEVEN, PUSH NOW.")
        self.assertEqual(
            instruction, ForkingPickler.loads(ForkingPickler.dumps(instruction))
        )
        with self.assertRaises(FrozenInstanceError):
            instruction.serial = 0
        self.assertEqual(self.sample(duration(instruction) * 0.9), instruction)
        self.assertIsNone(self.sample(duration(instruction) * 0.11))
        reply = self.sample(0.2)
        self.assertEqual((reply.speaker, reply.number), ("driver", 7))
        self.assertGreater(reply.serial, instruction.serial)
        self.assertEqual(snapshot(self.gp), before)

    def test_fact_based_pit_order_release_and_hold(self):
        gp = self.gp
        gp.pits.schedule(0, [Stop(1, 1, 21)])
        self.assertEqual(self.sample().text, "SEVEN, BOX THIS LAP.")
        self.sample(4)
        self.assertEqual(self.sample(0.2).text, "COPY. BOX THIS LAP.")
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        self.assertEqual(self.sample().text, "SEVEN, PIT CREW READY.")
        visit = gp.pits.visits[0]
        for phase, expected in (
            ("queue", "SEVEN, HOLD."),
            ("out", "GO, GO, GO."),
            ("merge", "SEVEN, HOLD."),
        ):
            visit.phase = phase
            call = self.sample()
            self.assertEqual((call.text, call.speaker), (expected, "crew"))
        gp.pits.visits[0] = None
        self.assertEqual(self.sample().text, "SEVEN, PIT EXIT CLEAR.")

    def test_cancelled_pit_order_cancels_pending_reply(self):
        self.gp.pits.schedule(0, [Stop(1, 1, 14)])
        self.assertIsNotNone(self.sample())
        self.gp.pits.schedule(0, [])
        self.assertIsNone(self.sample())
        self.assertIsNone(self.sample(3))

    def test_warnings_interrupt_chatter_and_do_not_repeat(self):
        self.gp.order(1, "defend")
        self.assertEqual(self.sample().text, "EIGHT, DEFEND POSITION.")
        self.gp.warned[0] = True
        self.assertEqual(self.sample().text, "SEVEN, ENGINE HOT. EASE OFF.")
        self.assertIsNone(self.sample(4))
        self.assertIsNone(self.sample(12))
        self.gp.pits.fuel_warning[1] = 2
        self.assertEqual(self.sample().text, "EIGHT, FUEL CRITICAL.")

    def test_no_rivals_or_muted_history(self):
        self.gp.fastest = (4, 107.3)
        self.gp.warned[3] = True
        self.assertIsNone(self.sample())
        self.gp.fastest = (0, 104.4)
        self.assertEqual(self.sample().text, "SEVEN, FASTEST LAP.")
        self.gp.set_pace(1, 2)
        self.assertIsNone(self.sample(muted=True))
        self.assertIsNone(self.sample())
        self.assertIsNone(TeamRadio().update(self.gp, 0))

    def test_channels_position_report_and_weather(self):
        r = self.radio
        for label in ("07", "08", "OFF", "TEAM"):
            r.cycle()
            self.assertEqual(r.label, label)
            r.report(self.gp, 0)
            call = self.sample()
            if label == "OFF":
                self.assertIsNone(call)
            else:
                self.assertEqual(call.number, 8 if label == "08" else 7)
                self.assertIn("POSITION", call.text)
        r.cycle()
        self.gp.set_pace(1, 2)
        self.assertIsNone(self.sample())
        self.gp.weather.rain = 0.4
        self.assertEqual(self.sample().text, "RAIN COMING.")

    def test_practice_and_qualifying_observe_flying_laps(self):
        for qualifying in (False, True):
            run = TimedRun(self.practice, 1967, qualifying)
            update = self.radio.update
            self.assertEqual(update(run, 0).text, "SEVEN, OUT LAP.")
            run.status[0] = "FLY"
            self.assertEqual(update(run, 0).text, "SEVEN, FLYING LAP.")
            self.radio.clear()
            run.times[0].append(None)
            self.assertEqual(update(run, 0).text, "SEVEN, LAP INVALID.")

    def test_untimed_driver_does_not_receive_a_seeded_position(self):
        run = TimedRun(self.practice, 1967, True)
        self.radio.prepare(run)
        for status, time, expected in [
            ("OUT", None, "OUT LAP."),
            ("FLY", None, "FLYING LAP."),
            ("FLY", 71.1, "POSITION ONE."),
        ]:
            run.status[0], run.best[0] = status, time
            if time:
                run.order = list(range(6))
            self.radio.update(run, 0, muted=True)
            self.radio.report(run, 0)
            self.assertEqual(self.radio.update(run, 0).text, "SEVEN, " + expected)

    def test_orders_replaced_before_acknowledgement(self):
        self.gp.pits.mix(0, 2)
        self.assertEqual(self.sample().text, "SEVEN, RICH MIX.")
        self.gp.pits.mix(0, 0)
        self.assertEqual(self.sample().text, "SEVEN, LEAN MIX.")
        self.sample(4)
        self.assertEqual(self.sample(0.2).text, "SEVEN. COPY.")
        self.assertIsNone(self.sample(3))
        self.assertIsNone(self.sample(1))

    def test_race_finish_and_retirement(self):
        race = self.gp.race
        race.winner = 1
        race.active = (0, 2, 3, 4, 5)
        self.assertEqual(self.sample().text, "EIGHT, WE WIN.")
        race.retire(0)
        self.assertEqual(self.sample().text, "SEVEN, STOP THE CAR.")

    def test_controls_and_caption_follow_the_worker_message(self):
        with patch.dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy"):
            pg.init()
            self.addCleanup(pg.quit)
            self.addCleanup(font.cache_clear)
            dst = pg.display.set_mode((1280, 768))
            desk = PitWall(self.practice, 5, 1967, "dry")
            desk.start()
            motor = Mock()
            desk.update(0, motor, False)
            self.assertEqual(
                motor.update.call_args.kwargs["radio"].text, "RADIO CHECK."
            )
            for k in (pg.K_r, pg.K_i):
                desk.action(desk.key(k))
            desk.update(0, motor, False)
            self.assertEqual(motor.update.call_args.kwargs["radio"], desk.radio.active)
            self.assertEqual(desk.radio.active.number, 7)
            self.assertTrue({"radio", "position"} <= {b[0] for b in desk.buttons()})
            desk.draw(dst, (-1, -1), False)
            desk.action("freeze")
            self.assertIsNone(desk.radio.active)
            desk.action("pace-0-2")
            desk.action("freeze")
            desk.update(0, motor, False)
            self.assertEqual(
                motor.update.call_args.kwargs["radio"].text, "SEVEN, PUSH NOW."
            )
