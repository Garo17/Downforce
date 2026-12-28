"""Long-range exhaust audibility, filtering and live mixer routing."""

import os
import unittest
from itertools import combinations
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide_1989 import Car1989
from downforce.circuit_data import Space
from downforce.distant_audio import DistantCar, DistantEngines
from downforce.engines_1989 import engine_for
from downforce.sound import Motor
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car

RAIL = Listener("trackside", (0, 0, 5), 0)


class DistanceTests(unittest.TestCase):
    def test_installations_have_distinct_spectra_at_matched_revs(self):
        def record(car, spec):
            # Match the actual crank speed after the tachometer mapping.
            fraction = (9000 - spec.idle) / (spec.redline - spec.idle)
            car.rpm = Car.IDLE_RPM + fraction * (Car.REDLINE_RPM - Car.IDLE_RPM)
            car.vx = 52
            source = DistantCar.sample(car, 1, spec)
            self.assertAlmostEqual(source.firing, spec.firing_hz(9000))
            bus = DistantEngines()
            output = np.zeros((9 * 1764, 2))
            for block in np.array_split(output, 9):
                bus.mix(block, 44100, [source], RAIL, None, 0, 1, 1)
            return output[1764:].mean(axis=1)

        def shape(wave):
            spectrum = abs(np.fft.rfft(wave * np.hanning(len(wave))))
            return spectrum / np.linalg.norm(spectrum)

        # Keep source identity, load and position fixed across installations.
        car, mate = Car(0, 240, 0), Car(0, 240, 0)
        spectra = {}
        for number in range(7, 33, 2):
            wave = record(car, engine_for(number))
            np.testing.assert_array_equal(wave, record(mate, engine_for(number + 1)))
            spectra[number] = shape(wave)
        for i, j in combinations(spectra, 2):
            with self.subTest(cars=(i, j)):
                self.assertGreater(np.linalg.norm(spectra[i] - spectra[j]), 0.05)
        first, _, second = EraGrid(1989, False).engines
        a, b = shape(record(car, first)), shape(record(car, second))
        self.assertGreater(np.linalg.norm(a - b), 0.05)

    def test_teammates_at_equal_revs_fire_independently(self):
        # Mirror the pair around the mic with no radial motion. Duplicating
        # one waveform for both cars would give identical left and right ears.
        pair = []
        for x, number in ((-240, 7), (240, 8)):
            car = Car1989(x, 0, 0, number=number)
            car.vy, car.rpm = 55, 9000
            pair.append(DistantCar.sample(car, 1, car.engine_spec))
        bus = DistantEngines()
        output = np.zeros((17640, 2))
        for block in np.array_split(output, 10):
            bus.mix(block, 44100, pair, RAIL, None, 0, 1, 1)
        left, right = output.T
        self.assertGreater((left - right).std(), 0.2 * (left + right).std())

    def test_pipe_returns_and_firing_order_survive_block_boundaries(self):
        car = Car1989(240, 0, 0, number=23)
        car.rpm, car.vx = 9200, 65
        field = [DistantCar.sample(car, 0.85, car.engine_spec)]

        def render(hz, lengths):
            bus = DistantEngines()
            # Give both renders the same first block to fade in.
            bus.mix(np.zeros((hz // 25, 2)), hz, field, RAIL, None, 0, 1, 1)
            blocks = []
            for n in lengths:
                block = np.zeros((n, 2))
                bus.mix(block, hz, field, RAIL, None, 0, 1, 1)
                blocks.append(block)
            return np.concatenate(blocks)

        for hz in (22050, 44100, 48000, 96000):
            # One slice is shorter than a primary pipe's travel time.
            sizes = [round(hz * ms / 1000) for ms in (60, 1, 40, 100)]
            np.testing.assert_allclose(render(hz, sizes), render(hz, [sum(sizes)]), atol=1e-9)

    def render(self, x, vx=52, gas=1, stand=1, hz=44100):
        bus = DistantEngines()
        field = [DistantCar(7, x, 0, vx, 0, 930, gas)]
        output = np.zeros((hz, 2))
        for block in np.array_split(output, 25):
            bus.mix(block, hz, field, RAIL, None, 0, stand, 1)
        return output

    def test_opposite_sides_and_doppler(self):
        def line(x):
            freq = abs(np.fft.rfft(x.mean(axis=1)))
            return freq[700:1400].argmax() + 700

        approach = self.render(-310)
        departure = self.render(310)
        self.assertGreater(approach[:, 0].std(), 2 * approach[:, 1].std())
        self.assertGreater(departure[:, 1].std(), 2 * departure[:, 0].std())
        self.assertAlmostEqual(line(approach), 930 * 343 / (343 - 52), delta=2)
        self.assertAlmostEqual(line(departure), 930 * 343 / (343 + 52), delta=2)

    def test_attenuation_throttle_and_air_loss(self):
        def brightness(wave):
            spectrum = abs(np.fft.rfft(wave.mean(axis=1))) ** 2
            return spectrum[900:].sum() / spectrum[100:600].sum()

        near = self.render(165)
        far = self.render(850)
        self.assertLess(far.std(), 0.45 * near.std())
        self.assertGreater(far.std(), 0.001)
        self.assertLess(brightness(far), 0.3 * brightness(near))
        self.assertGreater(near.std(), 2 * self.render(165, gas=0).std())
        self.assertGreater(near.std(), self.render(165, stand=0).std())
        for distance, speed in ((15, 52), (1850, 52), (200, 0)):
            self.assertFalse(self.render(distance, speed).any())

    def test_pack_carries_over_crowd_and_leaves_room_for_passes(self):
        def field_rms(listener, distance, spacing):
            bus = DistantEngines()
            field = [
                DistantCar(i, -distance - spacing * i, 0, 52, 0, 820 + 9 * i, 1)
                for i in range(26)
            ]
            output = np.zeros((24000, 2))
            car = Car(0, 0, 0)
            for block in np.array_split(output, 15):
                bus.mix(block, 48000, field, listener, car, 0, 1, 1)
            return output.std()

        for listener in (RAIL, Listener("broadcast")):
            # The ambient trim applies equally to scattered and bunched cars.
            far = field_rms(listener, 500, 8)
            bunched = field_rms(listener, 120, 2)
            self.assertAlmostEqual(far, 0.247, delta=0.018)
            self.assertAlmostEqual(bunched, 0.500, delta=0.036)

    def test_compact_pass_crosses_the_rail_while_all_detailed_voices_are_busy(self):
        bus = DistantEngines()
        blocks = []
        for x in range(-90, 91, 3):
            car = DistantCar(20, x, 15, 75, 0, 880, 1, pass_by=1)
            block = np.zeros((1920, 2))
            bus.mix(block, 48000, [car], RAIL, None, 0, 0, 1)
            blocks.append(block)
        self.assertGreater(min(b.std() for b in blocks[1:]), 0.05)
        approach, alongside, away = blocks[24], blocks[30], blocks[36]
        self.assertGreater(approach[:, 0].std(), 2 * approach[:, 1].std())
        self.assertGreater(away[:, 1].std(), 2 * away[:, 0].std())
        self.assertGreater(alongside.std(), 2 * blocks[-1].std())

    def test_disappearing_car_fades_and_exhaust_mute_is_immediate(self):
        for hz in (22050, 44100, 48000, 96000):
            bus = DistantEngines()
            field = [DistantCar(9, -240, 0, 60, 0, 850, 1)]

            def block(cars, ms, gain=1, bus=bus, hz=hz):
                out = np.zeros((round(hz * ms / 1000), 2))
                bus.mix(out, hz, cars, RAIL, None, 0, 1, gain)
                return out

            self.assertTrue(block(field, 40).any())
            self.assertFalse(block(field, 60, 0).any())
            self.assertTrue(block(field, 100).any())
            release = block([], 60)
            self.assertGreater(release[:hz // 50].std(), 2 * release[-hz // 100:].std())
            block([], 40)
            self.assertFalse(block([], 40).any())


class SpectatorTests(unittest.TestCase):
    def test_rail_pass_sounds_the_same_when_following_another_car(self):
        self.enterContext(patch.dict(os.environ, SDL_AUDIODRIVER="dummy"))
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        self.addCleanup(pg.mixer.quit)
        remote = Car1989(400, 0, 0)
        passing = Car1989(-24, 16, 0, number=9)
        passing.vx, passing.rpm, passing.gear = 62, 9200, 5

        def record(focus):
            motor = Motor()
            motor.output = Mock()
            motor.output.get_queue.return_value = None
            traffic = [] if focus is passing else [(passing, 1)]
            blocks = []
            for _ in range(9):
                motor.update(
                    focus, 1, False, traffic=traffic, listener=RAIL, space=Space(),
                    engines={focus: focus.engine_spec, passing: passing.engine_spec},
                    block_ms=40,
                )
                blocks.append(motor.last_block)
            # A new voice takes over 80 ms to reach this mic. The compact
            # exhaust carries the sound until the first wave arrives.
            self.assertGreater(min(b.std() for b in blocks), 500)
            self.assertFalse(motor.distant.previous)
            return np.concatenate(blocks)

        np.testing.assert_array_equal(record(passing), record(remote))

    def test_race_grid_only_heard_at_spectator_mics(self):
        self.enterContext(patch.dict(os.environ, SDL_AUDIODRIVER="dummy"))
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        self.addCleanup(pg.mixer.quit)
        motor = Motor()
        motor.output = Mock()
        motor.output.get_queue.return_value = None
        motor.output.get_busy.return_value = False
        car, rival = Car(0, 0, 0), Car(340, 0, 0)
        rival.vx, rival.rpm = 55, 9000

        def record(mode, traffic, year=1989):
            motor.silence()
            a, b, _ = EraGrid(year, False).engines
            for _ in range(4):
                motor.update(
                    car, 0.6, False, traffic=traffic, listener=Listener(mode),
                    engines={car: a, rival: b}, space=Space(),
                )
            return motor.last_block

        for mode, year in (("cockpit", 1989), ("chase", 1989), ("broadcast", 1990)):
            np.testing.assert_array_equal(record(mode, [], year), record(mode, [(rival, 1)], year))
        self.assertFalse(np.array_equal(record("broadcast", []), record("broadcast", [(rival, 1)])))
        self.assertEqual(set(motor.voices), {car})
        motor.silence()
        self.assertIsNone(motor.distant)
