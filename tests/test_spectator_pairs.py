"""Crowd interactions use the original chair, lap and standing anchors."""

import unittest
from math import cos, sin

import numpy as np

from downforce.spectator_pairs import neighbours, parents
from downforce.spectators import BEARERS, CARER, CHILD, LAP_CHILD, POSES


def _seat(x, role=-1, *, y=0, z=0, angle=0, pose=2):
    seat = np.zeros(16, dtype="f4")
    size = {CHILD: 0.75, LAP_CHILD: 0.55}.get(role, 1)
    seat[:7] = (x, y, z, size, cos(angle), sin(angle), 1)
    seat[13:] = (role, float(role in (CHILD, LAP_CHILD)), pose)
    return seat


class SpectatorPairsTests(unittest.TestCase):
    def test_lap_keeps_own_carer_even_across_a_row_boundary(self):
        seats = [
            _seat(0, CARER, z=1.2),
            _seat(11, CARER, z=1.2),
            _seat(11, LAP_CHILD, z=1.2),
            _seat(0, LAP_CHILD, z=1.2),
            _seat(0, CARER, z=1.6),
            _seat(0, LAP_CHILD, z=1.6),
            _seat(0, LAP_CHILD, z=1.6),
            _seat(0, LAP_CHILD, z=1.8),
        ]
        np.testing.assert_array_equal(parents(seats), [-1, -1, 1, 0, -1, 4, -1, -1])

    def test_lap_prefers_preceding_carer_when_anchors_coincide(self):
        seats = [_seat(0, CARER), _seat(0, CARER), _seat(0, LAP_CHILD)]
        np.testing.assert_array_equal(parents(seats), [-1, -1, 1])

    def test_children_in_adjacent_seats_use_distinct_parents(self):
        seats = [_seat(0), _seat(0.76, CHILD), _seat(1.52, CHILD), _seat(2.28)]
        np.testing.assert_array_equal(parents(seats), [-1, 0, 3, -1])

    def test_chooses_two_pairs_when_the_closest_pair_would_block_them(self):
        seats = [_seat(0), _seat(0.82, CHILD), _seat(1.48), _seat(2.35, CHILD)]
        np.testing.assert_array_equal(parents(seats), [-1, 0, -1, 2])

    def test_flanked_child_has_one_nearby_parent(self):
        seats = [_seat(0), _seat(0.9, CHILD), _seat(1.6)]
        np.testing.assert_array_equal(parents(seats), [-1, 2, -1])

    def test_flags_staff_carers_and_standing_fans_are_ineligible(self):
        for role, pose in ((0, BEARERS[0]), (-2, 2), (CARER, 2), (-1, POSES + 2)):
            with self.subTest(role=role, pose=pose):
                seats = [_seat(0, CHILD), _seat(0.76, role, pose=pose)]
                np.testing.assert_array_equal(parents(seats), [-1, -1])

    def test_aisles_rows_and_opposite_facing_seats_break_pairs(self):
        for adult in (
            _seat(1.5),
            _seat(0.74, z=0.38),
            _seat(0.08, y=0.72),
            _seat(0.78, angle=np.pi),
        ):
            with self.subTest(anchor=adult[:6]):
                np.testing.assert_array_equal(
                    parents([_seat(0, CHILD), adult]), [-1, -1]
                )

    def test_scaled_turned_and_mirrored_seats_keep_their_pair(self):
        seats = np.stack(
            [_seat(0, CHILD, angle=-0.21), _seat(0.87, y=0.14, angle=0.17)]
        )
        angle = 0.9
        rotation = np.array(((cos(angle), sin(angle)), (-sin(angle), cos(angle))))
        seats[:, :2] = 250 + 0.26 * (seats[:, :2] @ rotation)
        seats[:, 4:6] = seats[:, 4:6] @ rotation
        seats[:, 3] *= 0.26
        seats[:, 6] = (1.1, -0.9)
        seats[0, 14] *= 0.26
        seats.setflags(write=False)
        result = parents(seats)
        np.testing.assert_array_equal(result, [1, -1])
        np.testing.assert_array_equal(result, parents(seats))
        self.assertEqual(result.dtype, np.intp)

    def test_empty_roster_has_no_pairs(self):
        self.assertEqual(parents([]).shape, (0,))


