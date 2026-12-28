"""Regression tests for scoring separate neural wall incidents."""

import unittest
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from tools import train_grid_rl
from tools.wall_penalties import WallPenalties


def track_with_vertical_walls(*columns):
    cells = np.zeros((48, 48), dtype=np.uint8)
    cells[:, columns] = 2
    return SimpleNamespace(cells=cells, decks=())


def stopped_car(x=7.6, y=8.0, heading=0.0):
    return SimpleNamespace(x=x, y=y, heading=heading, road_height=0.0, contact=True)


class WallPenaltyTests(unittest.TestCase):
    def test_grid_trainer_charges_distinct_encounters_in_the_reward(self):
        race = train_grid_rl.GridRace(train_grid_rl.circuit(), laps=1)
        race.track = track_with_vertical_walls(20)
        # Both sensors report touch, release, touch. Only the second car
        # backs far enough away to turn the last touch into a new hit.
        steps = iter([(7.6, 7.6, True), (7.5, 6.5, False), (7.6, 7.6, True)])

        def feed():
            x1, x2, touch = next(steps)
            for car, x in zip(race.cars[:2], (x1, x2), strict=True):
                car.x, car.y, car.heading, car.contact = x, 8.0, 0.0, touch
            # Feed physics events between two network decisions.
            race.ticks = 2 if not race.ticks else race.ticks + 1
            race.finished = race.ticks == 4

        with (
            TemporaryDirectory() as folder,
            patch.object(train_grid_rl, "GridRace", return_value=race),
            patch.object(race, "step", feed),
        ):
            job = (Path(folder) / "test.json", train_grid_rl.ENTRIES, None, 1, 2.0)
            rows = train_grid_rl.rollout(job)["drivers"]
        self.assertEqual([row["walls"] for row in rows[:3]], [1, 2, 0])
        self.assertAlmostEqual(rows[0]["reward"] - rows[1]["reward"], 4.0)

    def assert_hits(self, penalties, scored, raw, driver=0):
        self.assertEqual(
            (penalties.counts[driver], penalties.raw[driver]), (scored, raw)
        )

    def test_stopped_touch_and_sensor_dropouts_score_one_incident(self):
        penalties = WallPenalties(track_with_vertical_walls(20))
        car = stopped_car()

        penalties.tick(0, car)
        self.assert_hits(penalties, 1, 1)
        for _ in range(240):
            penalties.tick(0, car)
        self.assert_hits(penalties, 1, 1)

        car.x = 7.5  # The nose still lies within 0.10 m of the wall.
        for gap in (1, 240):
            car.contact = False
            for _ in range(gap):
                penalties.tick(0, car)
            car.contact = True
            penalties.tick(0, car)

        self.assert_hits(penalties, 1, 3)

    def test_no_contact_and_clearance_are_both_required_to_rearm(self):
        penalties = WallPenalties(track_with_vertical_walls(20, 32))
        car = stopped_car()
        penalties.tick(0, car)

        car.x = 5.0
        penalties.tick(0, car)  # A clear pose while the contact sensor is still set.
        car.x = 7.25  # The reference point is 2.75 m away, but the nose is only 0.35 m away.
        car.contact = False
        penalties.tick(0, car)
        car.x, car.contact = 7.6, True
        penalties.tick(0, car)
        self.assert_hits(penalties, 1, 2)

        car.x, car.contact = 7.1, False  # Exactly 0.5 m from the nose to the wall.
        penalties.tick(0, car)
        car.x, car.contact = 13.6, True  # Nose at the second wall, x = 16 m.
        penalties.tick(0, car)
        self.assert_hits(penalties, 2, 3)

        car.x, car.contact = (
            12.9,
            False,
        )  # The car fits between both walls with 0.7 m on each end.
        penalties.tick(0, car)
        car.x, car.contact = 7.6, True
        penalties.tick(0, car)
        self.assert_hits(penalties, 3, 4)

    def test_body_limits_clearance_when_side_on_or_rotated(self):
        track = track_with_vertical_walls(20)
        for heading, contact_x, near_x, clear_x in (
            (pi / 2, 9.12, 8.95, 8.55),
            (pi / 4, 7.68, 7.45, 7.08),
        ):
            with self.subTest(heading=heading):
                penalties = WallPenalties(track)
                car = stopped_car(x=contact_x, heading=heading)
                penalties.tick(0, car)
                car.x, car.contact = near_x, False
                penalties.tick(0, car)
                car.x, car.contact = contact_x, True
                penalties.tick(0, car)
                self.assert_hits(penalties, 1, 2)

                car.x, car.contact = clear_x, False
                penalties.tick(0, car)
                car.x, car.contact = contact_x, True
                penalties.tick(0, car)
                self.assert_hits(penalties, 2, 3)

    def test_diagonal_clearance_from_a_wall_pixel_corner(self):
        track = track_with_vertical_walls()
        track.cells[20, 20] = 2
        penalties = WallPenalties(track)
        car = stopped_car(x=7.6, y=9.12)
        penalties.tick(0, car)

        car.x, car.y, car.contact = 7.3, 8.82, False  # Corner distance is about 0.42 m.
        penalties.tick(0, car)
        car.x, car.y, car.contact = 7.6, 9.12, True
        penalties.tick(0, car)
        self.assert_hits(penalties, 1, 2)

        car.x, car.y, car.contact = 7.2, 8.72, False  # Corner distance is about 0.57 m.
        penalties.tick(0, car)
        car.x, car.y, car.contact = 7.6, 9.12, True
        penalties.tick(0, car)
        self.assert_hits(penalties, 2, 3)

    def test_driver_state_is_independent_and_a_new_race_starts_fresh(self):
        track = track_with_vertical_walls(20)
        penalties = WallPenalties(track, size=26)
        first = stopped_car()
        second = stopped_car(y=12.0)

        penalties.tick(0, first)
        self.assert_hits(penalties, 0, 0, driver=25)
        penalties.tick(25, second)
        second.x, second.contact = 5.0, False
        penalties.tick(25, second)
        first.contact = False
        penalties.tick(0, first)
        first.contact = True
        penalties.tick(0, first)
        second.x, second.contact = 7.6, True
        penalties.tick(25, second)
        self.assert_hits(penalties, 1, 2)
        self.assert_hits(penalties, 2, 2, driver=25)

        fresh = WallPenalties(track)
        self.assert_hits(fresh, 0, 0)
        self.assert_hits(fresh, 0, 0, driver=25)
        fresh.tick(0, first)
        self.assert_hits(fresh, 1, 1)


if __name__ == "__main__":
    unittest.main()
