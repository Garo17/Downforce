"""Crank-synchronised oil pressure symptoms and worker telemetry."""

import unittest
from dataclasses import asdict, replace
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from downforce.audio_stream import _Reading
from downforce.engine_audio import Engine
from downforce.engine_specs import SPECS
from downforce.lubrication_audio import OilReading
from downforce.sound import Motor, _Voice
from downforce.vehicle import Car
from downforce.wheel_data import Condition

NORMAL = OilReading(4.2, 3.5, 0, 0, 0, "")


def waveform(oil, *, rpm=4800, gas=0.8, hz=44100, pitch=1.0):
    """Subtract the same healthy engine to isolate the new mechanics."""
    car = Car(0, 0, 0)
    car.rpm = rpm
    a, b = Engine(19, SPECS[2]), Engine(19, SPECS[2])
    parts = []
    for _ in range(10):
        car.lube = oil
        worn = a.render(car, gas, round(0.04 * hz), hz, pitch=pitch)
        car.lube = None
        clean = b.render(car, gas, round(0.04 * hz), hz, pitch=pitch)
        np.testing.assert_array_equal(worn[:3], clean[:3])
        parts.append(worn[3] - clean[3])
    return np.concatenate(parts)


def peak(samples, hz):
    spectrum = abs(np.fft.rfft(samples * np.hanning(len(samples))))
    return (np.argmax(spectrum[5:]) + 5) * hz / len(samples)


class OilSoundTests(unittest.TestCase):
    def test_nominal_and_unfitted_cars_sound_identical(self):
        self.assertFalse(waveform(NORMAL).any())
        quiet = replace(NORMAL, pump_wear=0.10, bearing_wear=0.06, starvation=0.03)
        self.assertFalse(waveform(quiet).any())

    def test_knock_repeats_on_one_cylinders_firing_stroke(self):
        oil = replace(NORMAL, bearing_wear=0.85)
        for rpm, pitch, hz in ((3600, 0.8, 22050), (4800, 1.0, 44100), (6900, 1.14, 48000)):
            with self.subTest(rpm=rpm, pitch=pitch, hz=hz):
                knocks = waveform(oil, rpm=rpm, hz=hz, pitch=pitch)
                self.assertAlmostEqual(peak(abs(knocks), hz), rpm * pitch / 120, delta=1.6)

    def test_load_oil_film_and_clearance_change_knock(self):
        bad = replace(NORMAL, bearing_wear=0.86)
        loud = waveform(bad).std()
        self.assertGreater(loud, 2 * waveform(bad, gas=0.05).std())
        self.assertGreater(loud, 3 * waveform(replace(NORMAL, bearing_wear=0.36)).std())
        self.assertGreater(waveform(replace(NORMAL, pressure=0.7)).std(), 0.05)
        self.assertGreater(waveform(replace(NORMAL, starvation=0.68)).std(), 0.1)

    def test_worn_pump_mesh_follows_the_crank(self):
        oil = replace(NORMAL, pump_wear=0.92)
        for rpm in (3000, 6300):
            self.assertAlmostEqual(peak(waveform(oil, rpm=rpm), 44100), 5 * rpm / 60, delta=3.0)

    def test_worker_holds_one_reading_and_mixer_uses_the_mechanics_fader(self):
        car = Car(0, 0, 0)
        car.rpm = 6000
        car.lube = SimpleNamespace(**asdict(replace(NORMAL, bearing_wear=0.85)))
        saved = ForkingPickler.loads(ForkingPickler.dumps(_Reading.capture(car)))
        car.lube.bearing_wear = 0
        self.assertEqual(saved.lube.bearing_wear, 0.85)
        with patch("pygame.mixer.get_init", return_value=(44100, 8, 2)):
            levels = dict.fromkeys(Motor().levels, 0.0)

        def voice(source):
            return _Voice(52).render(
                source, 0.82, 0, "cockpit", levels, (1, 1, 1), 1764, 44100, True,
                Condition(), False, False, False, False, False, 0,
            )[0]

        self.assertFalse(voice(saved).any())
        levels["mechanics"] = 1.0
        self.assertGreater((voice(saved) - voice(car)).std(), 0.03)

    def test_repair_drains_resonance_and_seizure_stops_combustion(self):
        car = Car(0, 0, 0)
        car.rpm = 5400
        car.lube = replace(NORMAL, bearing_wear=1, pump_wear=1)
        voice = Engine(56)
        voice.render(car, 0.75, 1764, 44100)
        self.assertIsNotNone(voice.oil_audio)
        car.lube = NORMAL
        for _ in range(8):
            voice.render(car, 0.75, 256, 44100)
        self.assertIsNone(voice.oil_audio)
        car.lube = replace(NORMAL, failure="Engine seizure", pressure=0)
        for _ in range(4):
            wave = voice.render(car, 0.75, 1764, 44100)
        self.assertTrue(voice.stalled)
        self.assertFalse(np.any(wave))
