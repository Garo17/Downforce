"""A set carries its own flat spots across pauses, service and mixer changes."""

import unittest
from dataclasses import replace
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace

import numpy as np

from downforce.road_audio import Chassis
from downforce.stint import Stint
from downforce.vehicle import Car
from downforce.wheel_data import Condition, Wheel, conditions

ROLL = Wheel(speed=38)
LOCK = replace(ROLL, brake=1, longitudinal=-1.5)
LEVELS = {"tyres": 1, "brakes": 0, "suspension": 0}


def listen(voice, state, wheel=ROLL):
    return voice.render((wheel,) * 4, state, LEVELS, "cockpit", 1, 4410, 44100)


class FittedTyreSound(unittest.TestCase):
    def test_lock_is_a_persistent_part_of_the_fitted_set(self):
        car = Car(10, 0, 0)
        stint = Stint(1, 8)
        gp = SimpleNamespace(cars=[car], stints=[stint])
        car.wheels = (ROLL, LOCK, ROLL, ROLL)
        for _ in range(90):
            stint.rubber.advance(stint.tread, car._contacts, 0.0003, False, 1)
        sample = conditions(gp, [0])[car]
        self.assertGreater(sample.spots[1], 0.5)
        packed = ForkingPickler.dumps(sample)
        stint.service(None, 12, 2)
        self.assertEqual(conditions(gp, [0])[car].spots, sample.spots)
        stint.service(1, 8, 1)
        fresh = conditions(gp, [0])[car]
        self.assertEqual(fresh.spots, (0,) * 4)
        self.assertEqual(ForkingPickler.loads(packed), sample)
        voice = Chassis(7)
        listen(voice, sample)
        self.assertEqual(tuple(c.spot for c in voice.corners), sample.spots)
        listen(voice, fresh)
        self.assertFalse(any(c.spot for c in voice.corners))

    def test_panning_and_strength_come_from_the_simulated_corner(self):
        baseline = listen(Chassis(9), Condition(spots=(0,) * 4))
        for i in range(4):
            full = tuple(float(j == i) for j in range(4))
            half = tuple(v / 2 for v in full)
            beat = listen(Chassis(9), Condition(spots=full)) - baseline
            quiet = listen(Chassis(9), Condition(spots=half)) - baseline
            self.assertGreater(beat[i % 2].std(), 2.5 * beat[1 - i % 2].std())
            np.testing.assert_allclose(beat, 2 * quiet, atol=1e-7)

    def test_repeated_audio_snapshots_cannot_wear_a_tyre(self):
        actual = Chassis(7)
        bench = Chassis(7)
        for _ in range(10):
            listen(actual, Condition(spots=(0,) * 4), LOCK)
            listen(bench, Condition(), LOCK)
        self.assertFalse(any(c.spot for c in actual.corners))
        self.assertTrue(all(c.spot for c in bench.corners))

    def test_puncture_overrides_flat_spot_beat(self):
        flat = replace(ROLL, flat=True)
        pop = listen(Chassis(7), Condition(spots=(0,) * 4), flat)
        np.testing.assert_array_equal(pop, listen(Chassis(7), Condition(spots=(1,) * 4), flat))
