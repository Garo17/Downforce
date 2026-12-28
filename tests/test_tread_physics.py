"""Isolate local tread behaviour from the pace chosen by a driver."""

import unittest
from dataclasses import replace

from downforce.geometry import Geometry
from downforce.neural import DT
from downforce.stint import WET, Stint
from downforce.suspension import factory
from downforce.vehicle import Car
from downforce.wheel_data import Wheel
from tests.test_geometry_wear import DRIVER, STRAIGHT
from tests.test_vehicle import FlatTrack


def trace(wheels=None, *, angles=None, pressure=1, water=0.0, compound=1):
    car = Car(0, 0, 0)
    car.vx, car.rpm = 30, 7350
    car.wheels = wheels if wheels is not None else (Wheel(),) * 4
    if angles:
        car.fit_suspension(replace(factory(), geometry=angles))
    stint = Stint(compound, 10, pressure)
    stint.set_water(water, 30)
    for _ in range(600):
        stint.step(car, STRAIGHT, DRIVER, 1)
    return stint


class TreadPhysics(unittest.TestCase):
    def test_mirrored_camber_uses_the_same_anatomical_shoulder(self):
        tyre = trace(angles=Geometry(-300, 200)).tread
        for values in (tyre.temps, tyre.wear):
            self.assertEqual(values[:3], values[3:6])
            self.assertEqual(values[6:9], values[9:12])
            self.assertGreater(values[0], values[1])
            self.assertGreater(values[1], values[2])
            self.assertLess(values[6], values[7])
            self.assertLess(values[7], values[8])

    def test_pressure_moves_work_between_the_crown_and_both_edges(self):
        for p in (0, 1, 2):
            tyre = trace(pressure=p).tread
            for values in (tyre.temps, tyre.wear):
                self.assertEqual(values[0], values[2])
                if p == 1:
                    self.assertEqual(values[0], values[1])
                else:
                    self.assertEqual(values[1] > values[0], p == 2)

    def test_load_transfer_and_direction_relocate_the_hot_outer_shoulder(self):
        heavy, light = Wheel(load=2200, lateral=0.8), Wheel(load=800, lateral=0.8)
        right = trace((heavy, light, heavy, light)).tread
        left = trace(
            tuple(replace(w, lateral=-0.8) for w in (light, heavy, light, heavy))
        ).tread
        for r, l in ((right.temps, left.temps), (right.wear, left.wear)):
            self.assertEqual(r[:3], l[3:6])
            self.assertEqual(r[3:6], l[:3])
            self.assertGreater(r[2], r[0])
            self.assertGreater(r[2], r[5])

    def test_local_brake_drive_and_lifted_wheel(self):
        tyre = trace(
            (
                Wheel(longitudinal=-0.9, brake=0.9),
                Wheel(load=0),
                Wheel(),
                Wheel(longitudinal=1.3),
            )
        ).tread
        for values in (tyre.temps, tyre.wear):
            self.assertGreater(values[0], values[6])
            self.assertGreater(values[9], values[6])
            self.assertGreater(values[6], values[3])
        self.assertEqual(tyre.wear[3:6], [0.0] * 3)

    def test_neighbour_exchange_is_local_and_cooling_at_rest_costs_no_wear(self):
        s = Stint(1, 10)
        s.temp = 30
        s.tread.temps[0] = 100
        s.step(Car(0, 0, 0), STRAIGHT, DRIVER, 1)
        self.assertGreater(s.tread.temps[1], 30)
        self.assertEqual(s.tread.temps[2:], [30.0] * 10)
        self.assertAlmostEqual(sum(s.tread.temps), 430 - 70 * DT / 11)
        self.assertEqual(s.tread.peak, 0)

    def test_water_cools_each_strip_and_lubricates_wet_rubber(self):
        dry = trace(compound=WET).tread
        rain = trace(compound=WET, water=0.75).tread
        self.assertLess(max(rain.temps), min(dry.temps))
        self.assertLess(max(rain.wear), min(dry.wear))

    def test_one_spent_or_hot_shoulder_changes_its_wheel_and_the_ai(self):
        s = Stint(1, 10)
        s.temp = 90
        car = Car(50, 50, 0)
        s.apply(car)
        ref, pace = car.TYRE_GRIP, s.pace_factor
        s.tread.temps[3] = 145
        s.tread.wear[7] = 1
        s.apply(car)
        actual = [car.TYRE_GRIP * m for m in car.tread_grip]
        self.assertAlmostEqual(actual[0], ref)
        self.assertLess(actual[1], ref)
        self.assertLess(actual[2], ref)
        self.assertAlmostEqual(actual[3], ref)
        self.assertLess(s.pace_factor, pace)
        self.assertEqual(s.life, 0)
        self.assertAlmostEqual(s.wear, 1 / 12)
        self.assertAlmostEqual(s.temp, 90 + 55 / 12)
        car.vx = 30
        car.step(DT, 0, 1, 0, FlatTrack())
        fl, fr, rl, rr = car.wheels
        self.assertGreater(abs(fr.longitudinal), abs(fl.longitudinal))
        self.assertGreater(abs(rl.longitudinal), abs(rr.longitudinal))

    def test_local_clipping_and_set_replacement(self):
        s = Stint(1, 10)
        s.tread.wear[8] = 0.99999999
        car = Car(0, 0, 0)
        car.vx = 30
        s.step(car, STRAIGHT, DRIVER, 1)
        self.assertEqual(s.tread.wear[8], 1)
        self.assertLess(s.tread.wear[7], 0.001)
        old = s.tread
        s.service(None, 14, 0)
        self.assertIs(s.tread, old)
        s.service(1, 14, 0)
        self.assertIsNot(s.tread, old)
        self.assertEqual(s.tread.temps, [58.0] * 12)
        self.assertEqual(s.tread.wear, [0.0] * 12)
        self.assertEqual(old.peak, 1.0)
