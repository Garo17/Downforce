"""Signal-level checks for the DF-01. No hardware audio device required."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.engine_audio import Engine
from downforce.sound import Motor
from downforce.vehicle import Car


class CylinderTests(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)
        self.car.rpm = 7200

    def test_two_turn_cycle_has_six_firings_per_revolution_at_either_rate(self):
        for hz, pitch in ((44100, 1.0), (22050, 0.83), (48000, 1.22)):
            voice = Engine(3)
            waves = [
                voice.render(self.car, 1, hz // 25, hz, pitch=pitch) for _ in range(25)
            ]
            self.assertAlmostEqual(voice.fired, 720 * pitch, delta=3)
            a, b, intake, mechanics = np.hstack(waves)
            self.assertFalse(np.array_equal(a, b))
            self.assertGreater(np.std(mechanics), 0.01)
            # The intake pulses have a spectral line at the observed firing rate.
            spectrum = np.abs(np.fft.rfft(intake))
            centre = round(720 * pitch)
            line = spectrum[centre - 5 : centre + 6].max()
            self.assertGreater(line, 5 * np.median(spectrum[centre - 50 : centre + 51]))

    def test_a_late_exhaust_pulse_rings_into_the_next_block(self):
        voice = Engine(3)
        voice.crank = 0.0
        # Schedule a firing one sample before the cut. Even the shortest
        # primary delays its arrival until the next block.
        hz, frames = 44100, 1764
        t = np.arange(frames) / hz
        crank = (np.arange(frames) + 1) / frames
        rpm = np.full(frames, hz * 10 / frames)
        args = (rpm, np.ones(frames), t, hz, 0.0, np.ones(frames))
        with patch.object(voice, "rng") as rng:
            rng.standard_normal.return_value = np.zeros((3, frames))
            rng.random.side_effect = lambda size: np.full(size, 0.5)
            first = voice._pulses(crank, *args)
            voice.crank = 1.0
            second = voice._pulses(crank + 1, *args)
        self.assertLess(abs(first).max(), 1e-10)
        self.assertGreater(abs(second[1, :100]).max(), 0.5)
        self.assertLess(abs(second[0]).max(), 1e-10)

    def test_damage_limits_exhaust_but_preserves_the_crank_and_intake(self):
        healthy, damaged = Engine(5), Engine(5)
        a = np.hstack([healthy.render(self.car, 1, 1764, 44100) for _ in range(12)])
        b = np.hstack(
            [damaged.render(self.car, 1, 1764, 44100, 0.95) for _ in range(12)]
        )
        # Misfires break up the regular 720 Hz firing tone. Total energy
        # alone misses the additional noise between harmonics.
        freq = np.fft.rfftfreq(a.shape[1], 1 / 44100)
        line = abs(freq - 720) < 7
        healthy_tone = np.linalg.norm(np.fft.rfft(a[:2])[:, line])
        damaged_tone = np.linalg.norm(np.fft.rfft(b[:2])[:, line])
        self.assertLess(damaged_tone, healthy_tone * 0.85)
        np.testing.assert_array_equal(a[2:], b[2:])
        self.assertEqual(healthy.crank, damaged.crank)

    def test_lift_upshift_and_downshift_are_distinct(self):
        c = self.car
        c.rpm = 9850
        engine = Engine(7)
        engine.render(c, 1, 1764, 44100)
        c.shift(1)
        c.rpm = 7300
        engine.render(c, 1, 1764, 44100)
        self.assertLess(engine.load, 0.15)
        c._shift_time = 0.0
        for _ in range(4):
            engine.render(c, 1, 1764, 44100)
        self.assertGreater(engine.load, 0.9)
        engine.render(c, 0, 1764, 44100)
        self.assertGreater(engine.overrun, 0.2)
        c.shift(-1)
        engine.render(c, 0, 1764, 44100)
        self.assertGreater(engine.load, 0.4)


class FieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        cls.addClassCleanup(pg.mixer.quit)

    def setUp(self):
        self.m = Motor()
        self.m.output = Mock()
        self.m.output.get_queue.return_value = None
        self.m.output.get_busy.return_value = False
        self.cars = [Car(4 * i, 0, 0) for i in range(6)]
        for i, c in enumerate(self.cars):
            c.rpm = 6500 + i * 600
            c.vx = 40 + i

    def test_six_engines_keep_their_phase_on_camera_and_focus_changes(self):
        m, cars = self.m, self.cars
        m.update(cars[0], 1, False, traffic=[(c, 1) for c in cars[1:]])
        previous = m.voices.copy()
        self.assertEqual(len(previous), 6)
        m.update(
            cars[1],
            1,
            False,
            traffic=[(c, 1) for c in cars if c is not cars[1]],
            listener=Listener("trackside", (40, 16, 5)),
            fast=True,
        )
        self.assertEqual(m.voices, previous)
        self.assertEqual(m.last_block.shape, (2646, 2))
        self.assertTrue(all(v.engine.pitch > 1 for v in m.voices.values()))
        self.assertGreater(m.last_block.std(), 1000)
        self.assertLess(abs(m.last_block.astype(float)).max(), 32767)
        m.update(cars[1], 1, False, traffic=[(cars[5], 1)])
        self.assertEqual(set(m.voices), {cars[1], cars[5]})
        self.assertEqual(m.last_block.shape, (1764, 2))
        self.assertIs(m.voices[cars[5]], previous[cars[5]])

    def test_mix_can_isolate_each_component_and_survives_silence(self):
        stems = []
        for enabled in ("exhaust", "intake", "mechanics", None):
            for key in self.m.levels:
                self.m.levels[key] = float(key == enabled)
            self.m.silence()
            self.m.update(
                self.cars[0], 1, False, listener=Listener("chase"), bench=True
            )
            stems.append(self.m.last_block.copy())
        a, b, c, silent = stems
        self.assertFalse(silent.any())
        self.assertEqual(np.linalg.matrix_rank(np.stack([a, b, c]).reshape(3, -1)), 3)
        self.assertGreater(np.std(a[:, 0] - a[:, 1]), 100)
        self.m.silence()
        self.assertIsNone(self.m.last_block)
        self.assertFalse(self.m.voices)
