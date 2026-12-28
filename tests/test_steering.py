"""Physical steering behaviour at the tyre, rim and hydraulic circuit."""

import unittest
from math import degrees, radians, tan

from downforce.hydraulics import Hydraulics
from downforce.neural import DT
from downforce.steering import JOBS, LIMIT, Steering, read_setup, stock
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight


def rig(index=1, mode=0):
    car = Car(0, 0, 0)
    car.hydraulics = Hydraulics.build(1994)
    car.rack = Steering(1994, index, mode)
    car.gear = 0
    car.gear_failures = True
    return car


def sweep(car, command=1, ticks=12, caster=6):
    for _ in range(ticks):
        car.rack.advance(car, DT, 20, command, 0.5, 3.1, caster)
    return car.rack


class SteeringMechanics(unittest.TestCase):
    def test_inside_wheel_follows_tighter_radius_and_mirrors_on_left_turns(self):
        car = rig()
        car.vx = 20
        road = Straight()
        for _ in range(16):
            car.step(DT, 0, 0, 1, road)
        left, right = car.front_angles
        self.assertGreater(right, left)
        self.assertGreater(left, 0)
        self.assertAlmostEqual(1 / tan(left) - 1 / tan(right), 2 * car.HALF_TRACK / (car.FRONT + car.REAR))
        self.assertAlmostEqual(degrees(car.steering), car.rack.angle)
        self.assertAlmostEqual((left + right) / 2, car.steering)
        self.assertGreater(car.yaw_rate, 0)
        mirrored = sweep(rig(), -1)
        forward = sweep(rig())
        self.assertAlmostEqual(forward.left, -mirrored.right)
        self.assertAlmostEqual(forward.right, -mirrored.left)

    def test_quick_rack_moves_further_for_equal_hand_motion_and_takes_more_effort(self):
        quick, normal, slow = [sweep(rig(i)) for i in range(3)]
        self.assertAlmostEqual(quick.wheel, slow.wheel)
        self.assertGreater(quick.travel, normal.travel)
        self.assertGreater(normal.travel, slow.travel)
        self.assertGreater(quick.effort, normal.effort)
        self.assertGreater(normal.effort, slow.effort)
        for i in range(3):
            car = rig(i)
            rack = sweep(car, ticks=90)
            self.assertAlmostEqual(rack.travel, LIMIT)
            self.assertAlmostEqual(radians(rack.wheel) / rack.ratio, 0.5)
            self.assertEqual(sweep(car, 0, 90).front_angles, (0, 0))

    def test_valve_assistance_and_shared_accumulator_draw_are_load_dependent(self):
        cars = [rig(mode=i) for i in range(3)]
        for car in cars:
            car.hydraulics.select(2)
            rack = sweep(car)
            self.assertEqual(bool(rack.volume), bool(rack.mode))
            car.hydraulics.step(car, 0.1, 20)
            self.assertEqual(rack.volume, 0)
        manual, light, full = cars
        self.assertGreater(manual.rack.effort, light.rack.effort)
        self.assertGreater(light.rack.effort, full.rack.effort)
        self.assertGreater(manual.hydraulics.pressure, light.hydraulics.pressure)
        self.assertGreater(light.hydraulics.pressure, full.hydraulics.pressure)

    def test_either_pressure_loss_or_dead_servo_preserves_unassisted_steering(self):
        baseline = sweep(rig())
        for cause in ("pressure", "servo"):
            car = rig(mode=2)
            if cause == "pressure":
                car.hydraulics.pressure = 0
            else:
                car.rack.servo = 1
            rack = sweep(car)
            self.assertEqual(rack.fault, "Lost assistance")
            self.assertEqual(rack.flow, 0)
            self.assertEqual(rack.front_angles, baseline.front_angles)
            self.assertEqual(rack.effort, baseline.effort)
            self.assertTrue(rack.message())
            self.assertFalse(rack.message())
            self.assertFalse(rack.failure)

    def test_reversal_takes_up_free_play_and_rack_service_leaves_servo_alone(self):
        car = rig(mode=1)
        rack = car.rack
        rack.wear, rack.servo = 0.90, 0.7
        sweep(car)
        prior = rack.travel
        sweep(car, -1, 1)
        self.assertAlmostEqual(rack.travel, prior)
        self.assertLess(sweep(car, -1, 10).travel, prior)
        rack.strike("left", 0.10)
        self.assertLess(rack.bent, 0)
        servo = rack.servo
        rack.service(JOBS[:1])
        self.assertEqual((rack.play, rack.bent, rack.kick, rack.servo), (0, 0, 0, servo))
        rack.service(JOBS[1:])
        self.assertEqual(rack.config, stock(1994))

    def test_bent_rod_only_pulls_affected_wheel_and_extreme_damage_breaks_rack(self):
        car = rig()
        car.rack.strike("right", 0.4)
        rack = sweep(car, 0)
        self.assertAlmostEqual(rack.left, 0)
        self.assertGreater(rack.right, 0)
        rack.strike("right", 1)
        self.assertEqual(rack.failure, "Rack failure")

    def test_high_caster_adds_load_and_fatigue_but_disabling_failures_stops_wear(self):
        light, heavy = rig(), rig()
        heavy.gear_failures = False
        for car in (light, heavy):
            car._lat_g = 1.8
        for direction in (1, -1) * 6:
            sweep(light, direction, 60, 1)
            sweep(heavy, direction, 60, 10)
        self.assertGreater(heavy.rack.fatigue, light.rack.fatigue)
        self.assertGreater(light.rack.wear, 0)
        self.assertEqual(heavy.rack.wear, 0)

    def test_equipment_era_and_bounds(self):
        self.assertEqual(stock(1990)[1], 0)
        self.assertEqual(stock(1991)[1], 1)
        with self.assertRaises(ValueError):
            Steering().select(1)
        with self.assertRaises(ValueError):
            read_setup([stock(1991)] * 2, 1990)
        rack = sweep(rig(mode=1))
        self.assertEqual(Steering.from_dict(rack.to_dict()), rack)
        for key, value in (("index", True), ("wheel", float("inf")), ("bent", float("nan")),
                           ("travel", LIMIT + 1), ("mode", 0), ("year", 1989), ("servo", -0.1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Steering.from_dict({**rack.to_dict(), key: value})
