"""The pit-wall radio carries current mood reports and advice."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from downforce.radio_clips import KEY_IN, KEY_OUT, SAMPLE_RATE, clip, duration
from downforce.radio_data import MOOD_LINES, RadioCall, TeamRadio


class MindRadioTests(unittest.TestCase):
    def setUp(self):
        self.run = SimpleNamespace(
            qualifying=True,
            elapsed=20.0,
            active={0, 1},
            pace=[1, 1],
            status=["FLY", "FLY"],
            times=[[], []],
            cars=[
                SimpleNamespace(
                    mind=SimpleNamespace(
                        mood="Settled",
                        serial=0,
                        order="quiet",
                        response="",
                        remaining=0,
                    ),
                    physio=SimpleNamespace(fault=""),
                    strikes=[],
                )
                for _ in range(2)
            ],
        )
        self.radio = TeamRadio()
        self.assertIsNone(self.step())

    def step(self, seconds=0.0, muted=False):
        return self.radio.update(self.run, seconds, muted)

    def order(self, order, response="Understood"):
        mind = self.run.cars[0].mind
        mind.serial += 1
        mind.order, mind.response, mind.remaining = order, response, 25
        return self.step()

    def test_stable_changes_appear_once_and_coalesce_during_cooldown(self):
        mind = self.run.cars[0].mind
        mind.mood = "Shaken"
        self.assertIsNone(self.step())
        self.assertIsNone(self.step(0.8))
        mind.mood = "Settled"
        self.assertIsNone(self.step())
        self.assertIsNone(self.step(3))
        mind.mood = "Under pressure"
        self.assertIsNone(self.step())
        call = self.step(2.6)
        self.assertEqual(call.text, "SEVEN, " + MOOD_LINES[mind.mood])
        self.assertEqual(call.delivery, "Under pressure")
        mind.mood = "Overwhelmed"
        self.assertEqual(self.step(0.1), call)
        self.assertIsNone(self.step(5))
        mind.mood = "Hesitant"
        self.assertIsNone(self.step(4))
        self.assertIsNone(self.step(5))
        next_call = self.step(4)
        self.assertEqual(next_call.text, "SEVEN, " + MOOD_LINES[mind.mood])
        self.assertIsNone(self.step(40))

    def test_physical_warning_gets_airtime_before_a_mood_report(self):
        car = self.run.cars[0]
        car.mind.mood = "Shaken"
        self.assertIsNone(self.step())
        car.physio.fault = "Heat stress"
        self.assertEqual(self.step(3).text, "SEVEN, TOO HOT IN HERE.")
        self.assertIsNone(self.step(3.9))
        call = self.step(0.2)
        self.assertEqual(call.text, "SEVEN, " + MOOD_LINES[car.mind.mood])

    def test_explicit_advice_and_driver_reply_use_the_shared_channel(self):
        self.run.cars[0].mind.mood = "Confident"
        for order, line, response, delivery in (
            ("encourage", "YOU CAN DO THIS.", "Understood", "Confident"),
            ("calm", "BREATHE. TAKE YOUR TIME.", "Reluctant", "Hesitant"),
            ("press", "PICK UP THE PACE.", "Understood", "Confident"),
            ("focus", "STAY FOCUSED.", "Understood", "Confident"),
            ("home", "BRING IT HOME.", "Understood", "Confident"),
        ):
            with self.subTest(order=order):
                call = self.order(order, response)
                self.assertEqual(
                    (call.speaker, call.text), ("engineer", "SEVEN, " + line)
                )
                self.assertIsNone(self.step(duration(call) + 0.02))
                reply = self.step(0.18)
                self.assertEqual((reply.speaker, reply.number), ("driver", 7))
                self.assertEqual(reply.delivery, delivery)
                self.assertEqual(
                    reply.text,
                    "UNDERSTOOD." if response == "Understood" else "UH. I WILL TRY.",
                )
                self.assertEqual(reply.serial, call.serial + 1)
                self.assertIsNone(self.step(duration(reply) + 0.18))
                self.step(0.18)

    def test_new_advice_replaces_pending_reply_and_quiet_clears_it(self):
        first = self.order("press")
        self.assertIsNone(self.step(duration(first) + 0.01))
        self.assertIsNone(self.order("calm", "Reluctant"))
        second = self.step(0.2)
        self.assertEqual(second.text, "SEVEN, BREATHE. TAKE YOUR TIME.")
        self.assertIsNone(self.order("quiet", ""))
        self.assertIsNone(self.step(10))

    def test_muted_and_untuned_changes_have_no_radio_history(self):
        side = self.run.cars[0].mind
        side.mood = "Shaken"
        side.order, side.serial, side.remaining = "calm", 1, 20
        self.assertIsNone(self.step(muted=True))
        self.assertIsNone(self.step(5))
        self.radio.cycle()
        self.radio.cycle()
        side.mood = "Confident"
        side.order, side.serial = "encourage", 2
        self.assertIsNone(self.step())
        self.radio.cycle()
        self.radio.cycle()
        self.assertIsNone(self.step(5))

    def test_delivery_changes_pcm_and_keeps_timing_in_sync(self):
        reference = RadioCall("driver", 7, "SEVEN, I CAN HOLD THIS PACE.")
        stressed = replace(reference, delivery="Shaken")
        self.assertGreater(duration(stressed), duration(reference))
        neutral = clip(reference)
        charged = clip(stressed)
        self.assertGreater((neutral[:1800] - charged[:1800]).std(), 0.10)
        for mood, line in MOOD_LINES.items():
            for number in (7, 8):
                with self.subTest(mood=mood, number=number):
                    addressed = f"{'SEVEN' if number == 7 else 'EIGHT'}, {line}"
                    call = RadioCall("driver", number, addressed, delivery=mood)
                    samples = clip(call)
                    self.assertTrue(np.isfinite(samples).all())
                    self.assertGreater(samples.std(), 0.1)
                    self.assertAlmostEqual(
                        duration(call), KEY_IN + len(samples) / SAMPLE_RATE + KEY_OUT
                    )


if __name__ == "__main__":
    unittest.main()
