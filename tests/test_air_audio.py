"""Pressure, stereo image and continuity of the generated airflow layers."""

import os
import unittest
from copy import deepcopy
from math import pi
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.aerodynamics import Wing
from downforce.air_audio import Airflow, wake_strength
from downforce.audio_stream import _Reading
from downforce.sound import Motor
from downforce.vehicle import Car
from downforce.wheel_data import Condition, Wheel

LAYERS = ("wind", "aero", "buffeting", "cockpit")
BARE = Wing()
CALM = Condition()


def straight(speed=65, wing=BARE):
    car = Car(0, 0, 0)
    car.vx = speed
    car.wing = wing
    car.rpm = 7600
    car.gear = 5
    car.wheels = (Wheel(speed=speed),) * 4
    return car


def block(
    car,
    layer=None,
    *,
    air=CALM,
    wake=0,
    mic="cockpit",
    synth=None,
    pitch=1.0,
    hz=44100,
    ms=40,
):
    levels = {k: float(layer is None or layer == k) for k in LAYERS}
    return (synth or Airflow(1967)).render(
        car, car.wheels, air, wake, mic, levels, pitch, round(hz * ms / 1000), hz, True
    )


class AirflowTests(unittest.TestCase):
    def test_wind_uses_relative_speed_not_engine_speed(self):
        car = straight(40)
        still = block(car, "wind")
        car.rpm = 1900
        np.testing.assert_array_equal(still, block(car, "wind"))
        self.assertLess(
            block(car, "wind", air=Condition(wind_x=15)).std(), 0.55 * still.std()
        )
        self.assertGreater(
            block(car, "wind", air=Condition(wind_x=-15)).std(), 1.6 * still.std()
        )
        self.assertFalse(block(car, "wind", air=Condition(wind_x=40)).any())
        self.assertTrue(block(straight(0), "wind", air=Condition(wind_y=10)).any())

    def test_crosswind_moves_between_ears_as_the_car_turns(self):
        car = straight(42)
        air = Condition(wind_y=17)
        left, right = block(car, "wind", air=air, ms=200)
        self.assertGreater(left.std(), 1.7 * right.std())
        car.heading, car.vx = pi, -42
        left, right = block(car, "wind", air=air, ms=200)
        self.assertGreater(right.std(), 1.7 * left.std())

    def test_wingless_high_and_low_wings_have_different_spectra(self):
        def band(wing, start, end, pitch=1):
            y = block(straight(60, wing), "aero", pitch=pitch, ms=400)[0]
            f = np.fft.rfftfreq(len(y), 1 / 44100)
            return np.linalg.norm(np.fft.rfft(y)[(f > start) & (f < end)])

        high, low = Wing(1, 0, 3), Wing(3, 2, 2)
        self.assertGreater(band(Wing(), 365, 435), 1)
        self.assertGreater(band(high, 1320, 1390), 4 * band(Wing(), 1320, 1390))
        self.assertGreater(band(low, 710, 805), 2 * band(high, 710, 805))
        self.assertGreater(band(high, 1590, 1660, 1.2), 3 * band(high, 1590, 1660))
        shallow = block(straight(60, Wing(1, 0, 1)), "aero")
        self.assertGreater(block(straight(60, high), "aero").std(), 1.4 * shallow.std())

    def test_wake_checks_distance_alignment_lateral_gap_and_bridge_decks(self):
        car, other = straight(), straight()
        other.x = 9
        cars = (car, other)
        strength = wake_strength(car, cars)
        self.assertGreater(strength, 0.65)
        self.assertEqual(wake_strength(other, cars), 0)
        other.x = 39
        self.assertLess(wake_strength(car, cars), strength)
        other.x = 9
        other.road_height = 5
        self.assertEqual(wake_strength(car, cars), 0)
        other.road_height = 0
        other.y = 4
        self.assertEqual(wake_strength(car, cars), 0)
        other.y = 0
        other.heading = pi / 2
        other.vx, other.vy = 0, 65
        self.assertEqual(wake_strength(car, cars), 0)
        other.heading = other.vy = 0
        self.assertEqual(wake_strength(car, cars), 0)

    def test_wake_and_yaw_add_buffeting_as_steady_pressure_falls(self):
        car = straight()
        calm = block(car, "buffeting").std()
        self.assertGreater(block(car, "buffeting", wake=0.9).std(), 2.6 * calm)
        self.assertLess(
            block(car, "wind", wake=0.9).std(), 0.75 * block(car, "wind").std()
        )
        car.yaw_rate = 1.2
        self.assertGreater(block(car, "buffeting").std(), 1.5 * calm)
        self.assertLess(block(car, "buffeting", mic="chase").std(), 0.7 * calm)

    def test_dashboard_only_in_cockpit_strikes_ring_past_a_block(self):
        car = straight(26)
        for mic in ("trackside", "chase", "broadcast"):
            self.assertFalse(block(car, "cockpit", mic=mic).any())
        a, b = Airflow(93), Airflow(93)
        block(car, "cockpit", synth=a)
        block(car, "cockpit", synth=b)
        plain = straight(26)
        car.wheels = (Wheel(speed=26, strike=0.11), *plain.wheels[1:])
        for ms in (10, 40):
            hit = block(car, "cockpit", synth=a, ms=ms)
            flat = block(plain, "cockpit", synth=b, ms=ms)
            left, right = hit - flat
            self.assertGreater(left.std(), 0.008)
            self.assertGreater(left.std(), 1.8 * right.std())
        block(car, "cockpit", synth=a, ms=100)
        self.assertFalse(a.pending)

    def test_faders_sum_to_the_same_mix_including_overlapping_knocks(self):
        car = straight()
        car.wing = Wing(2, 3, 2)
        together = Airflow(23)
        voices = {k: Airflow(23) for k in LAYERS}
        for edge in (0, 0.1, 0.13, 0.21, 0.21):
            car.wheels = (Wheel(speed=65, strike=edge),) * 4
            separate = [block(car, k, synth=v) for k, v in voices.items()]
            np.testing.assert_allclose(
                sum(separate), block(car, synth=together), atol=2e-6
            )

    def test_pressure_filters_keep_history_when_block_duration_changes(self):
        car = straight()
        for hz in (22050, 44100, 48000, 96000):
            voice = Airflow(1967)
            pieces = [
                block(car, "wind", synth=voice, ms=ms, hz=hz) for ms in (40, 60, 100)
            ]
            whole = block(car, "wind", hz=hz, ms=200)
            np.testing.assert_allclose(np.hstack(pieces), whole, atol=2e-5)

    def test_live_worker_reads_the_same_audio_without_changing_the_car(self):
        car = straight(55, Wing(1, 0, 3))
        car.yaw_rate = 0.2
        before = deepcopy(vars(car))
        options = {"air": Condition(wind_y=8), "wake": 0.65}
        np.testing.assert_array_equal(
            block(car, **options), block(_Reading.capture(car), **options)
        )
        self.assertEqual(vars(car), before)


class AirMixerTests(unittest.TestCase):
    def test_actual_traffic_drives_the_wake_in_the_mono_mix(self):
        with patch.dict(os.environ, SDL_AUDIODRIVER="dummy"):
            pg.mixer.quit()
            pg.mixer.init(22050, -16, 1, 512)
            self.addCleanup(pg.mixer.quit)
            motor = Motor()
            motor.output = Mock()
            motor.output.get_queue.return_value = None
            for key in motor.levels:
                motor.levels[key] = float(key == "buffeting")
            car, leader = straight(), straight()
            leader.x = 9

            def drive(y):
                leader.y = y
                motor.silence()
                motor.update(car, 1, False, leader, 1, listener=Listener("cockpit"))
                self.assertEqual(motor.last_block.shape, (882,))
                return motor.last_block.std()

            self.assertGreater(drive(0), 2 * drive(5))
            motor.silence()
            self.assertFalse(motor.voices)
