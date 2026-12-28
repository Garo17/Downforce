"""Engine pulse timing, acoustics and mapping to the real-time worker."""

import os
import unittest
from dataclasses import replace
from multiprocessing.reduction import ForkingPickler
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.engine_audio import Engine
from downforce.engine_specs import ENGINES, SPECS, V12, race_engines, rpm_for, tune
from downforce.sound import Motor
from downforce.vehicle import Car


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)
        self.car.rpm = 6000

    def test_each_layout_keeps_time_at_both_ends_of_the_doppler_range(self):
        for spec in SPECS:
            for hz, pitch in ((22050, 0.67), (48000, 1.5)):
                with self.subTest(spec.code, hz=hz):
                    voice = Engine(44, spec)
                    waves = np.hstack(
                        [
                            voice.render(self.car, 0.82, hz // 25, hz, pitch=pitch)
                            for _ in range(25)
                        ]
                    )
                    self.assertEqual(waves.shape, (4, hz))
                    self.assertTrue(np.isfinite(waves).all())
                    self.assertTrue((waves.std(axis=1) > 0.01).all())
                    self.assertAlmostEqual(
                        voice.fired, 50 * spec.cylinders * pitch, delta=4
                    )
                    self.assertTrue(0 <= voice.crank < spec.cylinders)
                    self.assertEqual(
                        np.array_equal(*waves[:2]), len(spec.collectors) == 1
                    )

    def test_odd_fire_uses_actual_angles_across_block_and_cycle_boundaries(self):
        spec = ENGINES["V6"]
        voice = Engine(7, spec)
        voice.crank = 0.0
        # At 6,000 rpm and 36 kHz one degree takes exactly one sample.
        # Stop a degree on either side of each expected ignition.
        with patch.object(voice, "rng") as rng:
            rng.normal.return_value = 0
            rng.random.side_effect = lambda size: np.full(size, 0.5)
            rng.standard_normal.side_effect = np.zeros
            last = 0
            for count, target in enumerate((90, 240, 330, 480, 570, 720, 810)):
                voice.render(self.car, 0.9, target - last - 1, 36000)
                self.assertEqual(voice.fired, count)
                voice.render(self.car, 0.9, 2, 36000)
                self.assertEqual(voice.fired, count + 1)
                last = target + 1

    def test_order_routes_real_pulses_to_different_collectors(self):
        spec = ENGINES["V8"]
        self.assertEqual(
            tuple(spec.banks[j - 1] for j in spec.order), (0, 1, 1, 0, 1, 0, 0, 1)
        )
        swapped = replace(spec, order=(8, 1, *spec.order[2:]))
        left = Engine(9, spec)
        right = Engine(9, swapped)
        for voice, loud in ((left, 0), (right, 1)):
            voice.crank = 7.95
            # Just the first exhaust event can arrive in this block.
            with patch.object(voice, "rng") as rng:
                rng.normal.return_value = 0
                rng.random.side_effect = lambda size: np.full(size, 0.5)
                rng.standard_normal.side_effect = np.zeros
                parts = voice.render(self.car, 1.0, 106, 44100)
            self.assertGreater(np.max(np.abs(parts[loud])), 0.1)
            self.assertLess(np.max(np.abs(parts[1 - loud])), 1e-9)

    def test_independent_acoustic_controls_have_separate_effects(self):
        def record(spec):
            engine = Engine(13, spec)
            return np.hstack(
                [engine.render(self.car, 1.0, 1764, 44100) for _ in range(4)]
            )

        original = record(V12)
        header = record(tune(V12, 3.0, V12.redline, 1.3))
        self.assertGreater((header[:2] - original[:2]).std(), 0.05)
        np.testing.assert_array_equal(header[2:], original[2:])
        larger = record(tune(V12, 4.5, V12.redline, 1.0))
        self.assertGreater((larger[2] - original[2]).std(), 0.05)
        self.assertEqual(V12.litres, 3.0)
        self.car.rpm = 8000
        regular = record(V12)
        reduced = record(tune(V12, 3.0, 8000, 1.0))
        self.assertLess(reduced[:2].std(), regular[:2].std() * 0.95)
        np.testing.assert_array_equal(reduced[2], regular[2])

    def test_same_cylinder_count_distinct_fingerprints(self):
        def signature(code):
            voice = Engine(17, ENGINES[code])
            blocks = [voice.render(self.car, 0.72, 1764, 44100) for _ in range(10)]
            a, b, *_ = np.hstack(blocks)
            return np.abs(np.fft.rfft(a * 0.67 + b * 0.33))

        for first, second in (("I6", "V6"), ("V12", "F12")):
            x, y = signature(first), signature(second)
            self.assertLess(np.corrcoef(x, y)[0, 1], 0.94)

    def test_guardrails_and_tachometer_endpoints(self):
        for spec in SPECS:
            self.assertEqual(rpm_for(spec, Car.IDLE_RPM), spec.idle)
            self.assertEqual(rpm_for(spec, Car.REDLINE_RPM), spec.redline)
            self.assertEqual(rpm_for(spec, 6150), (spec.idle + spec.redline) / 2)
        with self.assertRaises(ValueError):
            replace(V12, order=(1,) * 12)
        with self.assertRaises(ValueError):
            replace(V12, angles=(0,) * 12)
        with self.assertRaises(ValueError):
            tune(V12, 3.0, 17000, 0.0)


class EngineRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        cls.addClassCleanup(pg.mixer.quit)

    def setUp(self):
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None
        self.cars = [Car(i * 3, 0, 0) for i in range(6)]
        for car in self.cars:
            car.rpm = 6000

    def test_worker_receives_per_car_specs_and_preserves_voice_when_focus_changes(self):
        motor = self.motor
        cars = self.cars
        fitted = tune(ENGINES["H16"], 3.2, 11700, 0.76)
        configs = race_engines(cars, range(6), fitted)
        # Intercept a normal worker message and run it on the real mixer.
        live = LiveAudio.__new__(LiveAudio)
        live.local, live.levels, live.pipe = None, motor.levels, Mock()
        previous = {}
        for i in (0, 4):
            live.update(
                cars[i],
                0.9,
                False,
                cars[i + 1],
                0.86,
                engines=configs,
                traffic=tuple(
                    (car, 0.93) for car in cars if car not in cars[i : i + 2]
                ),
                listener=Listener("chase"),
            )
            (message,) = live.pipe.send.call_args.args
            args, kwargs, _ = ForkingPickler.loads(ForkingPickler.dumps(message))
            motor.update(*args, **kwargs)
            voices = {reading.identity: v for reading, v in motor.voices.items()}
            self.assertEqual(len(voices), 6)
            if previous:
                self.assertEqual(voices, previous)
            for car, spec in configs.items():
                engine = voices[id(car)].engine
                self.assertEqual(engine.spec, spec)
                self.assertEqual(engine.rev, rpm_for(spec, 6000))
                self.assertEqual(car.rpm, 6000)
            previous = voices

    def test_workshop_keeps_actual_rpm_and_blends_a_change_under_load(self):
        car = self.cars[0]
        motor = self.motor
        for spec in SPECS:
            motor.update(car, 0.72, False, bench=True, engines={car: spec})
            voice = motor.voices[car]
            self.assertEqual(voice.engine.spec, spec)
            self.assertEqual(voice.engine.rev, 6000)
            self.assertIsNone(voice.previous)
            self.assertGreater(motor.last_block.std(), 500)
        motor.team_engine = SPECS[0]
        motor.silence()
        self.assertEqual(motor.team_engine, SPECS[0])
