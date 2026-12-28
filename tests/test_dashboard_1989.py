"""DF-89 instrument calibration, placement and optional offscreen rendering."""

import os
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import livery
from downforce.cockpit import Cockpit, _colour, instruments, panel_1989
from downforce.cockpit_1989 import GOLD, INK, RED, WHITE, _hands, readout
from downforce.cockpit_arms import (
    PaddleGrip,
    arm_pose,
    glove_mesh,
    lever_transform,
    paddle_fingers,
    paddle_flex,
    shift_grip,
    sleeve_mesh,
)
from downforce.cockpit_lighting import light_camera, material_tile
from downforce.cockpit_wheel import (
    GRIP_RADIUS,
    PADDLE_BACK,
    PADDLE_PIN,
    RIM_RADIUS,
    paddle_mesh,
    paddle_transform,
    wheel_mesh,
)
from downforce.dashboard_1989_faces import PANELS
from downforce.dashboard_1989_mesh import LCD, MIRROR, OIL, SHIFT, TEMP, dashboard_mesh
from downforce.draw import H, W, font
from downforce.engine_specs import dashboard_revs
from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.scene3d import Pose
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.turbo_era import EraGrid

SIGMA_SUIT = ((47, 44, 58), (72, 194, 207))


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not pg.font.get_init():
            pg.font.init()
            cls.addClassCleanup(pg.font.quit)
            cls.addClassCleanup(font.cache_clear)
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        cls.practice = Practice(cls.track)
        cls.era = EraGrid(1989, False)
        cls.mirror = pg.Surface((768, 160))
        cls.screen = pg.Surface((W, H))

    def lamps(self, car=None):
        if isinstance(car, Car1989):
            return tuple(self.screen.get_at((466 + x, 540 + y))[:3] for x, y, _ in PANELS[car.chassis].lamps)
        return tuple(self.screen.get_at((x, 564))[:3] for x in (538, 603, 686))

    def test_worker_receives_focused_engine_and_warning_state(self):
        for number in range(7, 33):
            car = Car1989(*self.track.spawn, number=number)
            car.gear = 7 if number in (9, 10) else 0
            car.vx = 30
            limit = car.engine_spec.redline
            data, colours = panel_1989(car, 0, rpm=limit, number=number, leaking=True)
            self.assertEqual((data.redline, data.rpm, data.bars), (limit, limit, 33))
            self.assertEqual((data.speed, data.gear), (108, car.gear))
            self.assertEqual(data.lamps, (True, True, False))
            if number % 2:
                team = colours
            else:
                self.assertEqual(colours, team)
        car.gear = -1
        stopped = readout(car, 0, hot=True)
        self.assertEqual((stopped.bars, stopped.gear, stopped.lamps), (0, -1, (True, False, True)))

    def test_driver_pass_has_depth_and_follows_the_eye_at_both_aspect_ratios(self):
        car = Car1989(*self.track.spawn)
        pose = Pose.sample(0, car)
        cam = SimpleNamespace(panel_1989=panel_1989(car, 0))
        fixed, wheel = dashboard_mesh(), wheel_mesh()
        for mesh in (fixed, wheel, glove_mesh(), sleeve_mesh()):
            self.assertTrue(np.isfinite(mesh).all())
            np.testing.assert_allclose(np.linalg.norm(mesh[:, 3:6], axis=1), 1, atol=1e-5)
        glass = fixed[fixed[:, 9] == LCD, :3]
        lights = fixed[np.isin(fixed[:, 9], (OIL, SHIFT, TEMP)), :3]
        mirrors = fixed[fixed[:, 9] == MIRROR, :3]
        # Each lens projects through the front plate, with its back inside the case.
        self.assertGreater(glass[:, 0].min(), lights[:, 0].min())
        self.assertGreater(lights[:, 0].min(), mirrors[:, 0].max())
        self.assertIsNone(Cockpit(cam, [pose], 0, (768, 160), rear=True).panel)
        for w, h in ((W, H), (914, 434)):
            view = Cockpit(cam, [pose], 0, (w, h))
            loaded = replace(pose, speed=51, long_g=-2, lat_g=2)
            corner = Cockpit(cam, [loaded], 0, (w, h))
            for v in (view, corner):
                points = np.vstack([glass, lights])
                clip = points @ v.cabin[:, :3].T + v.cabin[:, 3]
                self.assertTrue(np.all(np.abs(clip[:, :3]) < clip[:, 3:]))
                self.assertTrue(np.all(clip[:, 1] > 0))
                rim = v.column @ (0, 0, RIM_RADIUS, 1)
                self.assertLess((v.cabin @ rim)[3], clip[:, 3].min())
            self.assertFalse(np.allclose(view.cabin, corner.cabin))
            with patch("downforce.cockpit_1989.dashboard") as flat, patch(
                "downforce.cockpit_1989._hands"
            ) as gloves:
                instruments(pg.Surface((w, h)), car, None, 0, view=corner)
                flat.assert_not_called()
                gloves.assert_not_called()

    def test_gloves_wrap_the_rim_and_cuffs_stay_at_the_wrists(self):
        car = Car1989(*self.track.spawn)
        cam = SimpleNamespace(panel_1989=panel_1989(car, 0))
        view = Cockpit(cam, [Pose.sample(0, car)], 0, (W, H))
        column = view.column
        depth = glove_mesh()[:, 0]
        self.assertLess(depth.min(), -GRIP_RADIUS)
        self.assertGreater(depth.max(), GRIP_RADIUS)
        for side in (-1, 1):
            neutral, sleeve = arm_pose(column, 0, side)
            wrist = np.linalg.solve(neutral, sleeve[:, 3])
            for angle in (-1.9, -0.12, 0.12, 1.9):
                hand, arm = arm_pose(column, angle, side)
                grip = np.linalg.solve(column, hand[:, 3])
                self.assertAlmostEqual(grip[0], 0, places=6)
                self.assertAlmostEqual(np.linalg.norm(grip[1:3]), RIM_RADIUS, places=6)
                self.assertGreater(side * grip[1], 0)
                self.assertGreater(side * angle * (neutral[2, 3] - hand[2, 3]), 0)
                np.testing.assert_allclose(hand @ wrist, arm[:, 3], atol=1e-6)
                # The forearm flexes independently of the steering shaft.
                self.assertFalse(np.allclose(arm[:3, 0], sleeve[:3, 0]))
                np.testing.assert_allclose(arm[:3, :3].T @ arm[:3, :3], np.eye(3), atol=1e-6)

    def test_knuckles_support_the_fingers_as_the_grip_changes(self):
        palm = glove_mesh(paddles=True)
        for mesh in (
            glove_mesh(),
            glove_mesh(opened=True),
            glove_mesh(knob=True),
            np.vstack((palm, paddle_fingers(0))),
            np.vstack((palm, paddle_fingers(1))),
        ):
            x, y, z = mesh[:, :3].T * 1000
            # Cross-sections along the index and middle fingers, in mm.
            # A dip at the knuckle makes the fingers look bent backwards.
            for height in (28, 9):
                strip = np.abs(z - height) < 4
                back = y[strip & (x >= -58) & (x < -37)].max()
                knuckle = y[strip & (x >= -25) & (x < -13)].max()
                finger = y[strip & (x >= 5) & (x < 16)].max()
                self.assertGreaterEqual(knuckle, (back + finger) / 2 - 2)

    def test_palm_seats_against_the_rim_across_the_grip(self):
        for mesh in (glove_mesh(), glove_mesh(paddles=True)):
            x, y, z = mesh[:, :3].T
            radial = np.hypot(y + RIM_RADIUS, z) - RIM_RADIUS
            # Sample the face of the rim towards the driver, away from
            # the contacts made by the thumb and the curled fingertips.
            palm = (x < 0) & (np.abs(radial) < 0.003)
            for level in (-0.023, -0.010, 0, 0.010, 0.023, 0.028):
                strip = palm & (np.abs(z - level) < 0.004)
                distance = np.hypot(x[strip], radial[strip]).min()
                self.assertGreater(distance, GRIP_RADIUS - 0.001)
                self.assertLessEqual(distance, GRIP_RADIUS)

    def test_thumb_pad_contacts_the_inside_of_the_rim_and_releases(self):
        def pad_distance(mesh):
            x, y, z = mesh[:, :3].T
            radial = np.hypot(y + RIM_RADIUS, z) - RIM_RADIUS
            # The thumb meets the inner, driver-facing quadrant of the rim
            # between the index and middle fingers, below the top knuckle.
            pad = (x < 0) & (radial < -GRIP_RADIUS / 2) & (z > 0.009) & (z < 0.028)
            return np.hypot(x[pad], radial[pad]).min()

        for paddles in (False, True):
            self.assertAlmostEqual(pad_distance(glove_mesh(paddles=paddles)), GRIP_RADIUS, delta=0.001)
        self.assertGreater(pad_distance(glove_mesh(opened=True)), GRIP_RADIUS + 0.002)

    def test_glove_opens_and_closes_without_turning_fingers_inside_out(self):
        closed = glove_mesh()
        relaxed = glove_mesh(opened=True)
        gripping = glove_mesh(knob=True)
        for mesh in (relaxed, gripping):
            np.testing.assert_array_equal(mesh[:, 6:], closed[:, 6:])
        poses = closed, relaxed - closed, gripping - closed
        for reach, expected in ((0, closed), (0.5, relaxed), (1, gripping)):
            np.testing.assert_allclose(shift_grip(reach, *poses), expected, atol=1e-6)
        for step in range(21):
            triangles = shift_grip(step / 20, *poses).reshape(-1, 3, 10)
            a, b, c = triangles[:, :, :3].transpose(1, 0, 2)
            normals = triangles[:, :, 3:6].mean(axis=1)
            self.assertTrue((np.sum(np.cross(b - a, c - a) * normals, axis=1) > 0).all())

    def test_fingers_clear_the_rim_and_knob_through_a_manual_shift(self):
        car = Car1989(*self.track.spawn)
        cam = SimpleNamespace(panel_1989=panel_1989(car, 0))
        column = Cockpit(cam, [Pose.sample(0, car)], 0, (W, H)).column
        closed = glove_mesh()[:, :3]
        release = glove_mesh(opened=True)[:, :3] - closed
        knob = glove_mesh(knob=True)[:, :3] - closed
        for step in range(21):
            reach = step / 20
            vertices = shift_grip(reach, closed, release, knob).T
            for angle in (-1.9, 0, 1.9):
                for throw in (-1, 1):
                    hand, _ = arm_pose(column, angle, 1, reach, throw)
                    wheel = np.linalg.solve(column, hand)
                    x, y, z = wheel[:3, :3] @ vertices + wheel[:3, 3:4]
                    rim = np.hypot(x, np.hypot(y, z) - RIM_RADIUS).min()
                    lever = np.linalg.solve(lever_transform(throw), hand)
                    x, y, z = lever[:3, :3] @ vertices + lever[:3, 3:4]
                    # Scale the 16 x 16 x 19 mm ellipsoid to a sphere.
                    ball = np.hypot(np.hypot(x, y), z * (16 / 19)).min()
                    # Allow the soft pads to compress slightly on contact.
                    self.assertGreater(rim, GRIP_RADIUS - 0.002)
                    self.assertGreater(ball, 0.013)
                    if reach == 0:
                        self.assertLess(rim, GRIP_RADIUS)
                    if reach == 1:
                        self.assertLess(ball, 0.016)

    def test_raised_glove_clears_the_whole_lcd_as_the_driver_leans(self):
        car = Car1989(*self.track.spawn)
        cam = SimpleNamespace(panel_1989=panel_1989(car, 0))
        dash = dashboard_mesh()
        glass = dash[dash[:, 9] == LCD, :3]
        glove = glove_mesh()[:, :3]

        def projected_x(points, matrix):
            clip = points @ matrix[:, :3].T + matrix[:, 3]
            return clip[:, 0] / clip[:, 3]

        for w, h in ((W, H), (914, 434)):
            for side in (-1, 1):
                pose = replace(Pose.sample(0, car), speed=52, lat_g=-3 * side, long_g=1)
                view = Cockpit(cam, [pose], 0, (w, h))
                hand, _ = arm_pose(view.column, -1.9 * side, side)
                edge = (side * projected_x(glass, view.cabin)).max()
                finger = (side * projected_x(glove, view.cabin @ hand)).min()
                self.assertGreater((finger - edge) * w / 2, 1)

    def test_paddles_and_raised_fingers_clear_the_lcd(self):
        car = Car1989(*self.track.spawn, number=9)
        cam = SimpleNamespace(panel_1989=panel_1989(car, 0))
        dash = dashboard_mesh()
        glass = dash[dash[:, 9] == LCD, :3]
        fingers = paddle_fingers(0)[:, :3]

        def project(points, model):
            clip = points @ model[:, :3].T + model[:, 3]
            return clip[:, :2] / clip[:, 3:4]

        for size in ((W, H), (914, 434)):
            for side in (-1, 1):
                pose = replace(Pose.sample(2, car), speed=52, lat_g=-3 * side, long_g=1)
                view = Cockpit(cam, [pose], 2, size)
                hand, _ = arm_pose(view.column, -1.9 * side, side, paddles=True)
                blade = paddle_transform(view.column, side, 0)

                screen = project(glass, view.cabin)
                edge = (side * screen[:, 0]).max()
                for points, model in ((fingers, hand), (paddle_mesh(side)[:, :3], blade)):
                    xy = project(points, view.cabin @ model)
                    aligned = xy[xy[:, 1] <= screen[:, 1].max()]
                    self.assertGreater(((side * aligned[:, 0]).min() - edge) * size[0] / 2, 1)

    def test_paddle_fingers_wrap_the_rim_then_open_around_the_blade(self):
        grip = PaddleGrip()
        opened = grip.vertices(0.5, np.zeros(2, dtype="f4"))
        blade = paddle_mesh(1)
        outer_edge = np.hypot(blade[:, 1] + PADDLE_PIN[1], blade[:, 2]).max()
        for finger, reaching in zip(grip.wrapped, opened, strict=True):
            x, y, z = finger[:, :3].T
            radial = np.hypot(y + RIM_RADIUS, z) - RIM_RADIUS
            self.assertLess(x.max(), PADDLE_PIN[0] - PADDLE_BACK)
            self.assertAlmostEqual(np.hypot(x, radial).min(), GRIP_RADIUS, delta=0.001)
            # Tips tucked inside the rim swing outward and past the paddle
            # before the fingers curl back onto its contact face.
            tips = (radial < -GRIP_RADIUS) & (x < GRIP_RADIUS)
            self.assertTrue(tips.any())
            forward, outward, height = reaching[tips, :3].T
            self.assertGreater(forward.min(), PADDLE_PIN[0] + PADDLE_BACK)
            self.assertGreater(np.hypot(outward + RIM_RADIUS, height).min(), outer_edge)

    def test_paddle_finger_seams_keep_their_winding_through_reach_and_pull(self):
        grip = PaddleGrip()
        approach = [(step / 20, 0) for step in range(21)]
        squeeze = [(1, pull) for pull in (0.25, 0.5, 0.75, 1)]
        for reach, pull in approach + squeeze:
            mesh = grip.vertices(reach, np.full(2, pull, dtype="f4"))
            np.testing.assert_array_equal(mesh[:, :, 6:], grip.wrapped[:, :, 6:])
            triangles = mesh.reshape(-1, 3, 10)
            a, b, c = triangles[:, :, :3].transpose(1, 0, 2)
            face = np.cross(b - a, c - a)
            normal = triangles[:, :, 3:6].mean(axis=1)
            self.assertTrue(np.all((face * normal).sum(axis=1) > 0))

    def test_paddle_fingers_keep_their_lengths_and_curve_around_the_blade(self):
        grip = PaddleGrip()

        def dimensions(mesh):
            # Each strip around the glove has 16 quads, followed at the very
            # end by the two caps. Measure the rendered glove at every seam.
            strips = mesh[:, : 21 * 16 * 6, :3].reshape(2, 21, 16, 6, 3)
            rings = np.concatenate((strips[:, :1, :, 1], strips[:, :, :, 2]), axis=1)
            centres = rings.mean(axis=2)
            lengths = np.linalg.norm(np.diff(centres, axis=1), axis=2)
            widths = np.linalg.norm(rings - centres[:, :, None], axis=3)
            return lengths, widths

        lengths, widths = dimensions(grip.wrapped)
        contact = grip.vertices(1, (0, 0))
        forward_limit = contact[:, :, 0].max(axis=1) + 0.001
        for t in np.linspace(0, 1, 41):
            for mesh in (grip.vertices(t, (0, 0)), grip.vertices(1, (t, t * 0.8))):
                links, radii = dimensions(mesh)
                np.testing.assert_allclose(links, lengths, atol=1e-7)
                np.testing.assert_allclose(radii, widths, atol=1e-7)
                # The knuckles should not flick straight out beyond the
                # position needed to curl around the back of the blade.
                self.assertTrue((mesh[:, :, 0].max(axis=1) <= forward_limit).all())

    def test_both_finger_pads_follow_the_back_of_the_blade_at_lock(self):
        column = np.eye(4, dtype="f4")
        grip = PaddleGrip()
        for side in (-1, 1):
            for angle in (-1.9, 0, 1.9):
                hand, _ = arm_pose(column, angle, side, paddles=True)
                for pull in (0, 0.5, 1):
                    blade = paddle_transform(column, side, pull)
                    flex = paddle_flex(hand, blade)
                    fingers = grip.vertices(1, flex)
                    xyz = fingers[:, :, :3] @ hand[:3, :3].T + hand[:3, 3]
                    local = (xyz - blade[:3, 3]) @ blade[:3, :3]
                    for finger in local:
                        x, y, z = finger.T * 1000
                        # Contact strip on the far face, measured in mm from the hinge.
                        pad = x[(y > 54) & (y < 73) & (z > 4) & (z < 72)]
                        self.assertAlmostEqual(pad.min(), 2, delta=0.8)

    def test_software_df89_cockpit_still_draws_gloves(self):
        car = Car1989(*self.track.spawn)
        with patch("downforce.cockpit_1989._hands", wraps=_hands) as gloves:
            instruments(self.screen, car, self.mirror, 0)
        gloves.assert_called_once()

    def test_cockpit_shadow_projection_preserves_scale_at_low_and_high_sun(self):
        centre = np.array([.37, 0., .59, 1.])
        for direction in [(0, 0, 1), (-1, 1, .001), (.3, -.6, .4), (0, 0, -1)]:
            with self.subTest(direction=direction):
                sun = np.array(direction)
                light = light_camera(sun)
                axes = light[:3, :3] / 2
                np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-6)
                np.testing.assert_allclose(light @ centre, [0, 0, 0, 1], atol=1e-6)
                # A point nearer the sun covers the same pixel at a smaller depth.
                ray = np.r_[sun / np.linalg.norm(sun), 0]
                np.testing.assert_allclose(light @ ray, [0, 0, -2, 0], atol=1e-6)

    def test_cockpit_materials_have_repeatable_grain_with_neutral_mip_average(self):
        detail = material_tile()
        self.assertEqual(detail.dtype, np.uint8)
        np.testing.assert_array_equal(detail, material_tile())
        channels = detail.reshape(-1, 4)
        np.testing.assert_allclose(channels.mean(axis=0), 127, atol=3)
        self.assertTrue((channels.std(axis=0) > 25).all())

    def _dashboard_frame(self, *, clouds=0.0):
        from downforce.dashboard_1989 import Dashboard
        from downforce.renderer3d import _GPU
        from downforce.shaders import DEFAULT_SUN

        gpu = _GPU(None, None)
        self.addCleanup(gpu.close)
        target = gpu._keep(gpu.ctx.simple_framebuffer((W, H)))
        gpu.rear_image = gpu._keep(gpu.ctx.texture((2, 1), 3, bytes([255, 0, 0, 0, 0, 255])))
        dash = Dashboard(gpu)

        def frame(view, depth=1, *, direction=DEFAULT_SUN, background=0, read_depth=False):
            target.use()
            target.clear(background, background, background, depth=depth)
            dash.draw(view, direction, 1, clouds)
            if read_depth:
                pixels = target.read(attachment=-1, components=1, dtype="f4")
                return np.frombuffer(pixels, dtype="f4").reshape(H, W)
            return np.frombuffer(target.read(components=3), dtype="u1").reshape(H, W, 3)

        return frame

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_windscreen_transmits_the_road_and_preserves_world_depth(self):
        render = self._dashboard_frame()
        car = Car1989(*self.track.spawn, number=9)
        cam = SimpleNamespace(panel_1989=panel_1989(car, 0, number=9))
        view = Cockpit(cam, [Pose.sample(2, car)], 2, (W, H))
        # Through the tall 640 screen, below the cut edge and above the wheel.
        window = np.s_[430:440, 600:680]
        dark = render(view, 0.25)
        bright = render(view, 0.25, background=1)
        transmitted = bright[window].astype(float) - dark[window]
        self.assertGreater(transmitted.min(), 210)
        self.assertLess(transmitted.max(), 250)
        self.assertTrue((bright[360:400, 600:680] == 255).all())
        np.testing.assert_allclose(render(view, 0.25, read_depth=True)[window], 0.25, atol=1e-6)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_changing_team_replaces_and_reuses_the_3d_instruments(self):
        render = self._dashboard_frame()
        car = Car1989(*self.track.spawn)
        pose = Pose.sample(0, car)
        data, colours = panel_1989(car, 0, rpm=9950)

        def cockpit(code):
            panel = replace(data, chassis=code), colours
            view = Cockpit(SimpleNamespace(panel_1989=panel), [pose], 0, (W, H))
            return render(view)[550:690, 510:770]

        generic = cockpit("")
        with (
            patch("downforce.dashboard_1989.dashboard_mesh", wraps=dashboard_mesh) as build,
            patch("downforce.dashboard_1989.wheel_mesh", wraps=wheel_mesh) as wheels,
        ):
            images = {code: cockpit(code) for code in PANELS}
            self.assertEqual(len({im.tobytes() for im in images.values()}), len(PANELS))
            np.testing.assert_array_equal(cockpit(""), generic)
            for code in reversed(PANELS):
                np.testing.assert_array_equal(cockpit(code), images[code])
            self.assertEqual(build.call_count, len(PANELS))
            self.assertEqual([call.args[0] for call in wheels.call_args_list], list(PANELS))

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_each_warning_lamp_is_visible_under_every_team_brow(self):
        render = self._dashboard_frame()
        for i, code in enumerate(PANELS):
            number = 7 + 2 * i
            car = Car1989(*self.track.spawn, number=number)
            pose = Pose.sample(2 * i, car)
            data, colours = panel_1989(car, 0, rpm=7500, number=number)
            cam = SimpleNamespace(panel_1989=(replace(data, lamps=(False,) * 3), colours))
            view = Cockpit(cam, [pose], 2 * i, (W, H))
            dark = render(view).astype("i2")
            for lens in range(3):
                with self.subTest(chassis=code, lamp=lens):
                    active = tuple(k == lens for k in range(3))
                    view.panel = replace(data, lamps=active), colours
                    delta = render(view) - dark
                    channel = 1 if lens == 1 else 0
                    self.assertGreater(np.count_nonzero(delta[:, :, channel] > 85), 45)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_lamps_and_reflected_glass_survive_the_exterior_near_clip(self):
        render = self._dashboard_frame()
        car = Car1989(*self.track.spawn)
        pose = Pose.sample(0, car)

        def frame(rpm, depth):
            cam = SimpleNamespace(panel_1989=panel_1989(car, 0, rpm=rpm))
            view = Cockpit(cam, [pose], 0, (W, H))
            return render(view, depth)

        shift = frame(13000, 1)
        # Even a piece of chassis exactly on the world clip plane must be hidden.
        np.testing.assert_array_equal(frame(13000, 0), shift)
        idle = frame(2500, 1)
        # A dark lens can still catch a bright pinpoint of sunlight. The whole
        # centre of the amber lens must light up as the engine crosses the cue.
        lens = np.s_[561:569, 606:614, 1]
        self.assertGreater(shift[lens].mean(), idle[lens].mean() + 90)
        self.assertGreater(shift[450, 150, 2], 180)
        self.assertGreater(shift[450, 1130, 0], 180)
        self.assertGreater(np.count_nonzero(shift[600:668] != idle[600:668]), 2000)
        self.assertFalse(shift[:350].any())

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_gloves_cast_directional_shadows_across_the_lcd(self):
        render = self._dashboard_frame()
        car = Car1989(*self.track.spawn, number=13)
        panel = panel_1989(car, 0, number=13, rpm=10250)
        view = Cockpit(SimpleNamespace(panel_1989=panel), [Pose.sample(6, car)], 6, (W, H))
        view.rim_degrees = 0
        hidden = np.eye(4, dtype="f4")
        hidden[0, 3] = -2
        lcd = np.s_[595:660, 525:755]
        for side in (-1, 1):
            with self.subTest(side=side):
                sun = view.chassis_axes @ np.array((-1., .90 * side, .50))
                shaded = render(view, direction=sun)[lcd].astype("i2")
                with patch("downforce.dashboard_1989.arm_pose", return_value=(hidden, hidden)):
                    bare = render(view, direction=sun)[lcd].astype("i2")
                # Only the shadow enters this crop. The LCD retains skylight.
                self.assertTrue((shaded <= bare + 1).all())
                self.assertTrue((shaded >= .55 * bare - 1).all())
                _, columns = np.nonzero((bare - shaded).max(axis=2) > 10)
                self.assertGreater(len(columns), 40)
                self.assertGreater(side * (columns.mean() - shaded.shape[1] / 2), 10)
                np.testing.assert_array_equal(render(view, direction=sun)[lcd], shaded)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_rendered_hands_follow_the_wheel_with_the_focused_entrant_suit(self):
        # Isolate the actual glove silhouette from its shadow on the LCD.
        render = self._dashboard_frame(clouds=1.0)
        readout_area = np.s_[595:675, 505:775]
        hidden = np.eye(4, dtype="f4")
        hidden[0, 3] = -2

        def frame(view):
            original = render(view)
            # Move both arms behind the eye. Keep the spokes at the same angle.
            with patch("downforce.dashboard_1989.arm_pose", return_value=(hidden, hidden)):
                bare = render(view)
            np.testing.assert_array_equal(original[readout_area], bare[readout_area])
            return original, np.any(original != bare, axis=2)

        gp = GrandPrix(self.practice, 3, 1967, era=self.era)
        entrants = (
            ("Grand Prix", gp.cars[0], 7, (_colour(2), WHITE)),
            ("SIGMA", Car1989(*self.track.spawn), 7, SIGMA_SUIT),
            ("Adelaide field", Car1989(*self.track.spawn, number=13), 13, livery(13)),
        )
        for event, car, number, suit in entrants:
            with self.subTest(event=event):
                cam = SimpleNamespace(panel_1989=panel_1989(car, 2, number=number))
                focus = number - 7
                pose = Pose.sample(focus, car)
                center = Cockpit(cam, [pose], focus, (W, H))
                self.assertEqual(center.suit, suit)
                straight, arms = frame(center)
                with patch.object(center, "suit", ((255, 0, 255), (0, 255, 0))):
                    changed = np.any(straight != render(center), axis=2)
                self.assertGreater(np.count_nonzero(changed & arms), 256)
                self.assertFalse(changed[~arms].any())
                self.assertGreater(np.count_nonzero(arms[H // 2:, :W // 2]), 128)
                self.assertGreater(np.count_nonzero(arms[H // 2:, W // 2:]), 128)
                for steering in (-0.12, 0.12):
                    turn = Cockpit(cam, [replace(pose, steering=steering)], focus, (W, H))
                    turned, moved = frame(turn)
                    self.assertGreater(np.count_nonzero(moved != arms), 256)
                    self.assertFalse(turned[:350].any())

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_only_right_glove_leaves_the_rim_on_a_manual(self):
        render = self._dashboard_frame()
        car = Car1989(*self.track.spawn)

        def snapshot():
            cam = SimpleNamespace(panel_1989=panel_1989(car, 0, rpm=10500))
            return Cockpit(cam, [Pose.sample(0, car)], 0, (W, H))

        car.fit_gears(GearSetup())
        car.gear = 1
        car.shift(1)
        for _ in range(6):
            car._drive(1 / 120, 0, 0)
        moving = snapshot()
        for _ in range(12):
            car._drive(1 / 120, 0, 0)
        contact = snapshot()
        for _ in range(30):
            car._drive(1 / 120, 0, 0)
        fixed = render(snapshot())
        for view in (moving, contact):
            frame = render(view)
            np.testing.assert_array_equal(frame[:, :790], fixed[:, :790])
            self.assertGreater(np.count_nonzero(frame[580:, 810:980] != fixed[580:, 810:980]), 1000)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_only_selected_paddle_and_fingers_move_during_a_shift(self):
        # Check moving surfaces under diffuse light, without their projected shadows.
        render = self._dashboard_frame(clouds=1.0)
        car = Car1989(*self.track.spawn, number=9)
        car.gear = 2
        for direction in (1, -1):
            car.shift(direction)
            cam = SimpleNamespace(panel_1989=panel_1989(car, 0, rpm=10500))
            resting = render(Cockpit(cam, [Pose.sample(2, car)], 2, (W, H)))
            for _ in range(2):
                car._drive(1 / 120, 0, 0)
            reaching = render(Cockpit(cam, [Pose.sample(2, car)], 2, (W, H)))
            opening = np.any(reaching != resting, axis=2)[:, ::direction]
            self.assertGreater(opening[550:680, 870:980].sum(), 100)
            self.assertFalse(opening[:, :835].any())  # Other hand and stationary paddle
            for _ in range(4):
                car._drive(1 / 120, 0, 0)
            squeezed = render(Cockpit(cam, [Pose.sample(2, car)], 2, (W, H)))
            for _ in range(30):
                car._drive(1 / 120, 0, 0)
            released = render(Cockpit(cam, [Pose.sample(2, car)], 2, (W, H)))
            np.testing.assert_array_equal(released, resting)
            changed = np.any(squeezed != released, axis=2)[:, ::direction]
            self.assertGreater(changed[580:, 795:855].sum(), 300)  # Paddle
            self.assertGreater(changed[550:680, 870:980].sum(), 300)  # Knuckles
            self.assertFalse(changed[:, : W // 2].any())  # Other hand and blade
            self.assertFalse(changed[580:690, 495:785].any())  # LCD
            self.assertFalse(changed[700:, 880:].any())  # Wrist

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_pedal_inset_preserves_the_road_and_restores_the_dashboard(self):
        render = self._dashboard_frame()

        def frame(view, mode, pedals=(0, 0, 0)):
            view.pedal_camera = mode
            view.pedals = pedals
            view.brake_reach = pedals[1] if view.manual_lever else 0
            return render(view)

        for number in (7, 9):
            car = Car1989(*self.track.spawn, number=number)
            cam = SimpleNamespace(panel_1989=panel_1989(car, 0))
            pose = Pose.sample(number - 7, car)
            view = Cockpit(cam, [pose], number - 7, (W, H))
            driver = frame(view, 0)
            inset = frame(view, 1)
            changed = np.any(inset != driver, axis=2)
            self.assertGreater(changed.sum(), 40000)
            self.assertFalse(changed[:500].any())
            self.assertFalse(changed[:, 335:].any())
            self.assertFalse(changed[702:].any())
            pressed = frame(view, 1, (0, 0, 1))
            self.assertGreater(np.count_nonzero(pressed != inset), 5000)
            self.assertFalse(np.any(pressed[:, 335:] != inset[:, 335:]))
            full = frame(view, 2)
            braking = frame(view, 2, (0, 1, 0))
            self.assertGreater(np.count_nonzero(full[:450] != braking[:450]), 30000)
            np.testing.assert_array_equal(frame(view, 0), driver)

    def test_each_entrant_has_its_own_scale_and_shift_point(self):
        gp = GrandPrix(self.practice, 3, 1967, era=self.era)
        cars = [*gp.cars, Car1989(*self.track.spawn)]
        limits = (9800, 9800, 15500, 15500, 9800, 9800, 13000)
        for index, (car, limit) in enumerate(zip(cars, limits, strict=True)):
            with self.subTest(index=index):
                self.assertEqual(dashboard_revs(car), (car.engine_spec.idle, limit))
                for delta in (-1, 0):
                    instruments(self.screen, car, self.mirror, 0, rpm=0.94 * limit + delta)
                    self.assertEqual(self.lamps(car)[1] == GOLD, delta == 0)
                car.rpm = car.REDLINE_RPM
                self.assertEqual(dashboard_revs(car), (limit, limit))
                instruments(self.screen, car, self.mirror, 0)
                if isinstance(car, Car1989):
                    # The last segment of the FW13's swept scale.
                    window = PANELS[car.chassis].windows[0]
                    self.assertEqual(self.screen.get_at((761, 607))[:3], window.glass[1])
                else:
                    self.assertEqual(self.screen.get_at((767, 602))[:3], INK)
                self.assertEqual(self.lamps(car)[1], GOLD)

    def test_pit_wall_follows_starter_leak_and_forced_cooling(self):
        with patch("downforce.scenery.landscape", return_value=(None, 1)):
            desk = PitWall(self.practice, 3, 1967, "dry", era=self.era)
            desk.start()
        desk.view_mode = 3
        desk.relief = None
        desk.render3d = SimpleNamespace(
            terrain=None, mirror=self.mirror,
            draw=lambda *args: SimpleNamespace(mode=3, screen=lambda xy: (0, 0)),
        )
        gp = desk.gp
        desk.focus = 2
        self.assertEqual(desk._display_revs(gp), (0, 15500))
        self.assertTrue(desk._view(self.screen, expanded=True), desk.view_error)
        self.assertEqual(self.lamps()[0], RED)
        gp.countdown = 0
        gp.temperature[2] = 111
        gp.health[2].damage["Engine"] = 0.7
        gp._temperature()
        self.assertTrue(desk._view(self.screen, expanded=True))
        self.assertEqual(self.lamps()[::2], (RED, RED))
        desk.focus = 0
        self.assertTrue(desk._view(self.screen, expanded=True))
        self.assertNotIn(RED, self.lamps())
        desk.focus = 2
        gp.temperature[2] = 93
        gp.health[2].damage["Engine"] = 0
        gp._temperature()
        self.assertTrue(desk._view(self.screen, expanded=True))
        self.assertNotIn(RED, self.lamps())

    def test_timed_sessions_and_adelaide_use_their_own_coolant_estimate(self):
        for qualifying in (False, True):
            run = TimedRun(self.practice, 1967, qualifying=qualifying, era=self.era)
            for car in [*run.cars, Car1989(*self.track.spawn)]:
                self.assertEqual(car.estimated_coolant, 85)
                car.estimated_coolant = 103
                instruments(self.screen, car, self.mirror, 0)
                self.assertEqual(self.lamps(car)[2], RED)
                car.step(1 / 120, 0, 0, 0, self.track)
                instruments(self.screen, car, self.mirror, 0)
                self.assertNotEqual(self.lamps(car)[2], RED)

    def test_other_years_keep_their_original_instruments(self):
        for year in (1988, 1990):
            gp = GrandPrix(self.practice, 3, 1967, era=EraGrid(year, False))
            for car in gp.cars:
                self.assertEqual(dashboard_revs(car), (car.rpm, car.REDLINE_RPM))
                self.assertIsNone(panel_1989(car, 0))
                self.assertIsNone(car.estimated_coolant)
                with patch("downforce.cockpit._panel") as analogue:
                    instruments(self.screen, car, self.mirror, 0)
                    analogue.assert_called_once()
