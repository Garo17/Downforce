"""Pressure must affect the driven wheels even without a mixer or a camera."""

import os
import unittest
from dataclasses import replace
from math import sin
from pathlib import Path
from unittest.mock import Mock, patch

import pygame as pg

from downforce.audio_stream import _Reading
from downforce.boost import LARGE, RACE, SMALL, TurboReading
from downforce.draw import H, W, font
from downforce.drive import RaceSession
from downforce.drive import TestSession as Solo
from downforce.engine_specs import V12
from downforce.neural import DT
from downforce.practice import Practice
from downforce.sound import Motor
from downforce.track import Track
from downforce.vehicle import Car


def rolling(spec=RACE):
    car = Car(0, 0, 0)
    car.gear, car.vx = 4, 55
    car.fit_engine(replace(V12, turbo=spec))
    return car


def hold(car, ticks=240, pedal=1):
    for _ in range(ticks):
        force = car._drive(DT, car.speed, pedal)
    return force


class DeliveryTests(unittest.TestCase):
    def test_base_torque_and_loaded_gain_without_compounding(self):
        base, car = rolling(None), rolling()
        force = hold(base)
        self.assertAlmostEqual(force, Car.POWER * 0.92 * (0.45 + 0.635 * sin(55 / 67 * 2.09)) / 67)
        self.assertEqual(hold(car, 1), force)
        loaded = hold(car)
        self.assertGreater(car.turbo.gate, 0.05)
        self.assertGreater(loaded, 1.4 * force)
        self.assertAlmostEqual(loaded / force, 1 + 0.30 * car.turbo.boost)
        self.assertLessEqual(hold(car), 1.48 * force)
        self.assertEqual(car.POWER, Car.POWER)
        car.fit_engine(None)
        self.assertEqual(hold(car), force)
        self.assertIsNone(car.turbo_reading)

    def test_lag_delays_torque_but_short_lift_keeps_shaft_speed(self):
        short = rolling(replace(RACE, lag=0.1))
        long = rolling(replace(RACE, lag=1.2))
        self.assertGreater(hold(short, 42), 1.3 * hold(long, 42))
        self.assertAlmostEqual(hold(short, 500), hold(long, 500), delta=25)
        pressure = long.turbo.boost
        self.assertLess(hold(long, 10, 0), 0)
        self.assertLess(long.turbo.boost, pressure / 2)
        self.assertGreater(long.turbo.flutter, 0.4)
        self.assertGreater(hold(long, 12), 1.2 * hold(rolling(LARGE), 12))

    def test_shift_limiter_fuel_and_non_forward_gears(self):
        car = rolling(SMALL)
        hold(car)
        car.shift(1)
        self.assertEqual(hold(car, 8), 0)
        self.assertEqual(car.turbo.load, 0)
        self.assertTrue(car.turbo.flutter)
        self.assertGreater(hold(car, 10), 0)
        car.vx = car.REDLINE_SPEED[5]
        self.assertEqual(hold(car), 0)
        self.assertLess(car.turbo.boost, 0.001)
        car.vx = 55
        hold(car)
        car.POWER = 0
        self.assertEqual(hold(car), 0)
        self.assertLess(car.turbo.boost, 0.001)
        base = rolling(None)
        car.POWER = base.POWER
        for gear in (0, -1):
            car.gear = base.gear = gear
            car.vx = base.vx = -9
            self.assertEqual(hold(car), hold(base))
            self.assertEqual(car.turbo.load, 0)


class FittingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def test_restart_refits_player_cold_and_leaves_duel_opponent_stock(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        engine = replace(V12, turbo=LARGE)
        for session in (
            Solo(track, None, None, team_engine=engine),
            RaceSession(Practice(track), 1, 1, None, None, team_engine=engine),
        ):
            self.addCleanup(session.close)
            old = session.car
            old.vx, old.vy, old.heading = 24, 0, 0
            hold(old)
            self.assertGreater(old.turbo.boost, 1)
            session.reset()
            self.assertIsNot(old.turbo, session.car.turbo)
            self.assertEqual(session.car.turbo.spec, LARGE)
            self.assertEqual(session.car.turbo_reading, TurboReading())
            if session.rival:
                self.assertIsNone(session.rival.turbo)

    def test_audio_consumes_immutable_car_snapshot_and_cannot_drive_rotor(self):
        motor = Motor()
        motor.output = Mock()
        motor.output.get_queue.return_value = None
        motor.output.get_busy.return_value = False
        car = rolling()
        hold(car)
        frozen = _Reading.capture(car)
        hold(car, 42, 0)
        live = car.turbo_reading
        self.assertGreater(frozen.turbo_reading.boost, live.boost)
        for reading in (frozen, car, car):
            motor.update(reading, 0, False, strikes=(), engines={reading: replace(V12, turbo=RACE)})
            self.assertEqual(motor.turbo, reading.turbo_reading)
            self.assertEqual(car.turbo_reading, live)
