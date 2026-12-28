"""Closed-loop checks using the shipped policy on a circuit absent from training."""

import tempfile
import unittest
from pathlib import Path

import pygame as pg

from downforce.duel import grid, resolve
from downforce.neural import DT, MULTIPLIER, Driver, Road, predict
from downforce.track import ROAD, LapTimer, Track
from downforce.vehicle import Car


def held_out_track():
    # Four different corner radii and an unobstructed straight for traffic tests.
    # Import through the same PNG path as user circuits, with no sidecar data.
    image = pg.Surface((940, 610))
    image.fill("green")
    pg.draw.rect(image, "black", image.get_rect(), 4)
    pg.draw.rect(
        image,
        "white",
        (50, 50, 840, 510),
        width=32,
        border_top_left_radius=125,
        border_top_right_radius=171,
        border_bottom_right_radius=115,
        border_bottom_left_radius=204,
    )
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "Bayside.png"
        pg.image.save(image, path)
        return Track(path)


class NeuralTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = held_out_track()

    def test_trained_policy_responds_to_independent_inputs(self):
        # Hold speed, gear and lateral load constant. Vary only bearing,
        # requested speed change or projected traffic overlap.
        def command(bearing=0, demand=0.5, risk=0):
            return predict((bearing, -0.15, demand, 0, 0, risk))

        gas, brake, steer = command()
        self.assertGreater(gas, 0.25)
        self.assertLess(brake, 0.1)
        self.assertLess(abs(steer), 0.15)
        self.assertLess(command(bearing=-0.3)[2], -0.3)
        self.assertGreater(command(bearing=0.3)[2], 0.3)
        for stop in (command(demand=-0.5), command(risk=1)):
            self.assertLess(stop[0], gas / 2)
            self.assertGreater(stop[1], brake + 0.2)

    def test_driver_steers_away_from_either_side_of_traffic(self):
        self.track.set_start(235, 33)
        road = Road(self.track)

        def approach(offset):
            driver = Driver(road)
            car = Car(*self.track.spawn)
            car.gear, car.vx = 2, 22
            other = None if offset is None else Car(car.x + 18, car.y + offset, 0)
            # Same geometry for each query while the command smoothing settles.
            for _ in range(36):
                controls = driver.controls(car, other)
            return controls

        clear = approach(None)
        for side in (-1, 1):
            gas, brake, steer = approach(side * 0.8)
            self.assertLess(gas, clear[0] - 0.2)
            self.assertGreater(brake, clear[1] + 0.2)
            self.assertLess(side * (steer - clear[2]), -0.2)

    def test_overtakes_stationary_car_without_contact(self):
        self.track.set_start(235, 33)
        car = Car(*self.track.spawn)
        obstacle = Car(car.x + 68, car.y, car.heading)
        driver = Driver(Road(self.track))
        for _ in range(round(12 / DT)):
            car.step(DT, *driver.controls(car, obstacle), self.track)
            self.assertFalse(resolve(self.track, car, obstacle))
            self.assertFalse(car.contact)
            self.assertEqual(self.track.surface_at(car.x, car.y), ROAD)
            if car.x > obstacle.x + 10:
                break
        self.assertGreater(car.x, obstacle.x + 10)
        self.assertEqual(driver.recoveries, 0)

    def test_two_drivers_complete_clean_laps_in_both_directions(self):
        track = self.track
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                track.set_start(235, 33, reverse=reverse)
                road = Road(track)
                cars = grid(track)
                drivers = Driver(road, MULTIPLIER[0]), Driver(road, MULTIPLIER[-1])
                timers = LapTimer(track), LapTimer(track)
                for _ in range(round(80 / DT)):
                    old = [(car.x, car.y) for car in cars]
                    # Observe both cars before moving either one.
                    commands = [
                        driver.controls(cars[i], cars[1 - i])
                        for i, driver in enumerate(drivers)
                    ]
                    for car, command in zip(cars, commands):
                        car.step(DT, *command, track)
                    self.assertFalse(resolve(track, *cars))
                    for pos, car, timer in zip(old, cars, timers):
                        timer.step(pos, (car.x, car.y), DT)
                        self.assertFalse(car.contact)
                        self.assertEqual(track.surface_at(car.x, car.y), ROAD)
                        self.assertFalse(timer.invalid, timer.message)
                    if timers[0].laps and timers[1].laps:
                        break

                for driver, timer in zip(drivers, timers):
                    self.assertEqual(driver.recoveries, 0)
                    self.assertGreaterEqual(timer.laps, 1, timer.message)
                self.assertLess(timers[1].best, timers[0].best)
