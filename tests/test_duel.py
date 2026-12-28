"""Duel starts, contact impulses, pinning and order independence."""

import math
import tempfile
import unittest
from copy import copy
from pathlib import Path

import pygame

from downforce.duel import grid, resolve
from downforce.track import ROAD, Track
from downforce.vehicle import Car

CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"


class DuelGrid(unittest.TestCase):
    def test_launches_on_both_circuits_in_both_directions(self):
        for name in ("Goldstone", "Mizuki"):
            track = Track(CIRCUITS / f"{name}.png")
            for reverse in (True, False):
                track.set_start(*track.route[0], reverse)
                player, rival = grid(track)
                self.assertFalse(resolve(track, player, rival))
                self.assertGreater(
                    math.dist((player.x, player.y), (rival.x, rival.y)), 3
                )
                for car in (player, rival):
                    xy = car.x, car.y
                    self.assertEqual(track.surface_at(*xy), ROAD)
                    self.assertTrue(car.clear_of_barriers(track))
                    for _ in range(200):
                        car.step(1 / 120, 1, 0, 0, track)
                    self.assertTrue(track.gates[0].crossing(xy, (car.x, car.y))[1])

    def test_narrow_grid_is_single_file_and_blocked_grid_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "loop.png"
            for width in (6, 4, 2):
                image = pygame.Surface((300, 200))
                pygame.draw.rect(image, "white", (20, 20, 260, 160), width)
                pygame.image.save(image, path)
                track = Track(path)
                track.set_start(75, 11)
                if width == 2:
                    with self.assertRaisesRegex(ValueError, "No room"):
                        grid(track)
                    continue
                player, rival = grid(track)
                self.assertGreater(player.x - rival.x, 5)
                self.assertFalse(resolve(track, player, rival))
                self.assertTrue(
                    all(c.clear_of_barriers(track) for c in (player, rival))
                )


class DuelContact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUITS / "Goldstone.png")

    def setUp(self):
        self.track.cells[:] = ROAD

    def test_rear_end(self):
        a, b = Car(10, 20, 0), Car(14, 20, 0)
        a.vx, b.vx = 32.0, 20.0
        self.assertTrue(resolve(self.track, a, b))
        self.assertLess(a.vx, b.vx)
        self.assertAlmostEqual(a.vx + b.vx, 52)
        self.assertEqual((a.yaw_rate, b.yaw_rate), (0, 0))
        self.assertFalse(resolve(self.track, a, b))
        self.assertFalse(a.contact or b.contact)

    def test_separating_scrape_only_corrects_position(self):
        a, b = Car(10, 10, 0), Car(11, 11.7, 0)
        a.vx, a.vy, b.vx, b.vy = 26, -2, 29, 1
        self.assertTrue(resolve(self.track, a, b))
        self.assertEqual((a.vx, a.vy, b.vx, b.vy), (26, -2, 29, 1))
        self.assertFalse(resolve(self.track, a, b))

    def test_oblique_impact_is_order_independent_and_dissipative(self):
        a, b = Car(10, 20, 0.1), Car(13.5, 20.65, -0.2)
        a.vx, b.vx, a.vy, b.vy = 28, 23, 1, -1
        c, d = copy(a), copy(b)

        def energy(car):
            return (
                car.MASS * (car.vx**2 + car.vy**2) + car.YAW_INERTIA * car.yaw_rate**2
            )

        initial = energy(a) + energy(b)
        self.assertTrue(resolve(self.track, a, b))
        self.assertTrue(resolve(self.track, d, c))
        for left, right in ((a, c), (b, d)):
            for name in ("x", "y", "vx", "vy", "yaw_rate"):
                self.assertAlmostEqual(getattr(left, name), getattr(right, name))
        self.assertLess(energy(a) + energy(b), initial)
        self.assertAlmostEqual(a.vx + b.vx, 51)
        self.assertAlmostEqual(a.vy + b.vy, 0)
        self.assertFalse(resolve(self.track, a, b))

    def test_pinned_car_stays_out_of_wall(self):
        self.track.cells[:, 220] = 2
        a, b = Car(100, 100, 0), Car(107.6, 100, 0)
        a.vx = 82
        touched = False
        for _ in range(120):
            a.step(1 / 120, 1, 0, 0, self.track)
            b.step(1 / 120, 0, 0, 0, self.track)
            touched |= resolve(self.track, a, b)
            self.assertTrue(a.clear_of_barriers(self.track))
            self.assertTrue(b.clear_of_barriers(self.track))
            self.assertGreaterEqual(b.x - a.x, 4.1)
        self.assertTrue(touched)
