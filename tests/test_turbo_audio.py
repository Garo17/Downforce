"""Pressure dynamics and sample-level turbo checks using the real voice path."""

import os
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.engine_audio import Engine
from downforce.engine_specs import ENGINES, V12, race_engines
from downforce.sound import Motor
from downforce.turbo_audio import LARGE, LAYERS, RACE, SMALL, Turbo, TurboReading
from downforce.vehicle import Car


def step(rotor, gas=1.0, rpm=0.96, frames=960, hz=24000, pitch=1.0, damage=0.0):
    t = np.arange(1, frames + 1) / hz
    rotor.render(
        np.full(frames, rpm),
        np.full(frames, gas),
        damage,
        np.full(frames, pitch),
        t * 980 * pitch,
        hz,
    )
    return rotor.reading


class PressureTests(unittest.TestCase):
    def test_three_rotors_have_measurably_different_time_to_boost(self):
        times = []
        for spec in (SMALL, RACE, LARGE):
            rotor = Turbo(3, spec)
            readings = [step(rotor) for _ in range(60)]
            times.append(
                next(i for i, x in enumerate(readings) if x.boost > 0.8 * spec.boost)
            )
            self.assertEqual(readings[0].gate, 0)
            self.assertTrue(0.88 * spec.boost < readings[-1].boost <= spec.boost)
            self.assertTrue(0.2 < readings[-1].gate < 1)
            self.assertLessEqual(max(x.rpm for x in readings), spec.max_rpm)
        self.assertLess(times[0], times[1])
        self.assertLess(times[1], times[2])

    def test_low_target_opens_the_bypass_sooner_and_damage_starves_the_rotor(self):
        def run(target, damage):
            rotor = Turbo(7, replace(RACE, boost=target))
            return [step(rotor, damage=damage) for _ in range(60)]

        low, high, damaged = run(0.6, 0), run(2.8, 0), run(2.8, 1)
        self.assertLess(
            next(i for i, x in enumerate(low) if x.gate > 0.1),
            next(i for i, x in enumerate(high) if x.gate > 0.1),
        )
        self.assertLess(low[-1].rpm, high[-1].rpm)
        self.assertLess(damaged[-1].boost, high[-1].boost * 0.65)
        self.assertFalse(any(x.gate for x in damaged))

    def test_only_a_loaded_lift_flutters_and_reopening_quiets_it(self):
        hot, cold, open_again = (Turbo(19, RACE) for _ in range(3))
        for _ in range(45):
            step(hot)
            step(cold, rpm=0.17)
            step(open_again)
        self.assertFalse(hot.stems[3].any())
        self.assertTrue(hot.stems[2].any())
        peak = step(hot, 0)
        self.assertGreater(peak.flutter, 0.5)
        self.assertGreater(hot.stems[3].std(), 0.02)
        self.assertEqual(step(cold, 0).flutter, 0)
        self.assertFalse(cold.stems[3].any())
        step(open_again, 0)
        for _ in range(6):
            coast = step(hot, 0)
            resumed = step(open_again)
        self.assertLess(coast.rpm, peak.rpm)
        self.assertLess(coast.boost, peak.boost)
        self.assertLess(resumed.flutter, coast.flutter * 0.2)
        self.assertGreater(resumed.boost, coast.boost)

    def test_doppler_changes_whistle_frequency_without_changing_shaft_speed(self):
        def measure(pitch):
            rotor = Turbo(9, RACE)
            for _ in range(40):
                step(rotor, pitch=pitch)
            reading = step(rotor, pitch=pitch, frames=4800)
            y = rotor.stems[0]
            line = np.abs(np.fft.rfft(y * np.hanning(len(y)))).argmax() * 5
            self.assertAlmostEqual(line, reading.rpm / 60 * pitch, delta=12)
            return reading

        self.assertEqual(measure(0.72), measure(1.30))

    def test_block_size_and_sample_rate_do_not_change_lag(self):
        readings = []
        for hz, blocks in ((22050, 25), (44100, 10), (48000, 20), (96000, 25)):
            rotor = Turbo(8, LARGE)
            for _ in range(blocks):
                state = step(rotor, hz=hz, frames=hz // blocks, rpm=0.68)
                self.assertTrue(np.isfinite(rotor.stems).all())
            readings.append(state.boost)
        self.assertLess(np.ptp(readings), 0.01)

    def test_no_filter_seams_when_a_constant_pull_is_split_into_blocks(self):
        def pull(blocks):
            rotor = Turbo(1, RACE)
            out = []
            for _ in range(blocks):
                step(rotor, frames=9600 // blocks, rpm=0.52)
                out.append(rotor.stems[0])
            return np.concatenate(out)

        # The control integrator runs in the same 4 ms increments. The
        # integrated shaft and stochastic duct filter must both be continuous.
        np.testing.assert_allclose(pull(1), pull(10), atol=2e-10)


class TurboMixerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        cls.addClassCleanup(pg.mixer.quit)

    def setUp(self):
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None
        self.car = Car(0, 0, 0)
        self.car.rpm = 9800
        self.spec = replace(V12, turbo=RACE)

    def bench(self, gas=1, spec=None):
        self.motor.update(
            self.car,
            gas,
            False,
            bench=True,
            turbo_only=True,
            listener=Listener("chase"),
            engines={self.car: spec or self.spec},
        )
        return self.motor.last_block

    def test_faders_isolate_four_distinct_stereo_stems_without_changing_pressure(self):
        stems = []
        for solo in (*LAYERS, None):
            self.motor.silence()
            for k in LAYERS:
                self.motor.levels[k] = float(k == solo)
            sample = np.concatenate([self.bench(float(i < 32)) for i in range(40)])
            if solo:
                self.assertTrue(np.any(sample[:, 0] != sample[:, 1]))
                stems.append(sample.astype(float).ravel())
            else:
                self.assertFalse(sample.any())
            self.assertGreater(self.motor.turbo.flutter, 0.1)
        self.assertEqual(np.linalg.matrix_rank(np.stack(stems)), 4)

    def test_retune_does_not_stop_the_shaft_and_removing_turbo_clears_it(self):
        for _ in range(35):
            self.bench()
        voice = self.motor.voices[self.car]
        rotor = voice.engine.turbo
        rpm = self.motor.turbo.rpm
        self.bench(spec=replace(self.spec, turbo=replace(RACE, lag=1.12)))
        self.assertIs(voice.engine.turbo, rotor)
        self.assertAlmostEqual(self.motor.turbo.rpm, rpm, delta=2500)
        self.bench(spec=V12)
        self.assertIsNone(voice.engine.turbo)
        self.assertEqual(self.motor.turbo, TurboReading())
        self.assertFalse(self.bench(spec=V12).any())

    def test_focus_and_gear_cut_keep_independent_car_state_and_do_not_touch_physics(
        self,
    ):
        cars = [self.car, Car(3, 0, 0), Car(6, 0, 0)]
        rpm = [c.rpm for c in cars]
        specs = race_engines(cars, range(3), self.spec)
        self.car.gear = 2
        for _ in range(30):
            self.motor.update(
                self.car, 1, False, traffic=[(cars[1], 0), (cars[2], 1)], engines=specs
            )
        first = self.motor.voices[self.car].engine.turbo
        self.assertGreater(first.reading.boost, 1)
        self.assertEqual(self.motor.turbo, first.reading)
        self.car.gear = 3
        self.motor.update(
            cars[1], 0, False, traffic=[(self.car, 1), (cars[2], 1)], engines=specs
        )
        self.assertEqual(self.motor.turbo.boost, 0)
        self.assertIs(self.motor.voices[self.car].engine.turbo, first)
        self.assertGreater(first.reading.flutter, 0.25)
        self.assertIsNone(self.motor.voices[cars[2]].engine.turbo)
        self.assertEqual([c.rpm for c in cars], rpm)
        self.assertEqual(self.car._shift_time, 0)

    def test_live_worker_publishes_the_same_gauges_and_clears_them_on_silence(self):
        live = LiveAudio(self.motor)
        self.addCleanup(live.close)
        self.assertIsNone(live.local)
        live.update(self.car, 1, False, bench=True, engines={self.car: self.spec})
        deadline = time.monotonic() + 4.0
        while live.turbo.gate < 0.1 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertGreater(live.turbo.boost, 1.2)
        self.assertGreater(live.turbo.rpm, 70000)
        self.assertGreater(live.turbo.gate, 0.08)
        live.silence()
        self.assertEqual(live.turbo, TurboReading())

    def test_turbo_does_not_advance_the_base_engines_random_sequence(self):
        dry = Engine(10, ENGINES["V12"])
        wet = Engine(10, self.spec)
        for _ in range(15):
            base = dry.render(self.car, 0.83, 1764, 44100)
            fitted = wet.render(self.car, 0.83, 1764, 44100)
            np.testing.assert_array_equal(fitted[3], base[3])
            self.assertEqual(dry.crank, wet.crank)
            self.assertIsNone(dry.turbo)
