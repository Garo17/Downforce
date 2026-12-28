"""Two-car press coverage on a straight with a single Adelaide press deck."""

import unittest
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_tv import Television
from downforce.goldstone import _Site
from downforce.press_contests import contests
from downforce.spectator_events import Moment, SpectatorEvents


def car(number, x, y, t, speed=42, heading=0, z=0, vacant=False):
    return SimpleNamespace(
        number=number,
        x=x,
        y=y,
        z=z,
        heading=heading,
        speed=speed,
        elapsed=t,
        vacant=vacant,
    )


class ContestTests(unittest.TestCase):
    def setUp(self):
        road = np.column_stack((np.arange(3780), np.zeros(3780)))
        gpu = SimpleNamespace(_mesh=lambda data: (object(), object()))
        terrain = SimpleNamespace(sample=lambda x, y: 0.0)
        self.tv = Television(gpu, road, terrain, False)
        self.press = self.tv.press
        self.press.install(_Site(None, (650, 13), (0, -1)), 650, foundation=0)

    def approach(self, base, passed=None, speed=42, gap=3, reverse_order=False):
        for k in range(-int(75 / speed * 50), int(32 / speed * 50)):
            t = base + k / 50
            d = k / 50 * speed
            delta = gap if passed is None else 4.7 + 8 * (d - passed) / speed
            cars = (
                car(7, 650 + d + delta / 2, 1.6, t, speed),
                car(12, 650 + d - delta / 2, -1.6, t, speed),
            )
            if reverse_order:
                cars = cars[::-1]
            events = ()
            if passed is not None and d >= passed:
                events = (
                    Moment("pass", base + passed / speed, 650 + passed, 0, (7, 12)),
                )
            scene = self.tv.frame(cars, now=t, passes=events)
            self.assertIs(scene, self.tv.frame(cars[::-1], now=t, passes=events))
            for shot in self.press.pending:
                if shot.info.contest:
                    self.check_shot(shot, scene, cars)
            self.press.capture(cars, 0, None, scene, SimpleNamespace())
            self.assertIs(scene, self.tv.frame(cars, now=t, passes=events))
            self.assertFalse(self.press.pending)
        return [s for s in self.press.roll if s.elapsed > base - 3]

    def check_shot(self, shot, scene, cars):
        self.assertIsNone(shot.info.incident)
        self.assertEqual({shot.info.number, shot.info.rival}, {7, 12})
        self.assertEqual(shot.elapsed, cars[0].elapsed)
        flash = self.press.gear[shot.info.long_lens][1]
        self.assertTrue(any(m is flash for m, _ in scene))
        points = []
        for c in cars:
            x, y, _, depth = shot.matrix @ (c.x, c.y, c.z + 0.54, 1)
            self.assertGreater(depth, 0)
            self.assertLess(max(abs(x), abs(y)), depth)
            points.append(x / depth)
        self.assertGreater(abs(points[0] - points[1]), 0.1)

    def test_battle_uses_both_lenses_with_varied_times_and_a_repeatable_rewind(self):
        timings = []
        for k in range(6):
            base = 10 + 8 * k
            # From this side of the straight the trailing car is nearer
            # the deck, so it doesn't hide the leader during the approach.
            shots = self.approach(base, gap=-3)
            self.assertEqual([s.info.contest for s in shots], ["battle", "battle"])
            self.assertEqual([s.info.long_lens for s in shots], [True, False])
            timings.append(tuple(round(s.elapsed - base, 3) for s in shots))
            self.assertGreater(shots[1].elapsed - shots[0].elapsed, 0.11)
            if not k:
                first = shots[0]
                matrix = first.matrix.copy()
        self.assertGreater(len(set(timings)), 3)
        np.testing.assert_array_equal(first.matrix, matrix)
        replay = self.approach(10, gap=-3, reverse_order=True)
        self.assertEqual(
            [s.info for s in replay], [s.info for s in list(self.press.roll)]
        )
        self.assertEqual(first.info, replay[0].info)
        np.testing.assert_array_equal(replay[0].matrix, matrix)

    def test_confirmed_pass_after_battle_can_earn_a_follow_up(self):
        for base, passed, speed in (
            (10, -15, 38),
            (20, 0, 48),
            (30, 0, 78),
            (40, -28, 40),
        ):
            with self.subTest(speed=speed):
                shots = self.approach(base, passed, speed)
                overtakes = [s for s in shots if s.info.contest == "overtake"]
                self.assertTrue(overtakes)
                self.assertEqual(
                    len(overtakes), len({s.info.long_lens for s in overtakes})
                )
                for shot in overtakes:
                    self.assertGreater(shot.elapsed, base + passed / speed)
                if passed == 0:
                    self.assertIn("battle", [s.info.contest for s in shots])

    def test_pass_identity_in_a_pack_and_no_credit_for_another_pair(self):
        cars = (car(7, 637, 0, 4), car(8, 640, 3, 4), car(9, 643, 0, 4))
        log = SpectatorEvents()
        log.passed(4, cars[1], cars[2], (9, 8))
        subjects = contests(cars, log.recent, 4.1)
        self.assertEqual(subjects[7].kind, "battle")
        self.assertEqual(subjects[9].kind, "overtake")
        self.assertEqual(subjects[8].numbers, (8, 9))
        self.assertEqual(contests(cars, log.recent, 5.3)[8].kind, "battle")
        other = (Moment("pass", 4, 210, 0, (8, 9)),)
        self.assertEqual(contests(cars, other, 4.1)[8].kind, "battle")

    def test_no_battle_on_another_level_in_a_queue_or_against_traffic(self):
        for kwargs in ({"speed": 6}, {"z": 4}, {"heading": 3.14}):
            pair = car(7, 639, 0, 1), car(8, 641, 3, 1, **kwargs)
            self.assertFalse(contests(pair, (), 1))
        for vacant in (True, False):
            self.tv.frame(())
            for x in range(593, 677):
                now = x / 40
                poses = car(7, x, 0, now), car(8, x + 2, 3, now, vacant=vacant)
                self.tv.frame(poses, now=now, in_pits=() if vacant else (8,))
                self.assertFalse(any(s.info.contest for s in self.press.pending))
