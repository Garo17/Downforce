"""Grid geometry, traffic decisions and a complete six-car race."""

import tempfile
import unittest
from itertools import combinations, pairwise
from math import atan2
from pathlib import Path

import pygame

from downforce.duel import resolve
from downforce.neural import DT, Driver, Road
from downforce.pack import Pack, grid
from downforce.track import ROAD, LapTimer, Track

CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"
SKILLS = [0.95, 0.96, 0.99, 0.95, 0.98, 1.0]
RACE = ["race"] * 6


class PackGrid(unittest.TestCase):
    def test_staggered_starts_both_directions(self):
        for name in ("Goldstone", "Mizuki"):
            track = Track(CIRCUITS / f"{name}.png")
            for reverse in (False, True):
                track.set_start(*track.route[0], reverse)
                cars = grid(track)
                self.assertEqual(len(cars), 6)
                gate = track.gates[0]
                ahead = pygame.Vector2(gate.forward)
                last = -2.4
                for slot, car in enumerate(cars):
                    pos = pygame.Vector2(car.x, car.y) - gate.center
                    self.assertLess(pos.dot(ahead), last)
                    last = pos.dot(ahead)
                    self.assertGreater(ahead.cross(pos) * (1 if slot % 2 else -1), 1)
                    self.assertTrue(car.clear_of_barriers(track))
                    self.assertEqual(track.surface_at(car.x, car.y), ROAD)
                for a, b in combinations(cars, 2):
                    self.assertFalse(resolve(track, a, b))

    def test_single_file_then_reject_impossible_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "narrow.png"
            for width in (6, 4, 2):
                image = pygame.Surface((300, 200))
                pygame.draw.rect(image, "white", (20, 20, 260, 160), width)
                pygame.image.save(image, path)
                track = Track(path)
                track.set_start(75, 11)
                if width == 2:
                    with self.assertRaisesRegex(ValueError, "No room"):
                        grid(track)
                else:
                    cars = grid(track)
                    self.assertEqual(len(cars), 6)
                    for a, b in pairwise(cars):
                        self.assertGreater(a.x - b.x, 5)


class Traffic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUITS / "Goldstone.png")
        cls.road = Road(cls.track)

    def test_only_active_cars_move_and_report_contact(self):
        cars = grid(self.track)
        cars[0].y = cars[1].y
        cars[2].x, cars[2].y = cars[0].x, cars[0].y
        old = [(c.x, c.y) for c in cars[2:]]
        pack = Pack(self.road, cars, SKILLS)
        self.assertEqual(pack.step(iter([1, 0]), SKILLS, RACE), [(0, 1)])
        self.assertEqual([(c.x, c.y) for c in cars[2:]], old)
        self.assertFalse(resolve(self.track, cars[0], cars[1]))
        self.assertEqual(pack.drivers[2].ticks, 0)

    def test_team_orders_with_faster_teammate_behind(self):
        paces = [0.78, 1.04] + SKILLS[2:]
        for front, rear in (("race", "hold"), ("yield", "race")):
            pack = Pack(self.road, grid(self.track), SKILLS)
            orders = [front, rear] + RACE[2:]
            for _ in range(1200):
                self.assertFalse(pack.step([0, 1], paces, orders))
            gap = pack.drivers[0].position - pack.drivers[1].position
            self.assertGreater(gap if rear == "hold" else -gap, 4)

    def test_defend_inside_unless_already_occupied(self):
        # Approach Goldstone's right-hander in the left lane. Protecting
        # the inside must never cut across a car alongside.
        for gap, expected_side in ((18, 1), (2, -1)):
            cars = grid(self.track)
            for car, index, side in ((cars[0], 150, -1), (cars[1], 150 - gap, 1)):
                dx, dy = self.road.tangent[index]
                x, y = self.road.points[index]
                car.x, car.y = x - 1.85 * side * dy, y + 1.85 * side * dx
                car.heading = atan2(dy, dx)
            pack = Pack(self.road, cars, SKILLS)
            self.assertFalse(pack.step([0, 1], SKILLS, ["defend"] + RACE[1:]))
            self.assertEqual(pack.drivers[0].side, expected_side)

    def test_six_clean_laps_and_overtakes(self):
        cars = grid(self.track)
        pack = Pack(self.road, cars, SKILLS)
        self.assertTrue(all(isinstance(d, Driver) for d in pack.drivers))
        active = list(range(6))
        timers = [LapTimer(self.track) for _ in cars]
        finished = []
        for _ in range(120 * 60):
            old = [(car.x, car.y) for car in cars]
            self.assertFalse(pack.step(active, SKILLS, RACE))
            for i in active.copy():
                car = cars[i]
                self.assertFalse(car.contact)
                self.assertEqual(self.track.surface_at(car.x, car.y), ROAD)
                event = timers[i].step(old[i], (car.x, car.y), DT)
                self.assertNotEqual(event, "invalid")
                if timers[i].laps:
                    active.remove(i)
                    finished.append(i)
            if not active:
                break
        self.assertEqual(len(finished), 6)
        self.assertNotEqual(finished, list(range(6)))
        self.assertFalse(any(d.recoveries for d in pack.drivers))