class SpectatorNeighboursTests(unittest.TestCase):
    def assert_pairs(self, seats, expected):
        first, second = neighbours(seats, parents(seats))
        self.assertEqual(first.dtype, np.intp)
        self.assertEqual(second.dtype, np.intp)
        self.assertEqual(list(zip(first, second, strict=True)), expected)

    def test_neighbours_maximize_participation_then_prefer_a_shorter_reach(self):
        seats = [_seat(x) for x in (0, 0.82, 1.48, 2.35, 4, 4.85, 5.6)]
        self.assert_pairs(seats, [(0, 1), (2, 3), (5, 6)])

    def test_parents_children_and_other_occupied_seats_block_neighbours(self):
        seats = [_seat(0), _seat(0.74), _seat(1.44, CHILD), _seat(2.2), _seat(2.96)]
        np.testing.assert_array_equal(parents(seats), [-1, -1, 1, -1, -1])
        self.assert_pairs(seats, [(3, 4)])

        for occupied in (
            [_seat(0.4, CARER), _seat(0.4, LAP_CHILD)],
            [_seat(0.4, -2)],
            [_seat(0.4, 0, pose=BEARERS[0])],
            [_seat(0.4, pose=BEARERS[0])],
            [_seat(0.4, pose=-1)],
            [_seat(0.4, pose=2 * POSES)],
        ):
            with self.subTest(occupied=occupied):
                self.assert_pairs([_seat(0), *occupied, _seat(0.8)], [])

    def test_standing_and_seated_neighbours_pair_separately(self):
        seats = [
            _seat(0),
            _seat(0.72, pose=POSES + 2, angle=-0.34),
            _seat(1.45, y=0.26, z=0.04, pose=POSES + 7, angle=0.34),
            _seat(2.26),
            _seat(3),
        ]
        self.assert_pairs(seats, [(1, 2), (3, 4)])

    def test_neighbours_stay_on_their_row_and_side_of_the_aisle(self):
        for adult in (
            _seat(1.5),
            _seat(0.74, z=0.38),
            _seat(0.81, y=0.67),
            _seat(0.08, y=0.72),
            _seat(0.78, angle=np.pi),
        ):
            with self.subTest(anchor=adult[:6]):
                self.assert_pairs([_seat(0), adult], [])
        self.assert_pairs([_seat(0, pose=POSES), _seat(1.12, pose=POSES)], [])

    def test_missing_seat_on_narrow_bench_breaks_neighbours(self):
        seats = [_seat(x) for x in (0, 0.55, 1.13, 2.21, 2.8, 3.35)]
        self.assert_pairs(seats, [(0, 1), (4, 5)])

    def test_neighbours_support_read_only_pixel_scaled_anchors(self):
        seats = np.stack([_seat(0), _seat(0.73, angle=0.16), _seat(2.19)])
        angle = 0.9
        rotation = np.array(((cos(angle), sin(angle)), (-sin(angle), cos(angle))))
        seats[:, :2] = 250 + 0.26 * (seats[:, :2] @ rotation)
        seats[:, 4:6] = seats[:, 4:6] @ rotation
        seats[:, 3] *= 0.26
        seats[:, 6] = (1.1, -0.9, -1.0)
        seats.setflags(write=False)
        self.assert_pairs(seats, [(0, 1)])
        self.assert_pairs(seats, [(0, 1)])

    def test_neighbours_handle_an_empty_or_single_person_roster(self):
        for seats in ([], [_seat(0)], [_seat(0, LAP_CHILD), _seat(0, LAP_CHILD)]):
            with self.subTest(size=len(seats)):
                self.assert_pairs(seats, [])


if __name__ == "__main__":
    unittest.main()
