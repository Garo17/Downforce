"""Signal and worker checks for clutch, gearbox faults and engine cut-out."""

import os
import pickle
import unittest
from dataclasses import FrozenInstanceError, replace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.audio_stream import _Reading
from downforce.drivetrain_audio import Transmission
from downforce.engine_audio import Engine
from downforce.engine_specs import ENGINES, V12
from downforce.sound import Motor
from downforce.turbo_audio import RACE
from downforce.vehicle import Car
from downforce.wheel_data import Condition


def render(car, box=None, ms=40):
    return (box or Transmission(8)).render(car, 1, (), Condition(), 1, 24 * ms, 24000)


class ClutchAudioTests(unittest.TestCase):
    def setUp(self):
        car = self.car = Car(0, 0, 0)
        car.vx, car.rpm, car.gear = 25, 7600, 2
        self.clutch = car.clutch
        self.clutch.active = True

    def test_judder_needs_contact_and_slip_and_gets_harsher_with_heat(self):
        c = self.clutch
        c.slip = 0.82
        self.assertFalse(render(self.car)[1].any())
        c.engagement = 0.58
        cold = render(self.car, ms=360)
        c.temperature = 530
        hot = render(self.car, ms=360)
        self.assertGreater(cold[1].std(), 0.06)
        self.assertGreater(hot[1].std(), cold[1].std() * 1.10)
        np.testing.assert_array_equal(cold[::2], hot[::2])
        c.wear = 0.85
        self.assertGreater(render(self.car, ms=360)[1].std(), hot[1].std())
        c.slip = 0
        self.assertFalse(render(self.car)[1].any())

    def test_damaged_teeth_and_final_drive_stay_on_their_own_faders(self):
        stock = render(self.car)
        self.car.gear_wear = 0.85
        worn = render(self.car)
        self.assertGreater(worn[0].std(), 1.4 * stock[0].std())
        np.testing.assert_array_equal(stock[1:], worn[1:])
        self.clutch.shaft = 0.8
        shaft = render(self.car)
        self.clutch.differential = 0.9
        diff = render(self.car)
        np.testing.assert_array_equal(worn[:2], diff[:2])
        self.assertGreater(shaft[2].std(), 1.5 * worn[2].std())
        self.assertGreater(np.std(shaft[2] - diff[2]), 0.04)

    def test_false_neutral_clash_rings_across_blocks_once_per_miss(self):
        car, c, box = self.car, self.clutch, Transmission(5)
        car.gear = 0
        render(car, box)
        c.misses, c.grind = 1, 0.8
        frozen = _Reading.capture(car)
        first, plates, _ = render(frozen, box)
        self.assertFalse(plates.any())
        self.assertGreater(first.std(), 0.08)
        self.assertGreater(render(frozen, box)[0].std(), 0.05)
        for _ in range(8):
            render(frozen, box)
        self.assertFalse(render(frozen, box)[0].any())
        # Fast forward can miss the entire grind envelope between observations.
        c.grind, c.misses = 0, 2
        self.assertGreater(render(car, box)[0].std(), 0.05)
        render(car, box, ms=400)
        c.lost = 3
        self.assertGreater(render(car, box)[0].std(), 0.08)
        # A newly focused car must not replay past misses or gear losses.
        self.assertFalse(render(car)[0].any())

    def test_frozen_telemetry_survives_worker_serialization_and_live_repairs(self):
        car, c = self.car, self.clutch
        c.grind, c.engagement, c.slip, c.shaft, car.gear_wear = 0.5, 0.7, 0.8, 0.4, 0.53
        snapshot = pickle.loads(pickle.dumps(_Reading.capture(car)))
        before = render(car)
        c.service(("Clutch", "Gearbox", "Driveshaft"), 20)
        car.gear_wear = 0
        np.testing.assert_array_equal(before, render(snapshot))
        self.assertFalse(render(car)[1].any())
        with self.assertRaises(FrozenInstanceError):
            snapshot.clutch.slip = 0

    def test_stall_drains_the_last_pulse_then_stops_even_on_a_turbo(self):
        for spec in (ENGINES["I6"], ENGINES["H16"], replace(V12, turbo=RACE)):
            with self.subTest(engine=spec.name):
                engine = Engine(11, spec)
                self.clutch.stalled = False
                engine.render(self.car, 1, 960, 24000)
                count = engine.fired
                self.clutch.stalled = True
                tail = np.hstack(
                    [engine.render(self.car, 1, 240, 24000) for _ in range(4)]
                )
                self.assertTrue(tail[:, :240].any())
                self.assertFalse(tail[:, 720:].any())
                self.assertEqual(count, engine.fired)
                if engine.turbo:
                    self.assertFalse(np.any(engine.turbo.stems))
                self.clutch.stalled = False
                restart = engine.render(self.car, 0.5, 2400, 24000)
                self.assertFalse(np.any(np.array(restart[:3])[:, :400]))
                self.assertGreater(restart[3][:400].std(), 0.05)
                self.assertGreater(restart[0][-500:].std(), 0.05)
                self.assertGreater(engine.fired, count)

    def test_on_track_mixer_does_not_substitute_idle_for_a_stalled_car(self):
        with patch.dict(os.environ, SDL_AUDIODRIVER="dummy"):
            pg.mixer.quit()
            pg.mixer.init(22050, -16, 2, 512)
            self.addCleanup(pg.mixer.quit)
            motor = Motor()
            motor.output = Mock()
            motor.output.get_queue.return_value = None
            for key in motor.levels:
                motor.levels[key] = float(key == "exhaust")
            self.clutch.stalled, self.car.rpm = True, 0
            snapshot = _Reading.capture(self.car)
            options = {"strikes": (), "engines": {snapshot: ENGINES["I6"]}}
            motor.update(snapshot, 1, False, **options)
            self.assertFalse(motor.last_block.any())
            self.clutch.stalled, self.car.rpm = False, self.car.IDLE_RPM
            snapshot = _Reading.capture(self.car)
            for _ in range(4):
                motor.update(snapshot, 1, False, **options)
            self.assertGreater(motor.last_block.std(), 100)
