"""The long Australian GP route and the gameplay surfaces built from it."""

import itertools
import json
import math
import os
import unittest
from unittest.mock import patch

import numpy as np

from downforce import adelaide_parody
from downforce.adelaide import cross_sections, half_widths, hills_mesh
from downforce.adelaide_ads import (
    ADELAIDE,
    ART,
    BRAKING_BOARDS,
    BRIDGES,
    EDS,
    EDS_PLATE,
    EDS_PODIUM,
    SIZE,
    WALL_RUNS,
    ad_layer,
    artwork,
    wall_prints,
)
from downforce.adelaide_city import TOWERS, city_mesh
from downforce.adelaide_grandstands import plan as seating_plan
from downforce.adelaide_lane import BOXES, DECISION, REJOIN
from downforce.adelaide_park import STANDS
from downforce.app import ASSETS, list_circuits
from downforce.championship import CALENDAR
from downforce.goldstone import _borders, _cell, scenery_mesh
from downforce.grand_prix import GrandPrix
from downforce.pack import grid
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.renderer3d import _road_mask
from downforce.strategy import Stop
from downforce.terrain import Terrain, profile
from downforce.track import BARRIER, ROAD, LapTimer, Track
from downforce.track_design import build_track


class AdelaideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(ASSETS / "Adelaide_1995.json")

    def test_long_clockwise_grand_prix_course(self):
        track = self.track
        self.assertIn(track.path, list_circuits()[len(CALENDAR) :])
        self.assertAlmostEqual(track.length, 3780, places=2)
        self.assertEqual(track.turns, 16)
        design = build_track(json.loads(track.path.read_text(encoding="utf-8")))
        start = design.pieces.index(design.start)
        lap = design.pieces[start:] + design.pieces[:start]
        turns = [p.turn for p in lap if p.turn]
        self.assertAlmostEqual(sum(turns), -math.tau)
        # Senna, East Terrace, Banana, Stag, Brewery, Britannia and Victoria Park.
        self.assertEqual("".join("L" if t > 0 else "R" for t in turns), "LRLRLRLRRRRLLLRR")
        self.assertGreater(design.straights[5].length, 2 * design.straights[7].length)
        self.assertGreater(design.straights[8].length, 300)  # Jones
        self.assertGreater(design.straights[9].length, 830)  # Brabham
        dx, dy = track.gates[0].forward
        self.assertLess(dx, 0)
        self.assertLess(dy, 0)

    def test_grid_timing_and_street_walls(self):
        track = self.track
        self.assertEqual(len(grid(track)), 6)
        for rail, *_ in _borders(track):
            self.assertTrue(np.isfinite(rail).all())
            self.assertGreater((_cell(track, rail) == BARRIER).mean(), 0.98)
        timer = LapTimer(track)
        previous = track.spawn[:2]
        for point in track.route + track.route[:1]:
            self.assertEqual(track.surface_at(*point), ROAD)
            timer.step(previous, point, 1 / 30)
            previous = point
        self.assertEqual(timer.laps, 1)
        self.assertFalse(timer.invalid)

    def test_barriers_follow_each_side_of_the_street(self):
        track = self.track
        road, normal, (left, right) = cross_sections(track)
        self.assertLess(left[1110], 1.5)  # East Terrace
        self.assertGreater(right[76], 5)  # pit exit
        self.assertGreater(left[2710], 10)  # Britannia
        self.assertGreater(left[3450], 10)  # Victoria Park hairpin
        for side, gap in ((-1, left), (1, right)):
            # Sample inside each rendered block, including the joins.
            wall = road + normal * side * (half_widths()[:, None] + gap[:, None] + 0.55)
            self.assertTrue((_cell(track, wall) == BARRIER).all())
            self.assertTrue((_cell(track, road + normal * side * 5.3) == ROAD).all())

    def test_street_surface_and_survey(self):
        track = self.track
        terrain = Terrain(track)
        levels = profile(track, len(track.route) + 1)
        self.assertAlmostEqual(levels[0], levels[-1])
        self.assertAlmostEqual(levels[0], 48.31, delta=0.1)
        self.assertAlmostEqual(levels[620] - levels[370], 5.19, delta=0.15)  # Wakefield
        self.assertAlmostEqual(levels[1560], 38.0, delta=0.1)  # road above the creek
        self.assertAlmostEqual(levels[2710], 51.38, delta=0.1)  # Britannia
        self.assertLess(np.max(abs(np.diff(levels))), 0.06)
        np.testing.assert_allclose(terrain.sample(*track._base.T), levels[:-1], atol=0.06)
        self.assertGreater(track.bump_at(*track.route[316]), 0)
        self.assertEqual(track.bump_at(*track.route[500]), 0)

    def test_grip_and_drainage_follow_the_street_profile(self):
        track = self.track
        road, normal, _ = cross_sections(track)
        width = half_widths()
        self.assertLess(width[872], 6)
        self.assertGreater(width[2688], 7)
        self.assertLess(width[872], width[948])
        for side in (-1, 1):
            interior = road + normal * side * (width - 0.4)[:, None]
            self.assertTrue((_cell(track, interior) == ROAD).all())
            for i in (225, 515, 872, 1050, 1540, 2020, 2345, 2688, 3450):
                point = road[i] + normal[i] * side * (width[i] + 0.4)
                self.assertNotEqual(track.surface_at(*point), ROAD)
        # Average both sides to cancel the crossfall already in the DEM.
        i = 1050
        edges = [road[i] + d * normal[i] for d in (-5, 5)]
        centre = track.height_at(*road[i])
        self.assertGreater(centre - np.mean([track.height_at(*p) for p in edges]), 0.04)
        for p in edges:
            self.assertLess(track.drainage_at(*p), track.drainage_at(*road[i]))
        self.assertGreater(track.drainage_at(*road[i]), track.drainage_at(*road[1108]))
        np.testing.assert_array_equal(_road_mask(track) >= 128, track.cells == ROAD)

    def test_pit_lane_and_blends_time_a_real_lap(self):
        track = self.track
        road, normal, _ = cross_sections(track)
        s = np.arange(-300, 3481)
        # First cross the pit line, then complete the lap back through it.
        offset = np.interp(s, [DECISION, -219, 54, REJOIN], [0, 11, 11, 0])
        line = road[s] + normal[s] * offset[:, None]
        self.assertTrue((_cell(track, line) == ROAD).all())
        self.assertEqual(track.surface_at(*(road[-100] + 7.6 * normal[-100])), BARRIER)
        timer = LapTimer(track)
        for a, b in itertools.pairwise(np.concatenate((line, line[1:301]))):
            timer.step(a, b, 1 / 20)
        self.assertFalse(timer.invalid)
        self.assertEqual(timer.laps, 1)
        self.assertAlmostEqual(timer.last, 189, places=4)

    def test_guided_stop_uses_the_box_and_survives_a_resume(self):
        practice = Practice(self.track)

        def race():
            return GrandPrix(practice, 3, 1968, reliability="off", order=range(6))

        gp = race()
        gp.pits.schedule(0, [Stop(1, 1, 6)])
        # Set up the final hairpin with the previous 30 gates earned.
        for i in range(1, 6):
            gp.race.retire(i)
        gp.countdown = 0
        car = gp.cars[0]
        for s in range(len(self.track.route) + DECISION - 2):
            old = [(c.x, c.y) for c in gp.cars]
            car.x, car.y = self.track.route[s]
            gp.race.step(old)
        dx, dy = self.track.gates[0].forward
        car.heading = math.atan2(dy, dx)
        car.vx, car.vy = 18 * dx, 18 * dy
        gp.pack.drivers[0].index = s
        phases = set()
        for _ in range(120 * 45):
            previous = car.x, car.y
            gp.step()
            self.assertLess(math.dist(previous, (car.x, car.y)), 0.5)
            self.assertEqual(self.track.surface_at(car.x, car.y), ROAD)
            visit = gp.pits.visits[0]
            if visit:
                if visit.phase == "service" and "service" not in phases:
                    station, lateral = gp.pits.route.project(car)
                    self.assertAlmostEqual(station, BOXES[0], places=3)
                    self.assertAlmostEqual(lateral, 15.5)
                    saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
                    gp = race()
                    restore(gp, saved)
                    car = gp.cars[0]
                phases.add(visit.phase)
            elif phases:
                break
        self.assertTrue({"in", "service", "out"} <= phases)
        self.assertEqual(gp.race.timers[0].laps, 1)
        self.assertEqual(sorted(gp.race._stamps[0]), list(range(34)))
        self.assertEqual(len(gp.pits.history[0]), 1)
        self.assertEqual(gp.stints[0].compound, 1)
        self.assertGreaterEqual(gp.pits.route.project(car)[0], REJOIN)

    def test_hills_follow_the_survey_and_move_relative_to_the_driver(self):
        vertices, indices = hills_mesh()
        self.assertTrue(np.isfinite(vertices).all())
        self.assertLess(indices.max(), len(vertices))
        # Exclude the transmission towers when measuring the bare ridge.
        x, y, z = vertices[vertices[:, 5] > 0, :3].T
        summit = z.argmax()
        # Azimuth clockwise from true north and elevation above level,
        # from the full-resolution DEM at the line, Rundle and Brabham.
        for station, azimuth, elevation in (
            (0, 121.4, 3.86),
            (1580, 123.3, 3.55),
            (2248, 123.8, 3.72),
        ):
            px, py = self.track.route[station]
            eye = self.track.height_at(px, py) + 0.85
            distance = np.hypot(x - px, y - py)
            bearing = np.degrees(np.arctan2(x - px, py - y)) % 360
            angle = np.degrees(np.arctan2(z - eye, distance))
            self.assertAlmostEqual(bearing[summit], azimuth, delta=0.25)
            self.assertAlmostEqual(angle[summit], elevation, delta=0.05)
            if station == 0:
                self.assertAlmostEqual(distance[summit], 9550, delta=60)
                for direction, height in ((59, 2.1), (90, 2.9), (131, 3.5), (180, 2.0)):
                    sector = (np.abs(bearing - direction) < 0.5) & (distance > 1600)
                    self.assertAlmostEqual(angle[sector].max(), height, delta=0.15)
                self.assertLess(angle[(abs(bearing - 270) < 15) & (distance > 1600)].max(), 1)

    def test_1995_city_heights_and_sightlines(self):
        vertices = city_mesh()
        self.assertTrue(np.isfinite(vertices).all())
        x, y, z = vertices[:, :3].T
        self.assertEqual(len(TOWERS), 9)
        for tower in TOWERS:
            with self.subTest(tower=tower.name):
                self.assertLessEqual(tower.year, 1995)
                self.assertLess(tower.x, 0)
                roof = tower.ground + tower.height
                footprint = (abs(x - tower.x) < 27) & (abs(y - tower.y) < 27)
                self.assertTrue(np.any(footprint & (abs(z - roof) < 0.01)))
        # The State Bank tower was tallest. The Black Stump already had its
        # 10 m aerial, but the post-2000 extension had not been fitted.
        self.assertAlmostEqual(z.max(), 44.7 + 131.6, places=3)
        aerial = (abs(x + 881) < 2) & (abs(y - 335) < 2)
        self.assertAlmostEqual(z[aerial].max(), 44.9 + 103 + 10, places=3)
        # The East End crane's jib clears the roofs and stays below the CBD towers.
        crane = (abs(x + 141) < 13) & (abs(y - 637) < 35) & (z > 80)
        self.assertGreater(np.ptp(y[crane]), 60)
        self.assertAlmostEqual(z[crane].max(), 112)
        # From the timing line 91 King William is west-northwest and about
        # two kilometres away, well beyond the old scenery clipping plane.
        top = vertices[z == z.max(), :3]
        dx, dy = top[:, :2].mean(axis=0) - self.track.route[0]
        self.assertAlmostEqual(math.hypot(dx, dy), 2005, delta=20)
        self.assertAlmostEqual(math.degrees(math.atan2(dx, -dy)) % 360, 285.5, delta=0.6)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_distant_pass_preserves_foreground_and_mirrors(self):
        import pygame as pg

        from downforce.identity import current
        from downforce.renderer3d import CircuitRenderer
        from downforce.scene3d import Pose
        from downforce.scenery import Camera
        from downforce.vehicle import Car

        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        render = CircuitRenderer(self.track)
        self.addCleanup(render.close)
        cam = Camera(self.track, (914, 434))
        surface = pg.Surface(cam.size)
        dx, dy = self.track._direction(2248)
        car = Car(*self.track.route[2248], math.atan2(dy, dx))
        poses = (Pose.sample(0, car, render.terrain),)
        for mode in (1, 3, 4):
            render.draw(surface, cam, poses, 0, mode, 0.0, current().paint)
            # Sky and distant land alone leave the bottom of the frame flat.
            self.assertGreater(pg.surfarray.array3d(surface)[:, 270:].std(), 15)
        self.assertGreater(pg.surfarray.array3d(render.mirror)[:, 95:].std(), 10)

    def test_wall_runs_have_whole_marks_on_both_sides(self):
        self.assertEqual(
            {ad.heading for ad in ART},
            {
                "EDS",
                "ADELAIDE",
                "CITY OF ADELAIDE",
                "EDS 1995 AUSTRALIAN GRAND PRIX",
                "PARC FERME",
                "150",
                "100",
                "50",
            },
        )
        self.assertEqual(BRIDGES[32], (ADELAIDE, ADELAIDE))
        for side in (-1, 1):
            strips = wall_prints(side)
            self.assertEqual(ART[strips[100][0]], EDS)
            self.assertNotIn(800, strips)  # Plain East Terrace concrete
            previous = 0
            for start, end, left, right in WALL_RUNS:
                ad = left if side < 0 else right
                self.assertLessEqual(previous, start)
                previous = end
                if ad is None:
                    continue
                step = 8 if ad == ADELAIDE else 4
                self.assertEqual((end - start) % step, 0)
                for i in range(start, end, step):
                    tiles = [strips[j] for j in range(i, i + step, 2)][::-side]
                    self.assertEqual(tiles[0][1], 0)
                    self.assertEqual(tiles[-1][2], 1)
                    for j, (layer, u, v) in enumerate(tiles):
                        self.assertEqual(ART[layer], ad)
                        self.assertLess(u, v)
                        if j:
                            self.assertEqual(tiles[j - 1][2], u)

    def test_advertising_prints_every_panel(self):
        import pygame as pg

        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        for ad in ART:
            with self.subTest(heading=ad.heading):
                image = artwork(ad)
                self.assertEqual(image.get_size(), SIZE)
                self.assertGreater(pg.surfarray.array3d(image).std(axis=(0, 1)).max(), 25)

    def test_original_ads_are_on_the_builtin_circuit_by_default(self):
        with patch.dict(os.environ):
            os.environ.pop("DOWNFORCE_ADELAIDE_ADS", None)
            track = Track(self.track.path)
        self.assertTrue(track.adelaide_parody)
        np.testing.assert_array_equal(track.cells, self.track.cells)
        terrain = Terrain(track)
        mesh = scenery_mesh(track, terrain)
        road, normal, _ = cross_sections(track)
        printed = set(mesh[mesh[:, 8] < 0, 8])
        for ad in adelaide_parody.ART:
            with self.subTest(ad=ad.heading):
                self.assertIn(-1 - ad_layer(ad), printed)
        for station, (side, _, ad) in adelaide_parody.ROADSIDE.items():
            with self.subTest(station=station):
                board = mesh[mesh[:, 8] == -1 - ad_layer(ad)]
                self.assertEqual(len(board), 6)
                offsets = (board[:, :2] - road[station]) @ (side * normal[station])
                self.assertGreater(offsets.min(), track.timing_widths[station, int(side > 0)])
                self.assertFalse((_cell(track, board[:, :2]) == ROAD).any())

    def test_street_rendering_keeps_the_road_clear(self):
        with patch.dict(os.environ, DOWNFORCE_ADELAIDE_ADS="historical"):
            track = Track(self.track.path)
        self.assertFalse(track.adelaide_parody)
        mask = _road_mask(track)
        self.assertEqual(mask.shape, track.cells.shape)
        self.assertFalse(mask[track.cells == BARRIER].any())
        terrain = Terrain(track)
        stands = []
        mesh = scenery_mesh(track, terrain, grandstands=stands)
        self.assertEqual(stands, [(b.x, b.y) for b in seating_plan(track)] + list(STANDS))
        self.assertTrue(np.isfinite(mesh).all())
        # Each printed concrete panel, plate or fascia uses two triangles.
        prints = mesh[mesh[:, 8] < 0]
        road, normal, gaps = cross_sections(track)
        # A one-metre shortfall in setback used to silently drop the brewery
        # during scenery placement. Check the elevated malt silos in the actual mesh.
        silos = mesh[(mesh[:, 6:9] == np.array((154, 131, 114), "f4") / 255).all(axis=1), :3]
        outside = road[1860] - 37 * normal[1860]
        rim = silos[np.linalg.norm(silos[:, :2] - outside, axis=1) < 13]
        self.assertGreater(len(rim), 0)
        self.assertGreater((rim[:, 2] - terrain.sample(*rim[:, :2].T)).max(), 13)
        # Identify the red tip beacons and blue TV heads above the fixed
        # scaffolds. Check the installed models in the terrain-adjusted mesh.
        for colour, minimum, stations in (
            ((195, 33, 25), 11, (204, 805, 1809, 2722, 3430)),
            ((26, 64, 147), 7, (643, 1437, 2955)),
        ):
            points = mesh[(mesh[:, 6:9] == np.array(colour, "f4") / 255).all(axis=1), :3]
            tips = points[points[:, 2] - terrain.sample(*points[:, :2].T) > minimum]
            for i in stations:
                with self.subTest(station=i):
                    nearby = tips[np.linalg.norm(tips[:, :2] - road[i], axis=1) < 40]
                    self.assertGreater(len(nearby), 0)
                    self.assertFalse(np.isin(_cell(track, nearby[:, :2]), (ROAD, BARRIER)).any())
        half = half_widths()
        height = prints[:, 2] - terrain.sample(*prints[:, :2].T)
        self.assertEqual(set(prints[:, 8]), {-1 - i for i in range(len(ART))})
        self.assertEqual((prints[:, 8] == -1 - ART.index(EDS_PODIUM)).sum(), 6)
        # Inspect the installed vertices, including UV direction on both sides.
        low = prints[height < 1.1].reshape(-1, 6, prints.shape[1])
        cursor = 0
        for side in (-1, 1):
            distance = half + gaps[int(side > 0)]
            concrete = road + side * normal * distance[:, None]
            for i, (layer, u, v) in sorted(
                wall_prints(side).items(), key=lambda p: (p[0] + 2) % 3780
            ):
                board = low[cursor]
                cursor += 1
                a, b = (i, i + 2) if side < 0 else (i + 2, i)
                np.testing.assert_allclose(
                    board[:2, :2], concrete[np.array([a, b]) % 3780], atol=0.0002
                )
                np.testing.assert_allclose(board[:2, 6:9], [[u, 0, -1 - layer], [v, 0, -1 - layer]])
                self.assertLess(board[0, 3:5] @ (side * normal[i]), -0.85)
        # One EDS repeat per four-metre section of the actual divider.
        from downforce.adelaide import PIT_IN, PIT_OUT, PIT_WALL

        self.assertEqual(len(low) - cursor, (PIT_OUT - PIT_IN) // 4)
        pit = np.arange(PIT_IN, PIT_OUT, 4)
        np.testing.assert_allclose(
            low[cursor:, 1, :2], road[pit] + normal[pit] * PIT_WALL, atol=0.0002
        )
        self.assertTrue((low[cursor:, :, 8] == -1 - ART.index(EDS)).all())
        # A bridge must read from either direction, including in the rear view.
        bridges = np.isin(prints[:, 8], [-1 - ART.index(ad) for ad in (ADELAIDE, EDS)])
        high = prints[bridges & (height > 5.7)].reshape(-1, 6, prints.shape[1])
        for station, ads in BRIDGES.items():
            delta = high[:, :, :2].mean(axis=1) - road[station]
            faces = high[np.linalg.norm(delta, axis=1) < 12]
            forward = road[station + 1] - road[station - 1]
            for direction, ad in zip((-1, 1), ads, strict=True):
                panels = faces[(faces[:, 0, 3:5] @ forward) * direction > 1.9]
                self.assertEqual(len(panels), 3 if ad == EDS else 1)
                self.assertTrue((panels[:, :, 8] == -1 - ART.index(ad)).all())
        # Check each countdown against its turn-in, including the two longer runs.
        entries = {
            185: 1,
            638: -1,
            795: 1,
            944: -1,
            1424: -1,
            1764: -1,
            2688: -1,
            2944: 1,
            3426: -1,
        }
        backs = prints[prints[:, 8] == -1 - ART.index(EDS_PLATE)].reshape(-1, 6, prints.shape[1])
        self.assertEqual(len(backs), 4)
        for metres, ad in BRAKING_BOARDS.items():
            layer = prints[:, 8] == -1 - ART.index(ad)
            boards = prints[layer].reshape(-1, 6, prints.shape[1])
            expected = [(638, -1), (2688, -1)] if metres == 150 else [*entries.items(), (185, -1)]
            self.assertEqual(len(boards), len(expected))
            centres = boards[:, :, :2].mean(axis=1)
            for entry, side in expected:
                i = entry - metres
                forward = np.array([normal[i, 1], -normal[i, 0]])
                outward = side * normal[i]
                wall = half[i] + gaps[int(side > 0)][i]
                target = road[i] + outward * wall
                (board,) = boards[np.linalg.norm(centres - target, axis=1) < 1.5]
                offsets = board[:, :2] - road[i]
                self.assertAlmostEqual(offsets.mean(axis=0) @ forward, 0, delta=0.35)
                edge = track.timing_widths[i, int(side > 0)]
                self.assertGreater((offsets @ outward).min(), edge)
                self.assertLess(board[0, 3:5] @ forward, -0.95)
                z = board[:, 2] - terrain.sample(*board[:, :2].T)
                if entry == 185:
                    self.assertGreater(z.min(), 2)
                    self.assertLess(z.max(), 3.55)
                    (reverse,) = backs[
                        np.linalg.norm(backs[:, :, :2].mean(axis=1) - target, axis=1) < 1.5
                    ]
                    self.assertGreater(reverse[0, 3:5] @ forward, 0.95)
                else:
                    self.assertGreater(z.min(), 3.55)
        # Check the height above the local road, including triangles which
        # span the road but have all three vertices behind the fence.
        triangles = mesh[:, :3].reshape(-1, 3, 3)
        for points in (mesh[:, :3], triangles.mean(axis=1)):
            over = points[_cell(track, points[:, :2]) == ROAD]
            self.assertGreater(len(over), 0)
            self.assertGreaterEqual((over[:, 2] - terrain.sample(*over[:, :2].T)).min(), 5.5)
