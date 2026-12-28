"""Select the instrument design from the car being followed."""

import os
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import Car1989
from downforce.adelaide_gp import AdelaideGP
from downforce.cockpit import Cockpit, panel_1989
from downforce.cockpit_1989 import LAMPS, dashboard, readout
from downforce.cockpit_trim import ACRYLIC, tub_z, windscreen_mesh
from downforce.constructors_1989 import TEAMS, team_for, windscreen_height
from downforce.dashboard_1989_faces import ATLAS_TOP, PANELS, SIZE, panel_surface
from downforce.dashboard_1989_mesh import (
    LCD,
    OIL,
    SHIFT,
    TEMP,
    dashboard_mesh,
    needle_transform,
)
from downforce.draw import H, W, font
from downforce.drive import PANEL_TOP_1989
from downforce.engine_specs import DF89
from downforce.track import Track
from downforce.vehicle import Car


class DashboardIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not pg.font.get_init():
            pg.font.init()
            cls.addClassCleanup(pg.font.quit)
            cls.addClassCleanup(font.cache_clear)

    def test_both_entries_retain_their_chassis_with_the_same_engine_fitted(self):
        for first, team in enumerate(TEAMS):
            for number in (7 + 2 * first, 8 + 2 * first):
                with self.subTest(number=number):
                    car = Car1989(0, 0, 0, number=number)
                    car.fit_engine(DF89)
                    self.assertEqual(readout(car).chassis, team.code)
                    self.assertEqual(panel_1989(car, 0)[0].chassis, team.code)

    def test_generic_car_with_df89_engine_uses_the_shared_dashboard(self):
        car = Car(0, 0, 0)
        car.fit_engine(DF89)
        surface = pg.Surface((W, H))
        with patch("downforce.dashboard_1989_faces.panel_surface") as custom:
            dashboard(surface, car, DF89.redline)
        custom.assert_not_called()
        self.assertEqual(panel_1989(car, 0, number=32)[0].chassis, "")

    def test_team_glass_and_warning_lenses_are_physical_parts(self):
        self.assertEqual(set(PANELS), {team.code for team in TEAMS})
        instruments = set()
        for code, design in PANELS.items():
            with self.subTest(chassis=code):
                vertices = dashboard_mesh(code)
                self.assertTrue(np.isfinite(vertices).all())
                # Only the fittings belong in the opaque depth and shadow passes.
                self.assertFalse((vertices[:, 9] == ACRYLIC).any())
                np.testing.assert_allclose(np.linalg.norm(vertices[:, 3:6], axis=1), 1, atol=1e-5)
                glass = vertices[vertices[:, 9] == LCD]
                instruments.add(glass[:, :3].tobytes())
                uv = glass[:, 6:8] - (0, ATLAS_TOP)
                self.assertTrue(((uv >= 0) & (uv < SIZE)).all())
                self.assertLessEqual(len(design.windows), 3)
                for index, window in enumerate(design.windows, 1):
                    x, y, w, h = window.rect
                    inside = ((uv >= (x, y)) & (uv <= (x + w, y + h))).all(axis=1)
                    np.testing.assert_allclose(np.ptp(uv[inside], axis=0), (w, h), atol=1e-4)
                    # Every surface must fetch the shadow for its own seal.
                    pane = -index if window.tach in ("dial", "round") else index
                    np.testing.assert_array_equal(glass[:, 8] == pane, inside)
                for material in (OIL, SHIFT, TEMP):
                    lens = vertices[vertices[:, 9] == material]
                    self.assertLess(lens[:, 0].min(), glass[:, 0].min())
        self.assertEqual(len(instruments), len(TEAMS))

    def test_clear_screens_follow_the_scuttle_and_match_the_exterior_rise(self):
        heights = {windscreen_height(team.code) for team in TEAMS}
        self.assertEqual(heights, {0.038, 0.075})
        for height in heights:
            with self.subTest(height=height):
                mesh = windscreen_mesh(height)
                self.assertTrue(np.isfinite(mesh).all())
                self.assertTrue((mesh[:, 9] == ACRYLIC).all())
                np.testing.assert_allclose(np.linalg.norm(mesh[:, 3:6], axis=1), 1, atol=1e-5)
                rise = mesh[:, 2] - tub_z(mesh[:, 1])
                np.testing.assert_allclose(rise, mesh[:, 7] / 1000, atol=1e-6)
                self.assertAlmostEqual(float(rise.max()), height, places=6)
                # Both ends terminate in the rubber channel, below its top.
                self.assertLess(rise[np.abs(mesh[:, 8]) == 1].max(), 0.006)
                self.assertTrue((mesh[:, 6:8] >= -1e-5).all())

    def test_readouts_and_warning_states_change_on_every_face(self):
        for i, team in enumerate(TEAMS):
            with self.subTest(chassis=team.code):
                car = Car1989(0, 0, 0, number=7 + 2 * i)
                data = readout(car, 2500)
                original = panel_surface(data)
                self.assertEqual(original.get_size(), SIZE)
                neutral = pg.image.tobytes(panel_surface(replace(data, gear=0)), "RGB")
                for changed in (
                    replace(data, gear=-1),
                    replace(data, gear=3),
                    replace(data, gear=0, speed=193),
                    replace(data, gear=0, rpm=12100),
                ):
                    self.assertNotEqual(pg.image.tobytes(panel_surface(changed), "RGB"), neutral)
                lit = panel_surface(readout(car, data.redline, leaking=True, hot=True))
                for (x, y, _), (_, _, colour) in zip(PANELS[team.code].lamps, LAMPS, strict=True):
                    self.assertNotEqual(original.get_at((x, y))[:3], colour)
                    self.assertEqual(lit.get_at((x, y))[:3], colour)

    def test_analogue_pointers_sweep_clockwise_about_fixed_centres(self):
        for code in PANELS:
            start = needle_transform(code, 0)
            if code not in ("CG891", "BMS189"):
                self.assertIsNone(start)
                continue
            mid, end = needle_transform(code, 7000), needle_transform(code, 14000)
            np.testing.assert_array_equal(start[:, 3], end[:, 3])
            self.assertLess(start[1, 1], 0)
            self.assertAlmostEqual(mid[2, 1], 1)
            self.assertGreater(end[1, 1], 0)

    def test_fallback_centres_the_custom_face_and_forwards_live_data(self):
        car = Car1989(0, 0, 0, number=32)
        car.vx = 30
        car.gear = 4
        screen = pg.Surface((W, H))
        face = pg.Surface((348, 184))
        face.fill("magenta")
        with patch("downforce.dashboard_1989_faces.panel_surface", return_value=face) as custom:
            dashboard(screen, car, 10000, top=10, leaking=True, hot=True)
        custom.assert_called_once_with(readout(car, 10000, leaking=True, hot=True))
        left = (W - face.get_width()) // 2
        self.assertEqual(screen.get_at((left, 10)), pg.Color("magenta"))
        self.assertEqual(screen.get_at((left + 347, 193)), pg.Color("magenta"))
        self.assertEqual(screen.get_at((left - 1, 10)), pg.Color("black"))

    def test_adelaide_team_change_reaches_external_gauges_and_driver_camera(self):
        with patch("downforce.adelaide_gp.available", return_value=False):
            session = AdelaideGP(Track(CIRCUIT))
        self.addCleanup(session.close)

        def draw(dst, cam, poses, focus, mode, *_):
            self.assertEqual(mode, 3)
            return Cockpit(cam, poses, focus, dst.get_size())

        session.render3d = SimpleNamespace(terrain=None, mirror=None, draw=draw, close=lambda: None)
        screen = pg.Surface((W, H))
        with patch.dict(os.environ, DOWNFORCE_SOFTWARE="0"):
            first = session._circuit(screen, 0)
            self.assertIsNotNone(first, session.view_error)
            self.assertEqual(first.panel[0].chassis, team_for(7).code)

            session.key(pg.K_F3)
            session.key(pg.K_RIGHTBRACKET)
            code = team_for(session.focus + 7).code
            self.assertNotEqual(code, first.panel[0].chassis)
            with patch("downforce.cockpit_1989.dashboard") as external:
                session._gauges(screen)
            external.assert_called_once_with(
                screen, session.car, session._gauge_rpm(), top=PANEL_TOP_1989
            )
            self.assertEqual(readout(external.call_args.args[1]).chassis, code)

            session.key(pg.K_v)
            session.key(pg.K_v)
            next_view = session._circuit(screen, 0)
            self.assertIsNotNone(next_view, session.view_error)
            self.assertEqual(next_view.panel[0].chassis, code)
