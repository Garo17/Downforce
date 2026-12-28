"""Perspective cuts in the DF-89 broadcast mix."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide_1989 import ENGINE, Car1989
from downforce.circuit_audio import Travel
from downforce.circuit_data import Space
from downforce.engine_specs import ENGINES
from downforce.mic_transition import MicTransition
from downforce.sound import Motor
from downforce.turbo_era import EraGrid


class MicTests(unittest.TestCase):
    def test_short_splice_preserves_steady_blocks_and_resets_when_disabled(self):
        mic = MicTransition()
        hz = 48000
        old = np.tile([1.0, -0.5], (800, 1))
        mic.mix(old, hz, ("chase", 7))
        new = -old
        mic.mix(new, hz, ("chase", 8))
        np.testing.assert_array_equal(new[0], old[-1])
        np.testing.assert_array_equal(new[240:], -old[240:])
        self.assertLess(np.abs(np.diff(new, axis=0)).max(), 0.02)
        for view in (("chase", 8), None, ("trackside", 7)):
            block = old.copy()
            mic.mix(block, hz, view)
            np.testing.assert_array_equal(block, old)

    def test_fixed_mic_reads_the_sound_emitted_while_on_board(self):
        hz = 44100
        path = Travel(hz)
        path.render(np.ones(735), 17.15, 1.0, hz)
        path.relocate(crossfade=True)
        samples = np.arange(hz, dtype=float)
        for start in range(0, 22050, 735):
            path.remember(samples[start : start + 735])
        # A 34.3 m path reaches back six video frames at 60 fps.
        first = path.render(samples[22050:22785], 34.3, 0, hz)
        np.testing.assert_allclose(first, samples[17640:18375])
        self.assertAlmostEqual(path.rate, 1)


class RaceMixerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        cls.addClassCleanup(pg.mixer.quit)

    def setUp(self):
        self.car = Car1989(0, 0, 0)
        self.car.gear, self.car.rpm = 5, 9000
        self.rail = Listener("trackside", (0, 27, 5), 0)
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None

    def block(self, listener, spec=ENGINE):
        self.motor.update(
            self.car,
            1,
            False,
            engines={self.car: spec},
            listener=listener,
            space=Space(),
            block_ms=1000 / 60,
        )
        return self.motor.last_block

    def test_rail_cuts_are_continuous_without_waiting_for_the_new_path(self):
        for _ in range(10):
            last = self.block(Listener("chase"))
        for listener in (self.rail, Listener("cockpit"), Listener("chase"), Listener()):
            first = self.block(listener)
            np.testing.assert_array_equal(first[0], last[-1])
            self.assertGreater(first[300:].std(), 300)
            for _ in range(10):
                last = self.block(listener)
        self.motor.silence()
        self.assertFalse(self.block(self.rail).any())

    def test_nearby_swap_releases_the_car_already_in_flight(self):
        # The camera subject is out of range. Only its nearest rival is
        # audible. A replacement has over 70 ms of propagation delay.
        self.car.x = 200
        old = Car1989(0, 0, 0, number=11)
        new = Car1989(2, 0, 0, number=9)

        def block(rival):
            self.motor.update(
                self.car, 1, False, traffic=[(rival, 1)], listener=self.rail,
                engines={self.car: ENGINE, rival: rival.engine_spec},
                space=Space(), block_ms=1000 / 60,
            )
            return self.motor.last_block

        for _ in range(10):
            block(old)
        release = block(new)
        self.assertEqual(set(self.motor.voices), {new})
        self.assertGreater(release[:160].std(), 20)
        self.assertFalse(release[540:].any())
        self.assertFalse(block(new).any())
        for _ in range(5):
            arrived = block(new)
        self.assertGreater(arrived.std(), 20)

    def test_last_opponent_leaving_does_not_restart_the_onboard_engine(self):
        rival = Car1989(18, 0, 0, number=11)
        mic = Listener("cockpit")
        self.motor.update(
            self.car, 1, False, traffic=[(rival, 1)], listener=mic,
            engines={self.car: ENGINE, rival: rival.engine_spec}, space=Space(),
        )
        engine = self.motor.voices[self.car].engine
        self.block(mic)
        self.assertIs(self.motor.voices[self.car].engine, engine)
        self.assertNotIn(rival, self.motor.voices)

    def test_only_1989_grid_carries_the_close_engine_into_the_rail_cut(self):
        for spec, audible in (
            (EraGrid(1989, False).engines[0], True),
            (EraGrid(1990, False).engines[0], False),
            (ENGINES["V10"], False),
        ):
            self.motor.silence()
            for _ in range(10):
                self.block(Listener("chase"), spec)
            self.assertEqual(self.block(self.rail, spec).any(), audible)
