"""Steering effects follow local rack motion, load and condition."""

import unittest
from dataclasses import FrozenInstanceError, asdict, replace
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from downforce.audio_stream import _Reading
from downforce.sound import Motor, _Voice
from downforce.steering_audio import SteeringAudio, SteeringReading
from downforce.vehicle import Car
from downforce.wheel_data import Condition

HZ = 44100
FRAMES = 1764
TURN = SteeringReading(
    wheel=104.0, angle=9.0, travel=26.0, velocity=78.0, effort=10.0, assist=0.0,
    pressure=0.0, flow=0.0, wear=0.0, servo=0.0, bent=0.0, play=0.15, kick=0.0,
    mode=0,
)
ASSISTED = replace(TURN, mode=2, assist=0.82, pressure=85.0, flow=2.1)
WORN = replace(TURN, wear=0.85, play=2.4)


def _wave(reading, frames=FRAMES, pitch=1.0):
    return SteeringAudio(71).render(reading, frames, HZ, pitch)


class SteeringSoundTests(unittest.TestCase):
    def test_rack_responds_to_motion_and_effort_and_fades_at_rest(self):
        unloaded = replace(TURN, effort=1.0)
        slower = replace(TURN, velocity=18.0)
        bent = replace(TURN, bent=0.85, travel=46.0)
        parked = replace(ASSISTED, velocity=0.0, effort=17.0)
        self.assertGreater(_wave(TURN).std(), 2.0 * _wave(unloaded).std())
        self.assertGreater(_wave(TURN, HZ // 4).std(), 1.6 * _wave(slower, HZ // 4).std())
        self.assertGreater(_wave(bent).std(), 1.8 * _wave(TURN).std())
        self.assertFalse(_wave(parked).any())
        self.assertFalse(_wave(None).any())
        self.assertEqual(_wave(TURN, 0).shape, (0,))

        audio = SteeringAudio(71)
        audio.render(ASSISTED, FRAMES, HZ)
        self.assertGreater(audio.render(parked, FRAMES * 4, HZ).std(), 0.0)
        self.assertFalse(audio.render(parked, FRAMES, HZ).any())

    def test_servo_needs_assist_pressure_and_flow_and_pitch_rises_with_load(self):
        def servo(reading, pitch=1.0):
            manual = replace(reading, mode=0)
            return _wave(reading, HZ // 2, pitch) - _wave(manual, HZ // 2, pitch)

        def peak(wave):
            return np.argmax(np.abs(np.fft.rfft(wave * np.hanning(len(wave))))) * HZ / len(wave)

        loaded = servo(ASSISTED)
        light = servo(replace(ASSISTED, effort=2.0))
        self.assertGreater(loaded.std(), 2.5 * light.std())
        self.assertGreater(peak(loaded), peak(light) + 80.0)
        self.assertAlmostEqual(peak(servo(ASSISTED, 0.85)), peak(loaded) * 0.85, delta=2.0)
        for reading in (
            replace(ASSISTED, assist=0.0), replace(ASSISTED, pressure=0.0),
            replace(ASSISTED, flow=0.0), replace(ASSISTED, velocity=0.0),
        ):
            with self.subTest(reading=reading):
                self.assertFalse(servo(reading).any())

    def test_worn_linkage_knocks_once_on_reversal(self):
        def reversal(reading):
            reversing, steady = SteeringAudio(71), SteeringAudio(71)
            reversing.render(reading, FRAMES, HZ)
            steady.render(reading, FRAMES, HZ)
            backwards = replace(reading, velocity=-reading.velocity)
            return reversing.render(backwards, 3 * FRAMES, HZ) - steady.render(
                reading, 3 * FRAMES, HZ
            )

        self.assertFalse(reversal(TURN).any())
        knock = reversal(WORN)
        self.assertGreater(np.abs(knock[:FRAMES]).max(), 0.035)
        self.assertFalse(knock[2 * FRAMES:].any())

    def test_rack_impact_knocks_at_rest_and_rearms_after_kick_drops(self):
        resting = replace(WORN, velocity=0.0)
        impact = replace(resting, kick=0.83)
        audio = SteeringAudio(71)
        kick = audio.render(impact, 3 * FRAMES, HZ)
        tight = _wave(replace(impact, wear=0.0, play=0.15))
        self.assertGreater(np.abs(kick).max(), 2.5 * np.abs(tight).max())
        self.assertFalse(audio.render(impact, FRAMES, HZ).any())
        self.assertFalse(audio.render(resting, FRAMES, HZ).any())
        np.testing.assert_array_equal(audio.render(impact, FRAMES, HZ), kick[:FRAMES])

    def test_phase_grain_and_knock_tail_cross_worker_block_boundaries(self):
        turning = replace(ASSISTED, kick=0.65)
        audio = SteeringAudio(71)
        sizes = (1, 1693, 29, 2304, 71, 3003)
        split = np.concatenate([audio.render(turning, size, HZ, 1.12) for size in sizes])
        np.testing.assert_allclose(split, _wave(turning, sum(sizes), 1.12), atol=1e-12)

    def test_worker_snapshots_rack_and_uses_the_mechanics_fader(self):
        car = Car(0, 0, 0)
        car.rack = SimpleNamespace(**asdict(ASSISTED))
        snapshot = ForkingPickler.loads(ForkingPickler.dumps(_Reading.capture(car)))
        car.rack.effort = 16.0
        self.assertEqual(snapshot.rack, ASSISTED)
        with self.assertRaises(FrozenInstanceError):
            snapshot.rack.effort = 16.0
        car.rack.effort = ASSISTED.effort

        with patch("pygame.mixer.get_init", return_value=(HZ, 8, 2)):
            levels = dict.fromkeys(Motor().levels, 0.0)

        def voice(source):
            return _Voice(52).render(
                source, 0.8, 0, "cockpit", levels, (1, 1, 1), FRAMES, HZ, True,
                Condition(), False, True, False, False, False, 0,
            )[0]

        levels["mechanics"] = 1.0
        mixed = voice(snapshot)
        np.testing.assert_array_equal(mixed, voice(car))
        car.rack = None
        self.assertIsNone(_Reading.capture(car).rack)
        self.assertGreater((mixed - voice(car)).std(), 0.001)
        levels["mechanics"] = 0.0
        np.testing.assert_array_equal(voice(snapshot), voice(car))
