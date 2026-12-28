"""End-to-end laps using only digital controls. This driver is a test fixture."""

import math
import unittest
from collections import defaultdict
from pathlib import Path

import pygame as pg

from downforce.drive import controls as key_controls
from downforce.track import LapTimer, Track
from downforce.vehicle import Car

CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"
DT = 1 / 120


def controls(track, car):
    """Follow the traced route in first gear. Consume once per physics tick."""
    route = track.route
    n = len(route)
    i = -5
    while True:
        # Search locally to avoid jumping between nearby sections of track.
        i = min(range(i - 5, i + 11), key=lambda j: math.dist(route[j % n], (car.x, car.y)))
        x, y = route[(i + round(0.95 * max(car.speed, 8))) % n]
        turn = math.sin(math.atan2(y - car.y, x - car.x) - car.heading)
        error = turn - 0.25 * car.yaw_rate
        steer = 1 if error > 0.015 else -1 if error < -0.015 else 0
        speed = 20 if abs(turn) > 0.10 else 24
        pedals = int(car.speed < speed), int(car.speed > speed + 1)
        # Hold each key combination for 50 ms.
        for _ in range(6):
            yield (*pedals, steer)


class TestDriving(unittest.TestCase):
    def test_both_sample_circuits(self):
        for name, keys in (
            ("Goldstone", (pg.K_w, pg.K_s, pg.K_a, pg.K_d)),
            ("Mizuki", (pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT)),
        ):
            with self.subTest(circuit=name):
                track = Track(CIRCUITS / (name + ".png"))
                car = Car(*track.spawn)
                timer = LapTimer(track)
                inputs = controls(track, car)
                used = set()
                for _ in range(120 * 120):
                    old = car.x, car.y
                    throttle, brake, steer = next(inputs)
                    pressed = defaultdict(bool, zip(keys, (throttle, brake, steer == -1, steer == 1)))
                    cmd = key_controls(pressed)
                    used.add(cmd)
                    car.step(DT, *cmd, track)
                    timer.step(old, (car.x, car.y), DT)
                    self.assertFalse(timer.invalid, timer.message)
                    self.assertFalse(car.contact)
                    self.assertEqual(track.surface_at(car.x, car.y), 1)
                    if timer.laps:
                        break
                self.assertEqual(timer.laps, 1)
                self.assertEqual(timer.best, timer.last)
                self.assertGreater(timer.best, track.length / 30)
                self.assertTrue(any(t for t, _, _ in used))
                self.assertTrue(any(b for _, b, _ in used))
                self.assertTrue(any(s for _, _, s in used))
