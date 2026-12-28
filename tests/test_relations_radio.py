"""Relationship events share the pit-wall channel with routine race traffic."""

import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.radio_clips import KEY_IN, KEY_OUT, SAMPLE_RATE, clip, duration
from downforce.radio_data import TeamRadio
from downforce.track import Track

GOLDSTONE = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"


class RelationsRadioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(GOLDSTONE))

    def setUp(self):
        self.gp = GrandPrix(self.practice, 5, 1967, weather="dry")
        self.gp.countdown = 0
        self.gp.race.elapsed = 5
        self.relations = self.gp.relationships = SimpleNamespace(
            serial=[0] * 6, signal=[""] * 6
        )
        self.radio = TeamRadio()
        self.assertIsNone(self.sample())

    def sample(self, seconds=0.04, muted=False):
        return self.radio.update(self.gp, seconds, muted)

    def emit(self, signal, i=0, tactic=None):
        self.relations.signal[i] = signal
        self.relations.serial[i] += 1
        if tactic is not None:
            self.gp.tactics[i] = tactic

    def finish_call(self, call):
        self.assertIsNone(self.sample(duration(call) + 0.01))
        return self.sample(0.18)

    def assert_voiced(self, call):
        pcm = clip(call)
        self.assertIsNotNone(pcm)
        self.assertTrue(np.isfinite(pcm).all())
        self.assertGreater(pcm.std(), 0.10)
        self.assertAlmostEqual(duration(call), KEY_IN + len(pcm) / SAMPLE_RATE + KEY_OUT)

    def test_order_exchanges_replace_automatic_acknowledgements(self):
        exchanges = (
            (
                "refuse_hold",
                0,
                "race",
                "HOLD POSITION.",
                "NO. I AM RACING.",
                "Frustrated",
            ),
            (
                "refuse_yield",
                0,
                "hold",
                "LET EIGHT THROUGH.",
                "I AM STAYING AHEAD.",
                "Frustrated",
            ),
            (
                "loan",
                0,
                "yield",
                "LET EIGHT THROUGH. WE WILL SWAP BACK.",
                "COPY. I WILL MAKE ROOM.",
                "Hesitant",
            ),
            (
                "return",
                1,
                "yield",
                "GIVE SEVEN THE PLACE BACK.",
                "I WILL GIVE IT BACK.",
                "Confident",
            ),
        )
        for signal, i, tactic, order, response, delivery in exchanges:
            with self.subTest(signal=signal):
                self.emit(signal, i, tactic)
                call = self.sample()
                self.assertEqual((call.speaker, call.number), ("engineer", 7 + i))
                self.assertTrue(call.text.endswith(order))
                self.assert_voiced(call)
                reply = self.finish_call(call)
                self.assertEqual((reply.speaker, reply.number), ("driver", 7 + i))
                self.assertEqual((reply.text, reply.delivery), (response, delivery))
                self.assert_voiced(reply)
                self.assertIsNone(self.finish_call(reply))

    def test_refusal_revises_an_instruction_already_on_air(self):
        self.gp.tactics[0] = "hold"
        hold = self.sample()
        self.assertEqual(hold.text, "SEVEN, HOLD POSITION.")
        self.emit("refuse_hold", tactic="race")
        self.assertEqual(self.sample(), hold)
        self.assertEqual(self.finish_call(hold).text, "NO. I AM RACING.")

    def test_a_revised_order_clears_the_old_refusal(self):
        self.emit("refuse_hold")
        self.assertIsNotNone(self.sample())
        self.relations.signal[0] = ""
        self.gp.tactics[0] = "defend"
        call = self.sample()
        self.assertEqual(call.text, "SEVEN, DEFEND POSITION.")
        self.assertEqual(self.finish_call(call).text, "SEVEN. COPY.")

    def test_auto_hold_does_not_cut_off_the_loan_agreement(self):
        self.emit("loan", tactic="yield")
        loan = self.sample()
        self.relations.owed = 1
        self.gp.tactics[0] = "hold"
        self.assertEqual(self.sample(), loan)
        self.assertEqual(self.finish_call(loan).text, "COPY. I WILL MAKE ROOM.")

    def test_outcomes_support_and_rivalry_have_distinct_deliveries(self):
        for signal, line, delivery in (
            ("talk", "WE CAN WORK TOGETHER.", "Reassuring"),
            ("help", "I LET THEM THROUGH.", "Confident"),
            ("rival", "IT IS THEM AGAIN.", "Under pressure"),
            ("kept", "I GOT THE PLACE BACK. THANK YOU.", "Reassuring"),
            ("broken", "WE HAD A DEAL.", "Frustrated"),
        ):
            with self.subTest(signal=signal):
                self.emit(signal, tactic="hold" if signal == "help" else None)
                call = self.sample(9)
                self.assertEqual(
                    (call.speaker, call.text), ("driver", "SEVEN, " + line)
                )
                self.assertEqual(call.delivery, delivery)
                self.assert_voiced(call)
                self.assertIsNone(self.finish_call(call))

    def test_contact_report_replaces_strike_report(self):
        self.emit("clash")
        self.gp.cars[0].strikes = (SimpleNamespace(kind="car", speed=10),)
        call = self.sample()
        self.assertEqual(
            (call.text, call.delivery), ("SEVEN, CONTACT. TOO CLOSE.", "Shaken")
        )
        self.assert_voiced(call)
        self.assertIsNone(self.finish_call(call))
        self.gp.cars[0].strikes = ()
        self.assertIsNone(self.sample(12))

    def test_urgent_warning_interrupts_the_exchange(self):
        self.emit("loan", tactic="yield")
        self.assertIn("SWAP BACK", self.sample().text)
        self.gp.pits.fuel_warning[0] = 2
        warning = self.sample()
        self.assertEqual(warning.text, "SEVEN, FUEL CRITICAL.")
        self.assertIsNone(self.finish_call(warning))

    def test_promise_outcome_can_be_queued_after_the_flag(self):
        self.gp.race.active = ()
        self.gp.race.winner = 0
        self.emit("broken")
        finish = self.sample()
        self.assertEqual(finish.text, "SEVEN, WE WIN.")
        flag = self.sample(duration(finish) + 0.01)
        self.assertEqual(flag.text, "EIGHT, CHEQUERED FLAG.")
        self.assertEqual(self.finish_call(flag).text, "SEVEN, WE HAD A DEAL.")

    def test_classification_reply_once_on_the_right_channel(self):
        self.assertIsNone(self.radio.finish_agreement(self.gp))
        self.emit("broken")
        call = self.radio.finish_agreement(self.gp)
        self.assertEqual(call.text, "SEVEN, WE HAD A DEAL.")
        self.assert_voiced(call)
        self.assertIsNone(self.radio.finish_agreement(self.gp))
        self.radio.cycle()
        self.emit("kept", 1)
        self.assertIsNone(self.radio.finish_agreement(self.gp))

    def test_muted_and_untuned_events_do_not_replay(self):
        self.emit("talk")
        self.assertIsNone(self.sample(muted=True))
        self.radio.cycle()
        self.emit("rival", 1)
        self.assertIsNone(self.sample())
        for _ in range(3):
            self.radio.cycle()
        self.assertIsNone(self.sample(10))

    def test_ordinary_orders_work_without_relationship_data(self):
        del self.gp.relationships
        for tactic, line in (
            ("hold", "HOLD POSITION."),
            ("yield", "LET EIGHT THROUGH."),
            ("defend", "DEFEND POSITION."),
            ("race", "FREE TO RACE."),
        ):
            with self.subTest(tactic=tactic):
                self.gp.tactics[0] = tactic
                order = self.sample()
                self.assertEqual(order.text, "SEVEN, " + line)
                reply = self.finish_call(order)
                self.assertEqual(reply.text, "SEVEN. COPY.")
                self.assertIsNone(self.finish_call(reply))


if __name__ == "__main__":
    unittest.main()
