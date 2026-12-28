"""Check sightlines and privacy walls in the upper pit garages."""

import random
import unittest

import numpy as np

from downforce.adelaide_pits import garage
from downforce.goldstone import _Mesh, _Site


def _segment_hits(faces, start, end):
    """Test both sides of each triangle crossed by the sightline."""
    direction = np.subtract(end, start)
    a, b, c = faces.transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    facing = normal @ direction
    nonparallel = np.abs(facing) > 1e-9
    a, b, c, normal = (part[nonparallel] for part in (a, b, c, normal))
    fraction = np.einsum("ij,ij->i", normal, a - start) / facing[nonparallel]
    point = start + fraction[:, None] * direction
    hits = (fraction >= 0) & (fraction <= 1)
    for first, second in ((a, b), (b, c), (c, a)):
        edge_side = np.cross(second - first, point - first)
        hits &= np.einsum("ij,ij->i", normal, edge_side) >= -1e-9
    return hits.any()


class AdelaideBoxesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mesh = _Mesh(spectators=[])
        garage(_Site(mesh, (0, 0), (0, 1)), random.Random(1995), False)
        cls.faces = np.asarray(mesh.faces)

    def test_each_box_has_a_clear_view_from_the_rear_to_the_deck(self):
        for x in (-10, 0, 10):
            with self.subTest(box_centre=x):
                self.assertFalse(_segment_hits(self.faces, (x, -5.8, 5.5), (x, 2.6, 5.5)))

    def test_partitions_block_views_between_adjacent_boxes(self):
        for x in (-5, 5):
            for y in (-4.1, -1.5, 0.1, 2.4):
                for z in (4.1, 5.5, 6.0):
                    with self.subTest(partition=x, depth=y, height=z):
                        self.assertTrue(_segment_hits(self.faces, (x - 0.25, y, z), (x + 0.25, y, z)))

    def test_shared_rear_passage_runs_behind_all_three_rooms(self):
        for z in (4.1, 5.5, 5.9):
            self.assertFalse(_segment_hits(self.faces, (-14.8, -4.9, z), (14.8, -4.9, z)))
        for side in (-1, 1):
            self.assertTrue(_segment_hits(self.faces, (side * 14.8, -4.9, 4.5),
                                          (side * 15.2, -4.9, 4.5)))

    def test_lounge_occupants_stay_inside_the_regular_pavilions(self):
        for pavilion in range(7):
            mesh = _Mesh(spectators=[])
            garage(_Site(mesh, (0, 0), (0, 1)), random.Random(1995), pavilion == 6,
                   pavilion=pavilion)
            lounge = [(x, y) for _, x, y, z, *_ in mesh.seats if y < 0 and z > 3]
            if pavilion == 6:
                self.assertFalse(lounge)
                continue
            self.assertEqual(len(lounge), 6)
            for centre in (-10, 0, 10):
                inside = [y for x, y in lounge if abs(x - centre) < 4.8]
                self.assertEqual(len(inside), 2)
                self.assertTrue(all(-4 < y < 0 for y in inside))
