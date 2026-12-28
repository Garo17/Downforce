"""Isolate tread scrub from lap speed, fuel demand and the driver's racing line."""

import unittest
from dataclasses import replace
from math import radians
from types import SimpleNamespace

from downforce.geometry import Geometry
from downforce.stint import Stint, alignment_scrub
from downforce.suspension import factory
from downforce.vehicle import Car

STRAIGHT = SimpleNamespace(
    length=1000,
    grip_at=lambda x, y: 1.0,
    bump_at=lambda x, y: 0.0,
    surface_at=lambda x, y: 1,
)
DRIVER = SimpleNamespace(gas=0.22)


def stint(spec, *, speed=40.0, water=0.0, steering=0.0):
    car = Car(0, 0, 0)
    car.fit_suspension(replace(factory(), geometry=spec))
    car.vx, car.rpm, car.steering = speed, 7350, steering
    tyres = Stint(1, 10)
    tyres.set_water(water, speed)
    for _ in range(1200):
        tyres.step(car, STRAIGHT, DRIVER, 1)
    return tyres


class GeometryWearTests(unittest.TestCase):
    def test_tilt_and_scrub_raise_heat_and_wear_on_a_straight(self):
        stock = stint(None)
        reference = stint(Geometry())
        self.assertEqual(vars(stock), vars(reference))
        for spec in (
            Geometry(front_camber=-250),
            Geometry(rear_camber=200),
            Geometry(front_toe=-30),
            Geometry(rear_toe=30),
        ):
            with self.subTest(spec=spec):
                tyres = stint(spec)
                self.assertGreater(tyres.wear, reference.wear)
                self.assertGreater(tyres.temp, reference.temp)
                self.assertLess(tyres.life, reference.life)
                self.assertEqual(tyres.age, reference.age)
                self.assertEqual(tyres.fuel, reference.fuel)

    def test_matching_signs_produce_equal_scrub_and_preview_matches_dry_rate(self):
        toe_in = Geometry(-200, -200, 600, 20, 20)
        toe_out = replace(toe_in, front_toe=-20, rear_toe=-20)
        inward, outward = stint(toe_in), stint(toe_out)
        self.assertEqual(vars(inward), vars(outward))
        self.assertAlmostEqual(inward.wear / stint(None).wear - 1, alignment_scrub(toe_in.sample(0)))
        self.assertEqual(alignment_scrub(Geometry(-500, -500, 0, 100, 100).sample(0)), 0.75)

    def test_caster_contributes_only_through_steering(self):
        caster = Geometry(caster=900)
        self.assertEqual(vars(stint(caster)), vars(stint(None)))
        left, right = (stint(caster, steering=radians(deg)) for deg in (-14, 14))
        self.assertEqual(left.wear, right.wear)
        self.assertGreater(left.wear, stint(Geometry(), steering=radians(14)).wear)

    def test_stationary_wheels_do_not_scrub_and_a_water_film_reduces_it(self):
        setup = Geometry(-300, -250, 500, -35, 45)
        self.assertEqual(vars(stint(setup, speed=0)), vars(stint(None, speed=0)))
        wet = stint(setup, water=1.0)
        self.assertTrue(wet.aquaplaning)
        wet_cost = wet.wear / stint(None, water=1.0).wear - 1
        self.assertGreater(wet_cost, 0)
        self.assertLess(wet_cost, stint(setup).wear / stint(None).wear - 1)
