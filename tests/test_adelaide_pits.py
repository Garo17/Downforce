"""Check garage scenery independently of the live pit crew."""

import random
import unittest
from collections import Counter

import numpy as np

from downforce.adelaide_ads import ART, EDS, EDS_PODIUM, EDS_TILE, PARC_FERME
from downforce.adelaide_pits import _DECKING, _mechanic, _tool_chest, garage
from downforce.goldstone import _Mesh, _Site
from downforce.spectator_mesh import LEGS, model


class AdelaidePitsTests(unittest.TestCase):
    def test_title_sponsor_runs_along_the_garage_lintel_below_the_roof(self):
        mesh = _Mesh()
        garage(_Site(mesh, (0, 0), (0, 1)), random.Random(1995), False)
        self.assertEqual([ART[layer] for _, layer, *_ in mesh.posters], [EDS] * 6)
        for first, *_ in mesh.posters:
            points = np.asarray(mesh.faces[first : first + 2]).reshape(-1, 3)
            self.assertTrue((points[:, 2] < 4).all())
            self.assertGreater(points[:, 2].min(), 3)
        self.assertLess(mesh.vertices()[:, 1].max(), 5.6)

    def test_podium_and_parc_ferme_have_distinct_signs(self):
        mesh = _Mesh()
        garage(_Site(mesh, (0, 0), (0, 1)), random.Random(1995), True)
        signs = Counter(ART[layer] for _, layer, *_ in mesh.posters)
        self.assertEqual(signs, {EDS: 3, EDS_PODIUM: 1, EDS_TILE: 24, PARC_FERME: 1})
        title = next(face for face, layer, *_ in mesh.posters if ART[layer] == EDS_PODIUM)
        parc_ferme = next(face for face, layer, *_ in mesh.posters if ART[layer] == PARC_FERME)
        title_points = np.asarray(mesh.faces[title : title + 2]).reshape(-1, 3)
        parc_points = np.asarray(mesh.faces[parc_ferme : parc_ferme + 2]).reshape(-1, 3)
        self.assertLess(title_points[:, 0].max(), parc_points[:, 0].min())
        self.assertGreater(title_points[:, 2].min(), parc_points[:, 2].max())
        # The separate live officials' room sits on this level landing.
        self.assertAlmostEqual(float(mesh.vertices()[:, 2].max()), 7.69, places=4)

    def test_upper_deck_fittings_keep_the_crowd_and_scenery_sequence(self):
        for podium, count, next_draw in (
            (False, 97, 0.9570650054612319),
            (True, 57, 0.056316285979945535),
        ):
            with self.subTest(podium=podium):
                mesh = _Mesh(spectators=[])
                rng = random.Random(1995)
                garage(_Site(mesh, (0, 0), (0, 1)), rng, podium)
                crowd = [seat for seat in mesh.seats if seat[3] > 4]
                self.assertEqual(len(crowd), count)
                self.assertEqual(rng.random(), next_draw)
                if podium:
                    self.assertTrue(all(seat[1] > -3 for seat in crowd))
                xyz = mesh.vertices()[:, :3]
                np.testing.assert_allclose(xyz.min(axis=0), (-15.03, -5.685, 0), atol=1e-5)
                np.testing.assert_allclose(xyz.max(axis=0)[:2], (15.03, 5.52), atol=1e-5)

    def test_both_deck_rows_support_the_spectators_feet(self):
        mesh = _Mesh(spectators=[])
        garage(_Site(mesh, (0, 0), (0, 1)), random.Random(1995), False)
        faces = np.asarray(mesh.faces)
        decking = faces[np.asarray(mesh.colours) == _DECKING]
        front_tread = decking[:, :, 1].min(axis=1) > 4.3
        deck_columns = faces[(faces[:, :, 1].min(axis=1) > 4.7) &
                             (faces[:, :, 2].min(axis=1) > 3.9) &
                             (np.ptp(faces[:, :, 2], axis=1) > 2)]
        for front in (False, True):
            tread = decking[front_tread == front].reshape(-1, 3)
            for seat in mesh.seats:
                y, z, size, cosine, sine, breadth = seat[2:8]
                if z < 4 or (y > 4) != front or seat[-3] != -1:
                    continue
                body = model(seat[-1])
                shoes = body[body[:, 9] == LEGS + 0.75, :3]
                shoe_y = y + size * (sine * breadth * shoes[:, 0] + cosine * shoes[:, 1])
                # The spectator shader adds .09 body units to the seated pose.
                sole = z + size * (shoes[:, 2].min() + 0.09)
                self.assertGreaterEqual(shoe_y.min(), tread[:, 1].min())
                self.assertLessEqual(shoe_y.max(), tread[:, 1].max())
                self.assertLess(shoe_y.max(), deck_columns[:, :, 1].min())
                self.assertGreaterEqual(sole, tread[:, 2].max())
                self.assertLess(sole - tread[:, 2].max(), 0.08)

    def test_ground_crew_keep_the_original_scenery_draw_sequence(self):
        old, new = random.Random(37), random.Random(37)
        for _ in range(12):
            # The original uniformed garage figures consumed four placement
            # draws followed by a skin choice and a cap choice. Spectators
            # now draw their shirt colours separately.
            for _placement in range(4):
                old.random()
            old.randrange(4)
            old.randrange(8)
            mesh = _Mesh()
            _mechanic(_Site(mesh, (0, 0), (0, 1)), new, 0, 0x224488)
            self.assertEqual(old.getstate(), new.getstate())
            vertices = mesh.vertices()
            self.assertEqual(len(vertices), len(mesh.faces) * 3)
            self.assertLess(len(mesh.faces), 400)
            self.assertAlmostEqual(vertices[:, 2].min(), 0.05)
            self.assertTrue(1.7 < vertices[:, 2].max() < 1.95)
            # The figure needs depth and visible side faces on angled shots.
            self.assertGreater(np.ptp(vertices[:, 1]), 0.25)
            self.assertGreater(np.abs(vertices[:, 3]).max(), 0.8)

    def test_chest_sits_on_floor_between_rear_wall_and_crew(self):
        mesh = _Mesh()
        _tool_chest(_Site(mesh, (0, 0), (0, 1)), -1.27, 0x224488)
        xyz = mesh.vertices()[:, :3]
        self.assertAlmostEqual(xyz[:, 2].min(), 0.05)
        self.assertTrue(((xyz[:, 1] > 2.98) & (xyz[:, 1] < 4)).all())
        self.assertLess(xyz[:, 0].max(), -0.5)
