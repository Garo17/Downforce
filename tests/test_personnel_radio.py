"""Assigned race engineer voices through the team radio and the receiver."""

import unittest
from dataclasses import replace
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.radio_audio import LAYERS, RadioAudio
from downforce.radio_clips import KEY_IN, KEY_OUT, SAMPLE_RATE, clip, duration
from downforce.radio_data import EngineerVoice, RadioCall, TeamRadio
from downforce.strategy import Stop
from downforce.track import Track


class EngineerRadioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        circuit = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"
        cls.practice = Practice(Track(circuit))

    def setUp(self):
        self.gp = GrandPrix(self.practice, 5, 1967, weather="dry")
        self.gp.countdown = 0
        self.gp.race.elapsed = 5
        self.seven = EngineerVoice(4, "Eda Bell", 82, 78)
        self.eight = EngineerVoice(15, "Noel Webb", 48, 42)
        self.gp.personnel = SimpleNamespace(engineers=(self.seven, self.eight))
        self.radio = TeamRadio()
        self.assertIsNone(self.step())

    def step(self, seconds=0.0):
        return self.radio.update(self.gp, seconds)

    def test_report_uses_tuned_car_and_voice_follows_reassignment(self):
        self.radio.cycle()
        self.radio.report(self.gp, 1)
        seven = self.step()
        self.assertEqual((seven.number, seven.engineer), (7, self.seven))
        self.radio.cycle()
        self.radio.report(self.gp, 0)
        eight = self.step()
        self.assertEqual((eight.number, eight.engineer), (8, self.eight))

        self.gp.personnel.engineers = (self.eight, self.seven)
        self.assertEqual(self.step(), eight)
        self.radio.clear()
        self.radio.report(self.gp, 0)
        after_swap = self.step()
        self.assertEqual((after_swap.number, after_swap.engineer), (8, self.seven))
        np.testing.assert_array_equal(
            clip(seven), clip(replace(after_swap, text=seven.text))
        )
        self.assertEqual(
            after_swap, ForkingPickler.loads(ForkingPickler.dumps(after_swap))
        )

    def test_broadcast_driver_and_crew_keep_their_own_voices(self):
        self.gp.weather.rain = 0.4
        broadcast = self.step()
        self.assertEqual((broadcast.number, broadcast.text), (0, "RAIN COMING."))
        self.assertIsNone(broadcast.engineer)
        self.radio.clear()

        self.gp.pits.schedule(0, [Stop(1, 1, 21)])
        order = self.step()
        self.assertEqual(order.engineer, self.seven)
        self.assertIsNone(self.step(duration(order) + 0.02))
        reply = self.step(0.18)
        self.assertEqual((reply.speaker, reply.text), ("driver", "COPY. BOX THIS LAP."))
        self.assertIsNone(reply.engineer)
        self.gp.race.timers[0].laps = 1
        self.gp.pits.crossing(0)
        crew = self.step()
        self.assertEqual(crew.speaker, "crew")
        self.assertIsNone(crew.engineer)

    def test_session_without_personnel_uses_the_default_engineer(self):
        self.gp.personnel = None
        self.gp.set_pace(0, 2)
        self.assertEqual(
            self.step(), RadioCall("engineer", 7, "SEVEN, PUSH NOW.", 3, serial=1)
        )


class EngineerSpeechTests(unittest.TestCase):
    def setUp(self):
        self.call = RadioCall(
            "engineer",
            7,
            "SEVEN, BOX THIS LAP.",
            engineer=EngineerVoice(4, "Eda Bell", 62, 50),
        )

    def test_same_phrase_sounds_distinct_through_the_radio_receiver(self):
        other = replace(self.call, engineer=replace(self.call.engineer, uid=15))
        levels = {layer: float(layer == "engineer") for layer in LAYERS}
        first = np.zeros((24000, 2), dtype="f")
        second = np.zeros_like(first)
        RadioAudio().mix(first, levels, 12000, self.call, "cockpit")
        RadioAudio().mix(second, levels, 12000, other, "cockpit")
        self.assertTrue(np.isfinite(first).all() and np.isfinite(second).all())
        self.assertGreater((first - second).std(), 0.08)
        np.testing.assert_array_equal(
            clip(self.call), clip(replace(self.call, serial=47))
        )

    def test_speech_pacing_tracks_communication_and_urgent_composure(self):
        clear = replace(
            self.call, engineer=replace(self.call.engineer, communication=98)
        )
        rushed = replace(self.call, engineer=replace(self.call.engineer, composure=20))
        calm = replace(self.call, engineer=replace(self.call.engineer, composure=94))
        self.assertGreater(duration(clear), duration(self.call))
        self.assertEqual(duration(rushed), duration(calm))
        self.assertLess(
            duration(replace(rushed, priority=4)), duration(replace(calm, priority=4))
        )
        for call in (
            self.call,
            clear,
            replace(rushed, priority=4),
            replace(calm, priority=4),
        ):
            self.assertAlmostEqual(
                duration(call), KEY_IN + len(clip(call)) / SAMPLE_RATE + KEY_OUT
            )
