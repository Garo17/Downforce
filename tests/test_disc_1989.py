"""DF-89 disc heat through the fixed-force physics and replay pose."""

import unittest

from downforce.adelaide_1989 import Car1989
from downforce.brakes import Brakes, DiscHeat
from downforce.scene3d import Pose
from downforce.vehicle import Car

DT = 1 / 120
COLD = (0.0,) * 4


class Tarmac:
    def surface_at(self, x, y):
        return 1


class DiscHeat1989(unittest.TestCase):
    def test_hard_stop_adds_heat_without_changing_the_car(self):
        track = Tarmac()
        car, reference = Car1989(0, 0, 0), Car1989(0, 0, 0)
        reference.disc_heat = None
        car.vx = reference.vx = 300 / 3.6
        self.assertEqual(Pose.sample(0, car).brake_glow, COLD)

        for tick in range(480):
            steer = 0.18 if tick < 90 else 0.0
            for entry in (car, reference):
                entry.step(DT, 0, 1, steer, track)
            if tick == 239:
                hot = Pose.sample(0, car)

        self.assertIsNone(car.brakes)
        self.assertGreater(max(hot.brake_glow[:2]), 0.6)
        self.assertGreater(max(hot.brake_glow[:2]), max(hot.brake_glow[2:]))
        self.assertEqual(car.speed, 0.0)
        self.assertEqual(car.wheels, reference.wheels)
        for name in ("x", "y", "heading", "vx", "vy", "yaw_rate", "slip", "wheel_spin"):
            self.assertEqual(getattr(car, name), getattr(reference, name), name)

        before = tuple(car.disc_heat.temperature)
        for _ in range(2400):
            car.step(DT, 0, 1, 0, track)
        self.assertTrue(all(t < initial for t, initial in zip(car.disc_heat.temperature, before)))
        self.assertEqual(Pose.sample(0, car).brake_glow, COLD)
        self.assertGreater(max(hot.brake_glow), 0.6)

    def test_heat_is_local_and_replay_keeps_the_sampled_wheel_order(self):
        for index in range(4):
            with self.subTest(wheel=index):
                car = Car1989(0, 0, 0)
                power = [0.0] * 4
                power[index] = 240_000
                for _ in range(240):
                    car.disc_heat.step(DT, power, 40.0)
                hot = Pose.sample(0, car)
                self.assertEqual([i for i, level in enumerate(hot.brake_glow) if level], [index])
                car.disc_heat = DiscHeat()
                self.assertEqual(Pose.sample(0, car).brake_glow, COLD)
                self.assertGreater(hot.brake_glow[index], 0.0)

    def test_full_brake_simulation_has_priority_and_other_cars_keep_legacy_path(self):
        car = Car1989(0, 0, 0)
        car.disc_heat.temperature[:] = [900.0] * 4
        car.brakes = Brakes("Carbon")
        car.brakes.temperature[:] = [700.0, 20.0, 900.0, 600.0]
        self.assertEqual(Pose.sample(0, car).brake_glow, car.brakes.glow)
        ordinary = Car(0, 0, 0)
        self.assertIsNone(ordinary.disc_heat)
        self.assertEqual(Pose.sample(0, ordinary).brake_glow, ())
