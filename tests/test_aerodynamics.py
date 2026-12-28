"""Wheel loads, air resistance and the cost of getting a wing wrong."""

import json
import unittest
from itertools import pairwise
from pathlib import Path

from downforce.aerodynamics import Wing
from downforce.engineering import Design
from downforce.grand_prix import GrandPrix
from downforce.neural import DT, Driver
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import Stint
from downforce.timed_runs import TimedRun
from downforce.track import LapTimer, Track
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack


class WingTests(unittest.TestCase):
    def test_trim_stage_and_quality_limits(self):
        for spec in (
            (0, 0, 1),
            (1, 1, 0),
            (4,),
            (3, -1, 0),
            (2, 1, 4),
            (2, 1, 1, 74),
            (2, 1, 1, 126),
            (True,),
            (3, False),
            (2, 2, 2.0),
            (3, 2, 2, 96.0),
        ):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                Wing(*spec)
        for stage in range(4):
            w = Wing(stage)
            self.assertFalse(w.fitted)
            self.assertEqual((w.front_force(55), w.rear_force(55), w.drag(55)), (0, 0, 0))
        self.assertEqual(Wing(1, 0, 3).front_force(60), 0)
        self.assertEqual(Wing(2, 2, 0).rear_force(60), 0)

    def test_force_laws_and_efficiency(self):
        w = Wing(2, 2, 2)
        for force in (w.front_force, w.rear_force, w.drag):
            self.assertEqual(force(0), 0)
            self.assertGreater(force(25), 0)
            self.assertAlmostEqual(force(50), 4 * force(25))
        for less, more in ((Wing(2, 2, 2, 75), w), (w, Wing(2, 2, 2, 125)), (w, Wing(3, 2, 2))):
            self.assertLess(less.front_force(50), more.front_force(50))
            self.assertLess(less.rear_force(50), more.rear_force(50))
            self.assertGreater(less.drag(50), more.drag(50))
        high = Wing(2, 3, 3)
        self.assertGreater(high.front_force(50), w.front_force(50))
        self.assertGreater(high.rear_force(50), w.rear_force(50))
        self.assertGreater(high.drag(50), w.drag(50))

    def test_car_turn_in_acceleration_and_braking(self):
        track = FlatTrack()

        def drive(wing, throttle=0, brake=0, steer=0, ticks=55):
            car = Car(100, 100, 0)
            car.vx, car.gear, car.wing = 52, 4, wing
            for _ in range(ticks):
                car.step(DT, throttle, brake, steer, track)
            return car

        bare, rear, front, pair = Wing(), Wing(1, 0, 2), Wing(2, 2, 0), Wing(2, 2, 2)
        stock = drive(bare, throttle=1)
        loaded = drive(pair, throttle=1)
        self.assertEqual(loaded.MASS, stock.MASS)
        self.assertEqual(loaded.YAW_INERTIA, stock.YAW_INERTIA)
        self.assertLess(loaded.speed, stock.speed)
        self.assertLess(drive(pair, brake=1).speed, drive(bare, brake=1).speed)
        yaw = [drive(w, steer=0.45, ticks=10).yaw_rate for w in (rear, bare, pair, front)]
        self.assertTrue(all(a < b for a, b in pairwise(yaw)))
        self.assertEqual(stock.speed, drive(Wing(3), throttle=1).speed)

    def test_front_bias_requires_a_margin_and_the_straight_limit_stays_fixed(self):
        def target(wing, speed):
            return wing.corner_target(speed, Car.MASS, Car.REAR / (Car.FRONT + Car.REAR), 48)

        self.assertLess(target(Wing(3, 3, 0, 125), 40), 40)
        self.assertGreater(target(Wing(3, 3, 3, 125), 40), 40)
        self.assertEqual(target(Wing(3, 3, 3, 125), 48), 48)


class WingSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.p.run()
        cls.wings = (Wing(), Wing(1, 0, 2), Wing(2, 2, 2), Wing(2, 1, 2), Wing(3, 3, 3), Wing(3))

    def test_hardware_follows_car_number_on_grid_and_in_pits(self):
        for bad in (self.wings[:5], [Wing()] * 5 + [None]):
            with self.assertRaises(ValueError):
                TimedRun(self.p, 1968, wings=bad)
        p = TimedRun(self.p, 1968, human=1, wings=self.wings)
        q = TimedRun(self.p, 1968, qualifying=True, wings=self.wings)
        gp = GrandPrix(self.p, 3, 1968, order=[4, 1, 3, 0, 5, 2], wings=self.wings)
        for session in (p, q, gp):
            self.assertEqual(session.wings, self.wings)
            self.assertEqual(tuple(car.wing for car in session.cars), self.wings)
        gp.stints[1].service(3, 10, 0)
        gp.stints[1].apply(gp.cars[1])
        self.assertEqual(gp.cars[1].wing, self.wings[1])
        self.assertTrue(all(car.wing == Wing() for car in GrandPrix(self.p, 1, 1967).cars))

    def test_wet_restart_with_asymmetric_wings(self):
        gp, twin = [GrandPrix(self.p, 3, 1968, weather="rain", wings=self.wings) for _ in range(2)]
        gp.countdown = 0
        for _ in range(600):
            gp.step()
        restore(twin, json.loads(json.dumps(snapshot(gp), allow_nan=False)))
        for _ in range(240):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(gp), snapshot(twin))

    def test_neural_flying_lap_responds_to_efficiency_and_balance(self):
        road = self.p.road

        def lap(wing):
            car = Car(*road.track.spawn)
            Design().fit(car)
            car.wing = wing
            driver = Driver(road)
            tyres = Stint(1, 8)
            tyres.apply(car)
            timer = LapTimer(road.track)
            for _ in range(120 * 90):
                old = car.x, car.y
                driver.pace = tyres.pace_factor
                car.step(DT, *driver.controls(car), road.track)
                tyres.step(car, road.track, driver, 1)
                timer.step(old, (car.x, car.y), DT)
                self.assertFalse(car.contact or timer.invalid)
                if timer.laps == 2:
                    return timer.last
            self.fail("Flying lap missing.")

        bare = lap(Wing())
        self.assertEqual(bare, lap(Wing(3)))
        rear = lap(Wing(1, 0, 2))
        self.assertLess(rear, bare)
        self.assertLess(lap(Wing(2, 2, 2)), rear)
        self.assertGreater(lap(Wing(2, 3, 3, 75)), bare)
