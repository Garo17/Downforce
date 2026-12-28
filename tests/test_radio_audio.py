"""Recorded speech and the pit wall receiver, including the live mixer."""

import os
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.pit_data import PitState
from downforce.radio_audio import LAYERS, RadioAudio
from downforce.radio_clips import KEY_IN, KEY_OUT, SAMPLE_RATE, clip, duration
from downforce.radio_data import RadioCall
from downforce.sound import Motor
from downforce.vehicle import Car
from tools.render_radio_clips import catalog

BOX = RadioCall("engineer", 7, "SEVEN, BOX THIS LAP.", serial=3)
COPY = RadioCall("driver", 8, "EIGHT. COPY.", serial=4)
GO = RadioCall("crew", 7, "GO, GO, GO.", serial=5)


def block(
    call=BOX, *, layer=None, bus=None, seconds=0.4, hz=44100, mic="chase", world=0.0
):
    out = np.full((round(hz * seconds), 2), world, dtype=float)
    levels = {name: float(name == layer or layer is None) for name in LAYERS}
    (bus or RadioAudio()).mix(out, levels, hz, call, mic)
    return out


class SpeechTests(unittest.TestCase):
    def test_every_scripted_call_has_a_recorded_clip_and_correct_timing(self):
        for (role, text), call in catalog().items():
            with self.subTest(role=role, text=text):
                signal = clip(call)
                self.assertIsNotNone(signal)
                self.assertTrue(np.isfinite(signal).all())
                self.assertGreater(signal.std(), 0.1)
                self.assertAlmostEqual(
                    duration(call), KEY_IN + len(signal) / SAMPLE_RATE + KEY_OUT
                )

    def test_transmission_serial_does_not_change_the_recording(self):
        np.testing.assert_array_equal(
            clip(BOX), clip(replace(BOX, serial=32))
        )

    def test_unrecorded_line_keeps_caption_time_without_keying_or_ducking(self):
        call = replace(BOX, text="UNRECORDED CALL.")
        self.assertIsNone(clip(call))
        self.assertGreater(duration(call), 1)
        np.testing.assert_array_equal(block(call, world=1.0), block(None, world=1.0))

    def test_keying_and_squelch_are_independent_of_speech(self):
        length = duration(COPY)
        speaker = block(COPY, layer="driver", seconds=length)
        carrier = block(COPY, layer="static", seconds=length)
        opening = round(44100 * KEY_IN)
        closing = round(44100 * (length - KEY_OUT))
        self.assertFalse(speaker[:opening].any())
        self.assertFalse(speaker[closing + 1 :].any())
        self.assertGreater(speaker[opening:closing].std(), 0.1)
        self.assertGreater(carrier[:opening].std(), 0.01)
        self.assertGreater(carrier[closing:].std(), 0.01)

    def test_only_transmitting_voice_and_noise_contribute(self):
        for call in (BOX, COPY, GO):
            parts = {k: block(call, layer=k) for k in LAYERS}
            self.assertEqual(
                {k for k, v in parts.items() if v.any()}, {call.speaker, "static"}
            )
            np.testing.assert_allclose(sum(parts.values()), block(call), atol=2e-7)

    def test_driver_headset_centres_voices_on_both_channels(self):
        for call in (BOX, COPY):
            wall = block(call)
            self.assertGreater(
                wall[:, call.number - 7].std(), wall[:, 8 - call.number].std()
            )
            car = block(call, mic="cockpit")
            np.testing.assert_array_equal(car[:, 0], car[:, 1])

    def test_repeated_telemetry_does_not_rekey_until_next_serial(self):
        bus = RadioAudio()
        self.assertTrue(block(bus=bus).any())
        for _ in range(25):
            last = block(bus=bus, seconds=0.1)
        self.assertFalse(last.any())
        self.assertTrue(block(replace(BOX, serial=6), bus=bus).any())

    def test_speech_timing_is_independent_of_block_size(self):
        for hz in (22050, 44100, 48000, 96000):
            bus = RadioAudio()
            separate = np.concatenate(
                [
                    block(bus=bus, seconds=s, hz=hz, layer="engineer")
                    for s in (0.04, 0.1, 0.06, 0.04, 0.06, 0.1)
                ]
            )
            np.testing.assert_allclose(
                separate, block(hz=hz, layer="engineer"), atol=1e-6
            )

    def test_world_recovers_after_cancellation_and_after_the_tail(self):
        bus = RadioAudio()
        dry = block(None, world=1.0)
        combined = block(BOX, bus=bus, world=1.0)
        envelope = combined - block(BOX)
        self.assertLess(envelope[-1, 0], 0.4)
        restore = block(None, bus=bus, world=1.0)
        self.assertAlmostEqual(restore[-1, 0], 1.0)
        np.testing.assert_array_equal(block(None, bus=bus, world=1.0), dry)
        complete = block(BOX, world=1.0, seconds=duration(BOX) + 0.1)
        np.testing.assert_array_equal(complete[-4000:], 1.0)
        np.testing.assert_array_equal(block(BOX, world=1.0, layer="off"), dry)

    def test_interruption_removes_the_previous_voice_immediately(self):
        bus = RadioAudio()
        self.assertTrue(block(BOX, bus=bus, layer="engineer").any())
        self.assertFalse(block(GO, bus=bus, layer="engineer").any())
        self.assertFalse(block(None, bus=bus).any())


class MixerTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        self.addCleanup(env.stop)
        pg.mixer.quit()
        self.addCleanup(pg.mixer.quit)
        self.motor = Motor()
        self.car = Car(0, 0, 0)
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None

    def sample(self, call, **kwargs):
        self.motor.update(self.car, 0, False, radio=call, **kwargs)
        return self.motor.last_block

    def test_full_queue_does_not_consume_call(self):
        self.motor.output.get_queue.return_value = object()
        self.assertIsNone(self.sample(BOX, bench=True))
        self.motor.output.get_queue.return_value = None
        first = self.sample(BOX, bench=True).copy()
        self.assertTrue(first.any())
        self.assertFalse(self.motor.voices)
        self.motor.silence()
        np.testing.assert_array_equal(first, self.sample(BOX, bench=True))
        self.sample(None)
        self.assertIsNone(self.motor.radio.voice)

    def test_pit_entry_keeps_ongoing_transmission_and_mute_clears_it(self):
        self.sample(BOX)
        before = self.motor.radio.offset
        self.sample(BOX, pits=(PitState("in"),))
        self.assertEqual(self.motor.radio.offset, before * 2)
        self.assertFalse(self.motor.voices)
        self.motor.silence()
        self.assertIsNone(self.motor.radio.call)
        self.assertIsNone(self.motor.last_block)

    def test_live_worker_talks_over_normal_race_and_stops(self):
        for name in self.motor.levels:
            self.motor.levels[name] = float(name == "engineer")
        live = LiveAudio(self.motor)
        self.addCleanup(live.close)
        self.assertIsNone(live.local)
        live.update(self.car, 0, False, radio=BOX, listener=Listener("chase"))
        deadline = time.monotonic() + 4
        while not live.last_block.any() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(live.last_block.any())
        live.silence()
        self.assertFalse(any(live.scope))
