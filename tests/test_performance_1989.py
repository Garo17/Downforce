"""Constructor performance, gear selection and sound on the Adelaide grid."""

import unittest
from statistics import fmean

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import Car1989
from downforce.adelaide_grid import ENTRIES, grid
from downforce.audio_stream import _Reading
from downforce.constructors_1989 import TEAMS
from downforce.drivetrain_audio import Transmission
from downforce.grid_pedals import encode, predict
from downforce.performance_1989 import PS_TO_WATTS, REFERENCES, performance_for
from downforce.track import Track
from downforce.wheel_data import Condition


class PerformanceTests(unittest.TestCase):
    def test_specs_follow_entry_numbers_and_teammates_match(self):
        self.assertEqual(set(REFERENCES), {team.code for team in TEAMS})
        cars = dict(zip(ENTRIES, grid(Track(CIRCUIT)), strict=True))
        self.assertEqual(len({performance_for(n) for n in cars}), 13)
        for n, car in cars.items():
            spec = performance_for(n)
            self.assertEqual(spec, performance_for(n + 1 if n % 2 else n - 1))
            self.assertEqual(car.POWER, spec.power_ps * PS_TO_WATTS)
            self.assertEqual(car.MASS, spec.mass_kg)
            self.assertEqual(car.YAW_INERTIA, spec.inertia)
            self.assertEqual(car.REDLINE_SPEED, spec.gearbox())
            self.assertEqual(car.SHIFT_TIME, spec.shift_seconds)
            self.assertAlmostEqual(car.wing.drag(50), spec.drag * 2500)
            load = car.wing.front_force(50) + car.wing.rear_force(50)
            self.assertAlmostEqual(load, 1.53 * spec.load * 2500)
        self.assertIsNot(cars[7].REDLINE_SPEED, cars[8].REDLINE_SPEED)
        self.assertGreater(cars[31].POWER, cars[7].POWER)
        self.assertGreater(cars[7].POWER, cars[11].POWER)
        self.assertEqual(cars[23].POWER, cars[25].POWER)
        self.assertGreater(cars[23].wing.front_force(60), cars[25].wing.front_force(60))

    def test_half_spread_is_centred_on_the_field(self):
        numbers = range(7, 33, 2)
        full = [performance_for(n, 1) for n in numbers]
        race = [performance_for(n) for n in numbers]
        for field in ("power_ps", "mass_kg", "load", "drag"):
            centre = fmean(getattr(s, field) for s in full)
            for raw, fitted in zip(full, race, strict=True):
                expected = (centre + getattr(raw, field)) / 2
                self.assertAlmostEqual(getattr(fitted, field), expected)
        self.assertEqual(
            max(s.power_ps for s in race) - min(s.power_ps for s in race), 41
        )
        self.assertEqual(performance_for(31, 1).power_ps, 685)
        self.assertEqual(performance_for(9, 1).mass_kg, 580)

    def test_grid_can_use_every_ratio_without_hunting(self):
        def shift(speed, gear, attack, speeds):
            return predict(
                0, speed, gear, 0, attack, 1, 0, 0, 0, 10, redline_speeds=speeds
            )[2]

        for number in range(7, 33, 2):
            speeds = performance_for(number).gearbox()
            top = 7 if number == 9 else 6
            self.assertEqual(max(speeds), top)
            for attack in (False, True):
                for gear in range(1, top + 1):
                    up = speeds[gear] * 0.99
                    self.assertEqual(shift(up, gear, attack, speeds), int(gear < top))
                    if gear < top:
                        self.assertEqual(shift(up, gear + 1, attack, speeds), 0)
                        down = speeds[gear] * 0.8
                        self.assertEqual(shift(down, gear + 1, attack, speeds), -1)

    def test_training_uses_the_same_six_modes_for_ferrari(self):
        speeds = performance_for(9).gearbox()
        for attack in (False, True):
            inputs = (0, attack, 1, 0, 0, 0, 10)
            for gear, learned in ((5, 5), (6, 5), (7, 6)):
                actual = encode(0, 75, gear, *inputs, redline_speeds=speeds)
                np.testing.assert_array_equal(actual, encode(0, 75, learned, *inputs))

    def test_ferrari_has_a_shorter_cut_and_audible_seventh(self):
        ferrari = Car1989(0, 0, 0, number=10)
        manual = Car1989(0, 0, 0)
        for car in (ferrari, manual):
            car.gear = 5
            car.shift(1)
        self.assertAlmostEqual(manual._shift_time - ferrari._shift_time, 0.025)
        manual.shift(1)
        self.assertEqual(manual.gear, 6)
        ferrari.vx = 80
        ferrari.shift(1)
        frame = _Reading.capture(ferrari)
        self.assertEqual(frame.gear, 7)
        self.assertEqual(frame.gear_speed, ferrari.REDLINE_SPEED[7])
        self.assertEqual(frame.SHIFT_TIME, ferrari._shift_time)

        def audio(source):
            return Transmission(10).render(source, 1, (), Condition(), 1, 735, 44100)

        live = audio(ferrari)
        self.assertTrue(np.any(live[0]))
        np.testing.assert_array_equal(live, audio(frame))
