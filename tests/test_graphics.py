"""Garage graphics controls and the GPU resolve at each render scale."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce import graphics
from downforce.app import App
from downforce.draw import H, W, font


class GraphicsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(graphics, "selected", graphics.HIGH))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_garage_keyboard_and_mouse_restore_selection(self):
        self.enterContext(patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"))
        pg.init()
        self.addCleanup(pg.quit)
        self.addCleanup(font.cache_clear)
        app = App(pg.display.set_mode((W, H)), self.home)
        self.addCleanup(app.action, "quit")

        def click(name):
            rect = next(rect for cmd, rect, *_ in app.buttons() if cmd == name)
            app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=pg.Rect(rect).center, button=1))

        self.assertIs(graphics.selected, graphics.HIGH)
        click("graphics")
        app.draw()
        self.assertEqual(app.state, "graphics")
        app.key(pg.K_1)
        self.assertIs(graphics.selected, graphics.STANDARD)
        click("Ultra")
        app.key(pg.K_ESCAPE)
        self.assertEqual(app.state, "garage")
        graphics.selected = graphics.HIGH
        graphics.load(app.graphics_path)
        self.assertIs(graphics.selected, graphics.ULTRA)
        app.key(pg.K_F10)
        app.key(pg.K_2)
        app.key(pg.K_RETURN)
        self.assertIs(graphics.selected, graphics.HIGH)
        self.assertEqual(app.state, "garage")

    def test_invalid_preference_uses_high(self):
        path = self.home / "graphics.txt"
        for data in (b"Unknown", b"\xff"):
            path.write_bytes(data)
            graphics.selected = graphics.ULTRA
            graphics.load(path)
            self.assertIs(graphics.selected, graphics.HIGH)

    def test_motion_follows_only_the_selected_car_in_forward_driving_views(self):
        from downforce.renderer3d import _motion

        view = SimpleNamespace(origin=(3, 4), matrix=np.eye(4), mode=1, rear=False)
        car = SimpleNamespace(x=3, y=4, speed=0, heading=0, pitch=0)
        poses = (SimpleNamespace(x=1, y=2, speed=90), car)
        for view.mode in (1, 3):
            for car.speed, gain in ((0, 0), (15, 0), (45, .5), (75, 1), (100, 1)):
                self.assertEqual(_motion(view, poses)[3], gain)
        view.rear = True
        self.assertEqual(_motion(view, poses)[3], 0)
        view.rear = False
        for view.mode in (0, 2, 4):
            self.assertEqual(_motion(view, poses)[3], 0)

    def test_focus_range_scales_with_the_lens_and_keeps_distant_subjects_sharp(self):
        from downforce.renderer3d import _focus_depths

        for distance, scale in ((12, 1), (12, 1 / 12), (135, 1)):
            view = SimpleNamespace(matrix=np.eye(4), origin=(0, 0), altitude=0)
            view.matrix[3] = (0, 0, -scale, distance * scale)
            depths = _focus_depths(view, .25 * scale)
            start, end = .25 / (1 - np.array(depths))
            self.assertAlmostEqual(start, max(80, distance + 15))
            self.assertAlmostEqual(end - start, 200)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_far_blur_fades_in_without_spreading_near_silhouettes(self):
        from downforce.renderer3d import _GPU

        for preset in graphics.PRESETS:
            with self.subTest(preset=preset.name):
                gpu = _GPU(None, bytearray(16 * 16 * 4), 1, preset)
                try:
                    _, resolved, output, raw = gpu._target((16, 16), with_depth=True)
                    w, h = resolved.size
                    # The same edge at three distances, then a near white
                    # object against a far black background.
                    scene = np.zeros((h, w, 4), "u1")
                    scene[:, w // 2:, :3] = 255
                    scene[:, :, 3] = 255
                    metres = np.repeat([60, 120, 350, 350], h // 4)
                    metres = np.broadcast_to(metres[:, None], (h, w)).copy()
                    metres[3 * h // 4:, w // 2:] = 5
                    resolved.color_attachments[0].write(scene)
                    resolved.color_attachments[0].use(0)
                    resolved.depth_attachment.write((1 - .25 / metres).astype("f4"))
                    resolved.depth_attachment.use(1)
                    output.use()

                    frames = []
                    for focus in ((1 - .25 / 80, 1 - .25 / 280), (0, 0)):
                        gpu.downsample.program["focus_depth"].value = focus
                        gpu.downsample.render(vertices=3)
                        output.read_into(raw, components=4)
                        frames.append(raw.reshape(16, 16, 4)[:, :, 0].copy())

                    soft, sharp = frames
                    change = soft.astype(np.int16) - sharp
                    self.assertTrue(0 < change[5, 7] < change[9, 7] < 32)
                    self.assertTrue(-32 < change[9, 8] < change[5, 8] < 0)
                    np.testing.assert_array_equal(change[[1, 13]], 0)
                    np.testing.assert_array_equal(change[:, :7], 0)
                    np.testing.assert_array_equal(change[:, 9:], 0)
                finally:
                    gpu.close()

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_ambient_occlusion_darkens_contacts_and_preserves_other_depths(self):
        from downforce.renderer3d import _GPU

        width, height = size = (128, 128)
        for preset in graphics.PRESETS:
            with self.subTest(preset=preset.name):
                gpu = _GPU(None, bytearray(width * height * 4), 1, preset)
                try:
                    _, resolved, output, raw = gpu._target(size, with_depth=True)
                    w, h = resolved.size
                    scene = np.full((h, w, 4), 200, "u1")
                    scene[:, :, 3] = 255
                    resolved.color_attachments[0].write(scene)
                    resolved.color_attachments[0].use(0)
                    # A shallow contact, a deep silhouette, sky and a cabin layer.
                    depths = np.repeat([[5.4, 5], [5.4, 2], [np.inf, 5], [1.8, 1.64]], h // 4, axis=0)
                    metres = np.repeat(depths, w // 2, axis=1)
                    resolved.depth_attachment.write((1 - .25 / metres).astype("f4"))
                    resolved.depth_attachment.use(1)
                    gpu.ctx.enable_only(0)
                    output.use()
                    program = gpu.downsample.program
                    program["rays"].write(np.eye(3, dtype="f4"))
                    program["near_clip"].value = .25

                    frames = []
                    for setting in ((0, 0), (.3, 2.1), (.3, 0), (0, 0)):
                        program["ambient_occlusion"].value = setting
                        gpu.downsample.render(vertices=3)
                        output.read_into(raw, components=4)
                        frames.append(raw.reshape(height, width, 4).copy())

                    baseline, guarded, unguarded, reset = frames
                    change = baseline[:, :, 0].astype(np.int16) - guarded[:, :, 0]
                    self.assertTrue(0 < change[16, 61] < 40)
                    np.testing.assert_array_equal(change[16, :54], 0)
                    np.testing.assert_array_equal(change[16, 64:], 0)
                    np.testing.assert_array_equal(change[48], 0)
                    np.testing.assert_array_equal(change[80], 0)
                    np.testing.assert_array_equal(change[112, 54:74], 0)
                    self.assertLess(unguarded[112, 61, 0], baseline[112, 61, 0])
                    np.testing.assert_array_equal(guarded[:, :, 3], baseline[:, :, 3])
                    np.testing.assert_array_equal(reset, baseline)
                finally:
                    gpu.close()

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_light_blur_preserves_car_pixels_and_switches_off_cleanly(self):
        from downforce.renderer3d import _GPU

        size = (128, 8)
        for preset in graphics.PRESETS:
            with self.subTest(preset=preset.name):
                gpu = _GPU(None, bytearray(128 * 8 * 4), 1, preset)
                try:
                    _, resolved, output, raw = gpu._target(size, blur=True)
                    w, h = resolved.size
                    # A white stripe crosses moving scenery and a stationary car.
                    scene = np.zeros((h, w, 4), "u1")
                    scene[:, w // 2:, :3] = 255
                    scene[h // 2:, :, 3] = 255
                    resolved.color_attachments[0].write(scene)
                    resolved.color_attachments[0].use(0)
                    output.use()

                    frames = []
                    for gain in (0, 1, 0):
                        gpu.downsample.program["motion"].value = (1, 0, 0, gain)
                        gpu.downsample.render(vertices=3)
                        output.read_into(raw, components=4)
                        frames.append(raw.reshape(8, 128, 4)[:, :, 0].astype(np.int16))

                    sharp, moving, stopped = frames
                    self.assertTrue(0 < moving[1, 63] - sharp[1, 63] < 50)
                    self.assertTrue(0 < sharp[1, 64] - moving[1, 64] < 50)
                    np.testing.assert_array_equal(moving[:, :62], sharp[:, :62])
                    np.testing.assert_array_equal(moving[4:], sharp[4:])
                    np.testing.assert_array_equal(stopped, sharp)
                finally:
                    gpu.close()

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_render_sizes_and_pixel_coverage(self):
        from downforce.renderer3d import _GPU

        for preset, width in zip(graphics.PRESETS, (2, 3, 4)):
            with self.subTest(preset=preset.name):
                gpu = _GPU(None, bytearray(16), 1, preset)
                try:
                    ms, resolved, output, raw = gpu._target((2, 2))
                    self.assertEqual(ms.size, (width, width))
                    self.assertEqual(ms.samples, min(preset.samples, gpu.ctx.max_samples))
                    self.assertEqual(resolved.size, ms.size)
                    self.assertEqual(output.size, (2, 2))
                    if width == 2:
                        self.assertIs(resolved, output)
                        continue
                    # One white texel in the corner covers 4/9 or 1/4 of the first pixel.
                    texels = np.zeros((width, width, 4), "u1")
                    texels[0, 0] = 255
                    scene = resolved.color_attachments[0]
                    scene.write(texels)
                    scene.use(0)
                    output.use()
                    gpu.downsample.render(vertices=3)
                    output.read_into(raw, components=4)
                    np.testing.assert_allclose(raw[::4], [255 / preset.scale**2, 0, 0, 0], atol=1)
                finally:
                    gpu.close()
