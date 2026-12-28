"""The 1989 engines at the driver's ear and through a fixed virtual rail."""

import math
import os
import unittest
from dataclasses import replace
from itertools import combinations
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide_1989 import ENGINE, Car1989
from downforce.circuit_data import Space
from downforce.engine_audio import Engine
from downforce.engine_specs import ENGINES
from downforce.engines_1989 import engine_for
from downforce.sound import Motor
from downforce.turbo_era import EraGrid


def band(wave, low, high):
    freq = np.fft.rfftfreq(len(wave), 1 / 44100)
    power = np.abs(np.fft.rfft(wave, axis=0)) ** 2
    return power[(freq >= low) & (freq < high)].sum()


class PressureTests(unittest.TestCase):
    def test_installations_sound_different_at_matched_revs_and_level(self):
        # Equal seed, load and crank speed. Discard the initial transient
        # and compare spectral shape so a gain or phase change cannot pass.
        car = Car1989(0, 0, 0)
        car.rpm, car.gear = 9000, 5
        specs = {n: engine_for(n) for n in range(7, 33, 2)}
        for exterior in (False, True):
            spectra = {}
            for number, spec in specs.items():
                engine = Engine(7, spec)
                engine.df89_exterior = exterior
                blocks = []
                for _ in range(9):
                    a, b, intake, _ = engine.render(car, 1, 1764, 44100)
                    blocks.append(engine.exhaust_1989(a, b) + (0 if exterior else 0.65 * intake))
                wave = np.concatenate(blocks[1:])
                spectrum = np.abs(np.fft.rfft(wave * np.hanning(len(wave))))
                spectra[number] = spectrum / np.linalg.norm(spectrum)
            for i, j in combinations(specs, 2):
                with self.subTest(cars=(i, j), exterior=exterior):
                    self.assertGreater(np.linalg.norm(spectra[i] - spectra[j]), 0.05)

    def test_blip_builds_and_releases_without_changing_firing_time(self):
        for spec in (ENGINE, *EraGrid(1989, False).engines[:2]):
            for hz, ms in ((22050, 40), (44100, 60), (48000, 100)):
                with self.subTest(spec=spec.code, hz=hz):
                    car = Car1989(0, 0, 0)
                    car.gear, car.rpm = 4, 0.70 * spec.redline
                    ordinary = Engine(7, replace(spec, voice_1989=False))
                    current = Engine(7, spec)
                    n = round(hz * ms / 1000)
                    for engine in (ordinary, current):
                        engine.render(car, 0, n, hz)
                    car.gear = 3
                    for engine in (ordinary, current):
                        engine.render(car, 0, n, hz)
                    self.assertGreater(current.load, ordinary.load + 0.18)
                    for _ in range(5):
                        for engine in (ordinary, current):
                            layers = engine.render(car, 0, n, hz)
                            self.assertTrue(np.isfinite(layers).all())
                    self.assertLess(current.load, 0.01)
                    self.assertEqual(current.fired, ordinary.fired)
                    self.assertEqual(current.crank, ordinary.crank)


class ExteriorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        cls.addClassCleanup(pg.mixer.quit)

    def render(self, mode, x=0, heading=0, spec=ENGINE, mute=False, gas=1):
        car = Car1989(0, 0, heading)
        car.rpm, car.gear = 9620, 6
        motor = Motor()
        motor.output = Mock()
        motor.output.get_queue.return_value = None
        if mute:
            motor.levels = dict.fromkeys(motor.levels, 0.0)
        mic = Listener(mode, (x, 16, 5), 0) if mode == "trackside" else Listener(mode)
        blocks = []
        for _ in range(12):
            motor.update(car, gas, False, engines={car: spec}, listener=mic, space=Space())
            blocks.append(motor.last_block)
        # Let the pressure wave reach the microphone before measuring it.
        return np.concatenate(blocks[5:]).astype(float)

    def test_exhaust_bite_builds_with_throttle_at_fixed_revs(self):
        def bite(wave):
            # Compare the upper harmonics to the firing note in mono. A
            # gain increase or wider stereo image alone cannot raise this.
            mono = wave.mean(axis=1) * np.hanning(len(wave))
            return band(mono, 1800, 4800) / band(mono, 650, 1500)

        for number in (7, 9, 11):
            for mode in ("cockpit", "chase"):
                with self.subTest(car=number, mode=mode):
                    spec = engine_for(number)
                    light = self.render(mode, spec=spec, gas=0.25)
                    full = self.render(mode, spec=spec)
                    self.assertGreater(bite(full), 1.8 * bite(light))

    def test_rear_projection_follows_the_exhaust_and_falls_with_range(self):
        front = self.render("trackside", 26)
        rear = self.render("trackside", -26)
        turned = self.render("trackside", 26, math.pi)
        self.assertGreater(rear.std(), 1.45 * front.std())
        self.assertAlmostEqual(turned.std(), rear.std(), delta=0.01 * rear.std())
        self.assertLess(self.render("trackside", -65).std(), 0.6 * rear.std())
        self.assertFalse(self.render("trackside", -26, mute=True).any())

    def test_exterior_preserves_low_orders_and_valve_detail(self):
        for mode in ("trackside", "chase", "broadcast"):
            with self.subTest(mode=mode):
                # Compare to the same crank, pipes and RPM through the
                # ordinary microphones, including the same propagation.
                ordinary = self.render(mode, spec=replace(ENGINE, voice_1989=False))
                wave = self.render(mode)
                for bounds in ((35, 310), (2500, 5600)):
                    self.assertGreater(band(wave, *bounds), 1.6 * band(ordinary, *bounds))
                self.assertLess(abs(wave).max(), 0.8 * 32768)

    def test_cockpit_growl_survives_level_matching_and_mono(self):
        def body(x):
            return band(x, 90, 620) / band(x, 650, 2200)

        for spec in (ENGINE, *EraGrid(1989, False).engines[:2]):
            with self.subTest(spec=spec.code, redline=spec.redline):
                ordinary = self.render("cockpit", spec=replace(spec, voice_1989=False))
                wave = self.render("cockpit", spec=spec)
                self.assertGreater(body(wave), 1.55 * body(ordinary))
                self.assertGreater(wave.mean(axis=1).std(), 0.8 * wave.std())
                self.assertLess(abs(wave).max(), 0.8 * 32768)
                self.assertFalse(self.render("cockpit", spec=spec, mute=True).any())

    def test_stock_and_later_engines_bypass_the_1989_mix(self):
        for spec in (ENGINES["V10"], *EraGrid(1990, False).engines[:2]):
            for mode in ("cockpit", "trackside"):
                with patch("downforce.sound.is_1989", return_value=False):
                    original = self.render(mode, -20, spec=spec)
                np.testing.assert_array_equal(original, self.render(mode, -20, spec=spec))
