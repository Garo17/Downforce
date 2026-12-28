"""Charging sounds follow the car in both the local and worker mixers."""

import unittest
from dataclasses import asdict, replace
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from downforce.audio_stream import _Reading
from downforce.electrical_audio import ElectricalAudio, ElectricalReading
from downforce.sound import Motor, _Voice
from downforce.vehicle import Car
from downforce.wheel_data import Condition

HZ = 44100
FRAMES = 1764
RUNNING = ElectricalReading(14.2, 26, 0, False, False, 15, 6000)
OFF = ElectricalReading(12.7, 0, 0, False, False, 0, 0)


def peak(wave):
    spectrum = abs(np.fft.rfft(wave * np.hanning(len(wave))))
    return np.argmax(spectrum) * HZ / len(wave)


class ElectricalSoundTests(unittest.TestCase):
    def test_whine_tracks_rpm_and_doppler_and_keeps_phase_between_blocks(self):
        for rpm, pitch in ((3600, 1.0), (6000, 0.84), (9300, 1.22)):
            with self.subTest(rpm=rpm, pitch=pitch):
                reading = replace(RUNNING, rpm=rpm)
                split = ElectricalAudio(14)
                blocks = [split.render(reading, FRAMES, HZ, pitch) for _ in range(10)]
                wave = np.concatenate(blocks)
                full = ElectricalAudio(14).render(reading, len(wave), HZ, pitch)
                np.testing.assert_allclose(wave, full, atol=1e-12)
                self.assertAlmostEqual(peak(wave), 8 * 1.9 * rpm * pitch / 60, delta=1.25)

    def test_demand_strengthens_slipping_belt_and_a_snap_silences_it(self):
        belt = replace(RUNNING, slip=0.63)
        easy = ElectricalAudio(14).render(belt, FRAMES, HZ)
        loaded = ElectricalAudio(14).render(replace(belt, load=55), FRAMES, HZ)
        self.assertGreater(loaded.std(), easy.std() * 1.12)
        self.assertGreater(easy.std(), ElectricalAudio(14).render(RUNNING, FRAMES, HZ).std() * 1.7)
        snapped = replace(belt, slip=1, output=0)
        self.assertFalse(ElectricalAudio(14).render(snapped, FRAMES, HZ).any())
        self.assertFalse(ElectricalAudio(14).render(OFF, FRAMES, HZ).any())
        self.assertFalse(ElectricalAudio(14).render(None, FRAMES, HZ).any())

    def test_charge_relay_plays_once_on_a_contact_edge(self):
        audio = ElectricalAudio(14)
        live = SimpleNamespace(**asdict(OFF))
        audio.render(live, FRAMES, HZ)
        live.isolated = True
        click = audio.render(live, FRAMES, HZ)
        self.assertGreater(abs(click).max(), 0.08)
        self.assertLess(abs(audio.render(live, FRAMES, HZ)).max(), 0.001)
        self.assertFalse(audio.render(live, FRAMES, HZ).any())

        live.voltage = 5.5
        live.cranking = True
        self.assertGreater(abs(audio.render(live, FRAMES, HZ)).max(), 0.15)

    def test_weak_battery_slows_starter_and_adds_a_solenoid_retry(self):
        normal = replace(OFF, voltage=11.1, rpm=270, cranking=True)
        weak = replace(normal, voltage=8.6, rpm=135)

        def steady(reading):
            audio = ElectricalAudio(14)
            audio.render(reading, round(0.25 * HZ), HZ)
            return audio.render(reading, round(0.40 * HZ), HZ)

        good, tired = steady(normal), steady(weak)
        self.assertAlmostEqual(peak(good), 86 * normal.rpm / 60, delta=1.25)
        self.assertAlmostEqual(peak(tired), 86 * weak.rpm / 60, delta=1.25)
        self.assertGreater(good.std(), 1.7 * tired.std())
        self.assertAlmostEqual(peak(steady(replace(weak, rpm=0))), peak(tired), delta=3)
        low = ElectricalAudio(14).render(replace(weak, voltage=7.8, rpm=0), HZ // 4, HZ)
        self.assertGreater(abs(low[round(0.069 * HZ) : round(0.083 * HZ)]).max(), 0.1)
        self.assertLess(abs(low[round(0.05 * HZ) : round(0.069 * HZ)]).max(), 0.001)

    def test_worker_snapshot_uses_existing_mechanics_fader(self):
        car = Car(0, 0, 0)
        car.rpm = RUNNING.rpm
        car.electrical = SimpleNamespace(**asdict(RUNNING))
        snapshot = ForkingPickler.loads(ForkingPickler.dumps(_Reading.capture(car)))
        car.electrical.output = 0
        self.assertEqual(snapshot.electrical, RUNNING)
        car.electrical = None
        with patch("pygame.mixer.get_init", return_value=(HZ, 8, 2)):
            levels = dict.fromkeys(Motor().levels, 0.0)

        def voice(source):
            return _Voice(52).render(
                source, 0.8, 0, "cockpit", levels, (1, 1, 1), FRAMES, HZ, True,
                Condition(), False, True, False, False, False, 0,
            )[0]

        np.testing.assert_array_equal(voice(snapshot), voice(car))
        levels["mechanics"] = 1.0
        self.assertGreater((voice(snapshot) - voice(car)).std(), 0.005)
