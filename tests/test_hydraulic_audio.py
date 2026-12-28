"""Hydraulic effects follow pressure, shaft speed and the car's mechanics fader."""

import unittest
from dataclasses import asdict, replace
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from downforce.audio_stream import _Reading
from downforce.hydraulic_audio import HydraulicAudio, HydraulicReading
from downforce.sound import Motor, _Voice
from downforce.vehicle import Car
from downforce.wheel_data import Condition

HZ = 44100
FRAMES = 1764
PUMP = HydraulicReading(
    powered=True, assisted=True, mode=0, pressure=135.0, target=140.0, fluid=1.0,
    temperature=76.0, leak=0.0, rate=0.0, wear=0.0, accumulator=0.0, reserve=0.95,
    flow=0.8, relief=0.0, actuation=0.0, rpm=6000.0, brake_leak=(0.0, 0.0),
    brake_pressure=(0.0, 0.0),
)
PEDAL = replace(PUMP, powered=False, assisted=False, pressure=38, target=0, flow=0)


def _wave(reading, frames=FRAMES):
    return HydraulicAudio(64).render(reading, frames, HZ)


class HydraulicSoundTests(unittest.TestCase):
    def test_pump_pitch_follows_engine_and_doppler(self):
        for rpm, pitch in ((2400, 1.0), (6000, 0.84), (12000, 1.18)):
            with self.subTest(rpm=rpm, pitch=pitch):
                frames = HZ // 2
                wave = HydraulicAudio(64).render(replace(PUMP, rpm=rpm), frames, HZ, pitch)
                spectrum = abs(np.fft.rfft(wave * np.hanning(frames)))
                peak = np.argmax(spectrum) * HZ / frames
                self.assertAlmostEqual(peak, 11 * 0.76 * rpm * pitch / 60, delta=1.0)

    def test_pressure_and_flow_load_the_pump(self):
        unloaded = replace(PUMP, pressure=32, flow=0.8)
        charging = replace(PUMP, flow=8)
        self.assertGreater(_wave(PUMP).std(), 1.5 * _wave(unloaded).std())
        self.assertGreater(_wave(charging).std(), 1.5 * _wave(PUMP).std())
        for reading in (None, PEDAL, replace(PUMP, mode=2), replace(PUMP, rpm=0)):
            with self.subTest(reading=reading):
                self.assertFalse(_wave(reading).any())
        self.assertEqual(_wave(PUMP, 0).shape, (0,))

    def test_cavitation_and_relief_have_broadband_energy(self):
        def noise(wave):
            bins = np.fft.rfftfreq(len(wave), d=1 / HZ)
            spectrum = np.fft.rfft(wave * np.hanning(len(wave)))
            return np.linalg.norm(spectrum[bins > 5000])

        dry = replace(PUMP, pressure=44, fluid=0.22, wear=0.65, temperature=122)
        bypass = replace(PUMP, relief=0.9)
        background = noise(_wave(PUMP))
        self.assertGreater(noise(_wave(dry)), background * 30)
        self.assertGreater(noise(_wave(bypass)), background * 30)

    def test_a_leaking_clutch_or_brake_line_needs_pressure_to_hiss(self):
        clutch = replace(PEDAL, leak=0.55, rate=1.5)
        front = replace(PEDAL, brake_leak=(0.65, 0), brake_pressure=(64, 0))
        rear = replace(PEDAL, brake_leak=(0, 0.7), brake_pressure=(0, 53))
        for reading in (clutch, front, rear):
            with self.subTest(reading=reading):
                self.assertGreater(_wave(reading).std(), 0.006)
                self.assertFalse(_wave(replace(reading, pressure=0, brake_pressure=(0, 0))).any())

    def test_actuator_releases_accumulator_pressure_once_per_stroke(self):
        parked = replace(PUMP, rpm=0, flow=0)
        stroke = replace(parked, actuation=0.86)
        audio = HydraulicAudio(64)
        self.assertFalse(audio.render(parked, FRAMES, HZ).any())
        press = audio.render(stroke, 3 * FRAMES, HZ)
        self.assertGreater(abs(press).max(), 0.016)
        self.assertFalse(audio.render(stroke, FRAMES, HZ).any())
        self.assertFalse(audio.render(replace(stroke, actuation=0.51), FRAMES, HZ).any())
        np.testing.assert_allclose(audio.render(stroke, FRAMES, HZ), press[:FRAMES], atol=1e-12)
        audio.render(parked, FRAMES, HZ)
        weak = audio.render(replace(stroke, accumulator=0.75, reserve=0.25), FRAMES, HZ)
        self.assertGreater(abs(weak).max(), abs(press).max() * 1.8)
        self.assertGreater(abs(press).max(), 1.8 * abs(_wave(replace(stroke, assisted=False))).max())
        np.testing.assert_array_equal(_wave(replace(stroke, mode=2)), press[:FRAMES])
        self.assertFalse(_wave(replace(PEDAL, actuation=0.86)).any())

    def test_phase_noise_and_valve_tail_cross_arbitrary_block_boundaries(self):
        reading = replace(PUMP, fluid=0.38, relief=0.33, leak=0.5, rate=2.7, actuation=0.64)
        audio = HydraulicAudio(64)
        sizes = (1, 1693, 29, 2304, 71, 3003)
        split = np.concatenate([audio.render(reading, size, HZ, 1.12) for size in sizes])
        whole = HydraulicAudio(64).render(reading, sum(sizes), HZ, 1.12)
        np.testing.assert_allclose(split, whole, atol=1e-12)

    def test_worker_snapshot_and_live_playback_use_the_mechanics_fader(self):
        car = Car(0, 0, 0)
        car.rpm = PUMP.rpm
        car.hydraulics = SimpleNamespace(**asdict(PUMP))
        car.hydraulics.brake_leak = [0.36, 0.0]
        snapshot = ForkingPickler.loads(ForkingPickler.dumps(_Reading.capture(car)))
        car.hydraulics.brake_leak[0] = 0.9
        self.assertEqual(snapshot.hydraulics, replace(PUMP, brake_leak=(0.36, 0.0)))
        car.hydraulics.brake_leak[0] = 0.36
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
        car.hydraulics = None
        self.assertGreater((mixed - voice(car)).std(), 0.002)
        levels["mechanics"] = 0.0
        np.testing.assert_array_equal(voice(snapshot), voice(car))
