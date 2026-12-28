"""Adelaide's aerial scenery shares the survey grid and leaves the course clear."""

import random
import unittest

import numpy as np
import pygame as pg

from downforce.adelaide import CIRCUIT, cross_sections
from downforce.adelaide_paddock import _BAYS, build_paddock, paint_paddock
from downforce.adelaide_suburbs import _LIGHTS, building, paint_building
from downforce.adelaide_surrounds import (
    BORDER,
    base_image,
    build_surrounds,
    classic_details,
    district,
)
from downforce.adelaide_trees import _leaf_layer, crown
from downforce.adelaide_villages import build_concourses, build_villages, paint_villages
from downforce.goldstone import _cell, _Grounds, _Mesh
from downforce.terrain import Terrain
from downforce.track import BARRIER, ROAD, Track


class AdelaideSurroundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.road, cls.normal, _ = cross_sections(cls.track)

    def test_meshes_clear_the_road_and_walls(self):
        for build, args in (
            (build_surrounds, ()),
            (build_concourses, ()),
            (build_villages, ()),
            (build_paddock, (self.road, self.normal)),
        ):
            with self.subTest(component=build.__name__):
                mesh = _Mesh()
                build(_Grounds(self.track, mesh), *args)
                xy = mesh.vertices()[:, :2]
                self.assertGreater(len(xy), 0)
                for points in (xy, xy.reshape(-1, 3, 2).mean(axis=1)):
                    cells = _cell(self.track, points)
                    self.assertFalse(np.isin(cells, (ROAD, BARRIER)).any())

    def test_classic_paint_clears_the_road_and_walls(self):
        protected = np.isin(self.track.cells.T, (ROAD, BARRIER))
        image = pg.Surface(protected.shape)
        for paint, args in (
            (classic_details, (self.track, 2)),
            (paint_villages, (2, True)),
            (paint_paddock, (2, self.road, self.normal, True)),
        ):
            with self.subTest(component=paint.__name__):
                image.fill(0)
                paint(image, *args)
                pixels = pg.surfarray.array2d(image)
                self.assertTrue(pixels.any())
                self.assertEqual(np.count_nonzero(pixels[protected]), 0)

    def test_hospitality_guests_stand_on_the_level_marquee_floors(self):
        mesh = _Mesh(spectators=[])
        build_paddock(_Grounds(self.track, mesh), self.road, self.normal)
        terrain = Terrain(self.track)
        vertices = mesh.vertices(terrain)
        guests = np.asarray(mesh.spectators)
        supports = np.asarray(mesh.seats)
        tents = 0
        for a, b, x, y in mesh.foundations:
            # Freestanding queues can share the preceding face index, but
            # only the guests inside are anchored above ground level.
            start, end = supports[:, 0].searchsorted((a, b))
            group = guests[start:end][supports[start:end, 3] > 0]
            if not len(group):
                continue
            tents += 1
            self.assertEqual(len(group), 8)
            # The largest horizontal face is the floor under the tables.
            faces = vertices[3 * a : 3 * b].reshape(-1, 3, 10)
            flat = faces[faces[:, 0, 5] > 0.999]
            areas = np.linalg.norm(np.cross(flat[:, 1, :3] - flat[:, 0, :3],
                                            flat[:, 2, :3] - flat[:, 0, :3]), axis=1)
            floor = flat[areas.argmax(), 0, 2]
            np.testing.assert_allclose(group[:, 2], floor, atol=1e-5)
            self.assertGreater(floor, terrain.sample(x, y))
        self.assertEqual(tents, len(_BAYS) + 1)

    def test_streets_and_lake_share_the_survey_coordinates(self):
        plan = district(self.track)
        size = self.track.cells.shape[::-1]
        image = base_image(self.track, size)
        self.assertEqual(image.get_size(), size)
        # Flinders Street and the approach to Britannia continue out of the survey.
        for x, y, outside in ((0, 529, -1), (size[0] - 1, 620, size[0] // 2)):
            self.assertEqual(
                image.get_at((x, 2 * y)),
                plan.ground.get_at((BORDER + outside, BORDER + y)),
            )
        lake = image.get_at((2 * 200, 2 * 204))
        island = image.get_at((2 * 250, 2 * 205))
        self.assertGreater(lake.b, lake.r)
        self.assertGreater(island.g, island.b)
        # The shoal catches more light than the middle of the pool, and
        # the water shading stops at the bridge rather than tinting its deck.
        shore = image.get_at((2 * 150, 2 * 204))
        self.assertGreater(shore.g, lake.g + 20)
        self.assertEqual(image.get_at((2 * 251, 2 * 164))[:3], (220, 196, 156))

    def test_glazed_roofs_face_one_direction_on_both_sides_of_the_street(self):
        # Sample each steep pane in plan, where it must sit above the same
        # strip of glazing as in 3D even when the facade faces the other way.
        for front in ((0, 1), (0, -1)):
            house = ((32, 33), front, 24, 20, 7, 0xAA7755, 0x909088, False)
            mesh = _Mesh()
            building(mesh, *house)
            image = pg.Surface((256, 256))
            paint_building(image, 4, *house)
            panes = [face for face, ink in zip(mesh.faces, mesh.colours) if ink == _LIGHTS]
            self.assertGreater(len(panes), 2)
            for a, b, c in np.array(panes):
                self.assertGreater(np.cross(b - a, c - a)[0], 0)
                x, y, _ = (a + b + c) * (4 / 3)
                self.assertEqual(image.get_at((round(x), round(y))), pg.Color(_LIGHTS << 8 | 255))

    def test_tree_layers_and_corners_survive_mesh_packing(self):
        # The colour and shadow shaders both decode these material values.
        rng = random.Random(19)
        for gum in (False, True):
            mesh = _Mesh()
            crown(mesh, rng, 10, 20, 4, 6, 5, (0x385438, 0x527552, 0x91AB65), gum=gum)
            vertices = mesh.vertices().reshape(-1, 6, 10)
            self.assertGreater(len(vertices), 0)
            self.assertTrue((vertices[:, :, 8] >= 0).all())  # No billboard tags.
            codes = -vertices[:, :, 9].astype(int) - 1
            for panel in codes:
                np.testing.assert_array_equal(panel % 4, [0, 1, 3, 0, 3, 2])
                self.assertTrue((panel // 4 == panel[0] // 4).all())
                self.assertIn(panel[0] // 4, range(4, 8) if gum else range(4))

    def test_leaves_have_clear_margins_and_premultiplied_shade(self):
        for gum in (False, True):
            image = _leaf_layer(random.Random(27), gum)
            tone, coverage = image[:, :, 0], image[:, :, 1]
            self.assertTrue((tone <= coverage).all())
            self.assertFalse(coverage[[0, -1]].any() or coverage[:, [0, -1]].any())
            # Even the last mip level needs to cover the middle of the spray.
            self.assertGreater(coverage.mean() / 255, 0.34)

    def test_classic_roofs_follow_the_building_plots(self):
        plan = district(self.track)
        image = pg.Surface(self.track.cells.shape[::-1])
        classic_details(image, self.track, 2)
        inside = matched = 0
        for (x, y), (u, v), _, depth, _, _, roof, _ in plan.houses:
            # Sample behind the ridge, away from the shaded front of the roof.
            point = (int(2 * (x - u * depth / 4)), int(2 * (y - v * depth / 4)))
            if image.get_rect().collidepoint(point):
                inside += 1
                matched += image.get_at(point) == pg.Color((roof << 8) | 255)
        self.assertLess(inside, len(plan.houses))
        # Allow the occasional tree canopy over a roof.
        self.assertGreater(matched, inside // 2)
