"""Placement, team colours and camera handoff on the full starting grid."""

import pickle
import unittest
from collections import Counter
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_grid import ENTRIES
from downforce.grid_crew import GridCrews, _colours, _jobs
from downforce.grid_walk import CLEAR, DELAY, DURATION, PARADE_END, WIDE, GridWalk


def _sample(method, *args):
    return method(*args)


class GridPartyTests(unittest.TestCase):
    def test_four_marshal_boards_and_six_people_per_car(self):
        counts = Counter()
        self.assertEqual(len({_colours(n) for n in ENTRIES}), 13)
        for number in ENTRIES:
            roles = Counter()
            for role, _, marshal, (_, gear) in _jobs(number, 14, False, _sample):
                if marshal:
                    counts["boards"] += 1
                else:
                    roles[role] += 1
                    counts["gear"] += len(gear)
            self.assertEqual(roles, {"chief": 1, "gun": 1, "carrier": 4})
        self.assertEqual(counts, {"boards": 4, "gear": 104 + 26})

    def test_clear_both_columns_before_the_camera_cuts(self):
        for slot, number in enumerate(ENTRIES):
            offset = 2 if slot % 2 else -2
            for when, delayed in ((WIDE, False), (CLEAR, False), (DELAY, True)):
                for role, _, marshal, (bones, _) in _jobs(
                    number, when - 0.001, delayed, _sample
                ):
                    if when == WIDE and (role == "gun" or marshal):
                        continue  # These two jobs are still on camera during the wide shot.
                    lateral = abs(offset + bones["torso"][1, 3])
                    self.assertGreater(lateral, 6.0)
                    self.assertLess(lateral, 6.5)
            self.assertFalse(list(_jobs(number, CLEAR, False, _sample)))
            self.assertFalse(list(_jobs(number, DELAY, True, _sample)))

    def test_camera_replay_keeps_current_car_and_reuses_meshes(self):
        poses = tuple(
            SimpleNamespace(
                number=n,
                x=-8 * i,
                y=2 if i % 2 else -2,
                z=0,
                heading=0,
                pitch=0,
                roll=0,
            )
            for i, n in enumerate(ENTRIES)
        )
        terrain = SimpleNamespace(sample=lambda x, y: 0.0)
        actors = GridCrews(SimpleNamespace(_mesh=lambda v: id(v)))
        for start, delayed, number in (
            (PARADE_END, False, 9),
            (14, False, 7),
            (16.1, False, 9),
            (20.4, False, 16),
            (1, True, 7),
            (6.5, True, 7),
            (DURATION - 0.1, False, 7),
        ):
            view = GridWalk(poses, (1280, 768), terrain, start, delayed)
            saved = pickle.loads(pickle.dumps(view))
            self.assertFalse(saved.actors)
            self.assertTrue(np.isfinite(saved.matrix).all())
            car = next(p for p in poses if p.number == number)
            self.assertEqual(saved.origin, (car.x, car.y))
            first = list(actors.parts(view, poses))
            self.assertEqual(bool(first), delayed or start < CLEAR)
            replay = list(actors.parts(saved, poses))
            for (mesh, a), (other, b) in zip(first, replay, strict=True):
                self.assertEqual(mesh, other)
                np.testing.assert_array_equal(a, b)
