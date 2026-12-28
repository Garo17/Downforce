"""Signal checks for the DF-01 transaxle, clutch and valve train."""

import os
import unittest
from copy import deepcopy
from math import tau
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.audio_stream import _Reading
from downforce.drivetrain_audio import Transmission
from downforce.engine_audio import Engine
from downforce.sound import Motor
from downforce.vehicle import Car
from downforce.wheel_data import Condition, Wheel


def rolling(gear=2, speed=28):
    car = Car(0, 0, 0)
    car.gear = gear
    car.vx = speed
    if gear:
        car.rpm = max(
            car.IDLE_RPM, abs(speed) * car.REDLINE_RPM / car.REDLINE_SPEED[gear]
        )
    return car


def block(car, synth=None, gas=1, damage=0, hz=44100, ms=40, pitch=1):
    return (synth or Transmission(59)).render(
        car, gas, car.wheels, Condition(clutch=damage), pitch, round(ms * hz / 1000), hz
    )


def peak(wave, hz):
    spectrum = abs(np.fft.rfft(np.hanning(len(wave)) * wave))
    return np.argmax(spectrum) * hz / len(wave)


class TransmissionTests(unittest.TestCase):
    def test_mesh_follows_the_ratio_but_final_drive_follows_the_axle(self):
        for hz, pitch in ((22050, 0.8), (44100, 1.0), (48000, 1.24)):
            for gear, teeth in enumerate((13, 16, 18, 20, 22), 1):
                car = rolling(gear)
                box, clutch, diff = block(car, pitch=pitch, hz=hz, ms=240)
                self.assertAlmostEqual(
                    peak(box, hz), car.rpm * teeth / 60 * pitch, delta=5
                )
                self.assertAlmostEqual(
                    peak(diff, hz), 37 * 28 * pitch / (0.344 * tau), delta=5
                )
                self.assertFalse(clutch.any())

    def test_neutral_disconnects_the_box_and_the_clutch_but_the_axle_can_coast(self):
        car = rolling(0, 12)
        car.rpm = 9800
        box, plates, diff = block(car)
        self.assertFalse(box.any() or plates.any())
        self.assertGreater(diff.std(), 0.005)
        car.vx = 0
        self.assertFalse(np.any(block(car)))
        car.gear = 1
        self.assertFalse(np.any(block(car, gas=0)))

    def test_slip_follows_the_speed_difference_and_clutch_damage(self):
        car = rolling()
        healthy = block(car)
        worn = block(car, damage=0.8)
        self.assertFalse(healthy[1].any())
        self.assertGreater(worn[1].std(), 0.08)
        np.testing.assert_array_equal([healthy[0], healthy[2]], [worn[0], worn[2]])
        car.rpm += 2300
        self.assertGreater(block(car)[1].std(), 0.07)
        self.assertLess(block(car, gas=0)[1].std(), 0.05)
        self.assertGreater(block(rolling(1, 0))[1].std(), 0.05)

    def test_chatter_needs_a_rear_speed_difference_and_load(self):
        car = rolling()
        a, b, c = (Wheel(speed=v) for v in (28, 27.4, 28.6))
        car.wheels = (a, a, a, a)
        straight = block(car)
        car.wheels = (b, c, a, a)
        np.testing.assert_array_equal(block(car), straight)
        car.wheels = (a, a, b, c)
        turn = block(car)
        np.testing.assert_array_equal(turn[:2], straight[:2])
        self.assertGreater(turn[2].std(), straight[2].std() * 1.5)
        self.assertLess(block(car, gas=0)[2].std(), turn[2].std())

    def test_selector_and_hub_land_in_different_blocks_and_do_not_retrigger(self):
        car, synth = rolling(1), Transmission(59)
        block(car, synth)
        car.shift(1)
        car.rpm = rolling(2).rpm
        # At high race speeds a whole gear change can pass between audio updates.
        car._shift_time = 0
        first = block(car, synth)
        second = block(car, synth)
        third = block(car, synth, ms=60)
        self.assertGreater(np.abs(first[0][:400]).max(), 0.25)
        self.assertGreater(np.abs(second[0]).max(), 0.3)
        self.assertFalse(first[1].any() or second[1].any())
        self.assertGreater(third[1].std(), 0.04)
        for ms in (100, 40, 60):
            block(car, synth, ms=ms)
        self.assertFalse(synth.pending)
        self.assertFalse(block(car, synth)[1].any())

    def test_illegal_downshift_does_not_trigger_a_click(self):
        car = rolling(3, 49)
        a, b = Transmission(59), Transmission(59)
        block(car, a)
        block(car, b)
        car.shift(-1)
        self.assertEqual(car.gear, 3)
        np.testing.assert_array_equal(block(car, a), block(rolling(3, 49), b))

    def test_overrun_changes_timbre_and_reverse_has_an_idler(self):
        car = rolling()
        self.assertGreater(block(car, gas=0)[0].std(), block(car, gas=1)[0].std())
        box, plates, _ = block(rolling(-1, -11), ms=200)
        self.assertGreater(box.std(), block(rolling(1, 11), ms=200)[0].std())
        self.assertFalse(plates.any())

    def test_snapshot_and_live_car_match_without_mutating_the_car(self):
        car = rolling()
        car.wheels = tuple(Wheel(speed=speed) for speed in [28, 28, 27.6, 28.4])
        before = deepcopy(vars(car))
        snapshot = _Reading.capture(car)
        np.testing.assert_array_equal(block(car), block(snapshot))
        self.assertEqual(vars(car), before)

    def test_valve_train_keeps_turning_in_neutral(self):
        car = rolling(0, 0)
        car.rpm = 7200
        voice = Engine(7)
        case = np.hstack([voice.render(car, 0.3, 1764, 44100)[3] for _ in range(12)])
        spectrum = np.abs(np.fft.rfft(case))
        freq = np.fft.rfftfreq(len(case), 1 / 44100)
        timing = abs(freq - 17 * 120) < 8
        self.assertGreater(spectrum[timing].max(), 10 * np.median(spectrum))
        # The valve seats also excite the high-frequency cylinder head modes.
        self.assertGreater(
            np.linalg.norm(spectrum[freq > 3000]), 0.04 * np.linalg.norm(spectrum)
        )


class MixerTests(unittest.TestCase):
    def test_stems_are_independent_and_mono_works_in_and_out_of_the_lab(self):
        with patch.dict(os.environ, SDL_AUDIODRIVER="dummy"):
            pg.mixer.quit()
            pg.mixer.init(22050, -16, 1, 512)
            self.addCleanup(pg.mixer.quit)
            motor = Motor()
            motor.output = Mock()
            motor.output.get_queue.return_value = None
            car = rolling()
            options = {
                "listener": Listener("cockpit"),
                "conditions": {car: Condition(clutch=0.7)},
            }
            signals = []
            for name in ("gearbox", "clutch", "differential", "mechanics", None):
                for key in motor.levels:
                    motor.levels[key] = float(name == key)
                motor.silence()
                motor.update(car, 1, False, bench=True, drivetrain=True, **options)
                dry = motor.last_block.copy()
                self.assertEqual(dry.shape, (882,))
                motor.silence()
                motor.update(car, 1, False, **options)
                # The first 10 ms precede the reflections off the rails.
                np.testing.assert_array_equal(dry[:220], motor.last_block[:220])
                signals.append(dry)
            self.assertFalse(signals[-1].any())
            self.assertEqual(np.linalg.matrix_rank(np.stack(signals)), 4)
