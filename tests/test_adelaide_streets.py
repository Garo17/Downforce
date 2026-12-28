"""East End street furniture respects the race barriers and CBD sightline."""

import unittest

import numpy as np

from downforce.adelaide import CIRCUIT, cross_sections, wall_distances
from downforce.adelaide_city import TOWERS
from downforce.adelaide_streets import _INTERSECTIONS, _SIGNAL_LENSES, streetscape
from downforce.goldstone import _cell, _Grounds, _Mesh
from downforce.terrain import Terrain
from downforce.track import BARRIER, ROAD, Track


class EastEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.road, cls.normal, _ = cross_sections(cls.track)
        mesh = _Mesh()
        streetscape(_Grounds(cls.track, mesh), cls.road, cls.normal)
        cls.geometry = mesh.vertices(cls.terrain)
        cls.vertices = cls.geometry[:, :3]

    def test_closed_streets_finish_outside_the_barriers(self):
        points = self.vertices[:, :2]
        for sample in (points, points.reshape(-1, 3, 2).mean(axis=1)):
            cells = _cell(self.track, sample)
            self.assertFalse(np.isin(cells, (ROAD, BARRIER)).any())

    def test_flinders_street_view_to_tower_roofs(self):
        # At turn 6, buildings and trees on the closed street need to leave
        # the view west through the gap between the two rows of shopfronts.
        x, y = self.track._base[946]
        eye = self.terrain.sample(x, y) + 0.85
        px, py, pz = self.vertices.T
        for tower in TOWERS[:3]:
            with self.subTest(tower=tower.name):
                fraction = (x - px) / (x - tower.x)
                centre = y + fraction * (tower.y - y)
                near = (fraction > 0) & (abs(py - centre) < 2)
                roof = eye + fraction * (tower.ground + tower.height - eye)
                self.assertTrue(near.any())
                self.assertTrue((pz[near] < roof[near]).all())

    def test_signal_heads_face_the_approach_above_the_fence(self):
        left_wall, _ = wall_distances(self.track)
        fence = self.road - left_wall[:, None] * self.normal
        amber = np.array([(_SIGNAL_LENSES[1] >> bits) & 255 for bits in (16, 8, 0)])
        lenses = self.geometry[(np.rint(self.geometry[:, 6:9] * 255) == amber).all(axis=1)]
        for i, setback, _ in _INTERSECTIONS:
            with self.subTest(station=i):
                pole = self.road[i] - setback * self.normal[i]
                nearby = lenses[np.linalg.norm(lenses[:, :2] - pole, axis=1) < 3]
                # The lower head, if fitted, faces the closed cross street.
                main = nearby[nearby[:, 2] > nearby[:, 2].max() - 0.4]
                target = main[:, :3].mean(axis=0)
                eye = self.road[i - 24] - 1.5 * self.normal[i - 24]
                ray = target[:2] - eye
                face = main[:, 3:5].mean(axis=0)
                self.assertGreater(-face @ ray / np.linalg.norm(ray), 0.95)

                segment = fence[i - 40 : i + 16]
                # Find where the ray to the lens meets the fence in plan.
                offsets = segment[:-1] - eye
                spans = np.diff(segment, axis=0)
                along = np.broadcast_to(ray, spans.shape)
                crossing_lines = np.stack((along, -spans), axis=-1)
                t, u = np.linalg.solve(crossing_lines, offsets[..., None])[..., 0].T
                crossing = t[(0 < t) & (t < 1) & (0 <= u) & (u <= 1)]
                self.assertGreater(len(crossing), 0)
                wall = eye + crossing[:, None] * ray
                wire_z = self.terrain.sample(*wall.T) + 3.55
                eye_z = self.terrain.sample(*eye) + 0.85
                self.assertTrue((eye_z + crossing * (target[2] - eye_z) > wire_z).all())
