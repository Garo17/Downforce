"""Photo timing and framing, plus a trip through the isolated 3D renderer."""

import math
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pygame as pg

from downforce import photographer_mesh as mesh
from downforce.adelaide import CIRCUIT, cross_sections, wall_distances
from downforce.adelaide_event import _press
from downforce.adelaide_press import SITES, SIZE
from downforce.adelaide_tv import Television
from downforce.goldstone import _Mesh, _Site
from downforce.scene3d import rotation
from downforce.terrain import Terrain
from downforce.track import Track


class PressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.road, cls.normal, _ = cross_sections(cls.track)
        cls.walls = wall_distances(cls.track)

    def setUp(self):
        self.gpu = SimpleNamespace(_mesh=lambda data: (Mock(), Mock()))
        self.tv = Television(self.gpu, self.road, self.terrain, False)
        self.press = self.tv.press
        self.install(650)

    def install(self, station):
        side = SITES[station]
        n = self.normal[station] * side
        centre = self.road[station] + n * (self.walls[int(side > 0)][station] + 1.6)
        site = _Site(_Mesh(), centre, -n)
        _press(site)
        site.mesh.foundation(0, *centre)
        self.press.install(site, station)

    def car(self, station, elapsed, number=7, speed=50):
        x, y = self.road[station]
        return SimpleNamespace(
            number=number,
            speed=speed,
            x=x,
            y=y,
            z=self.terrain.sample(x, y),
            elapsed=elapsed,
        )

    def render(self, *cars):
        scene = self.tv.frame(cars)
        self.press.capture(cars, 0, None, scene, SimpleNamespace())
        return scene

    def test_both_shutters_frame_the_same_pass_with_planted_feet(self):
        for station in SITES:
            if station not in self.press.pairs:
                self.install(station)
        for station, pair in self.press.pairs.items():
            with self.subTest(station=station):
                self.render()
                self.press.roll.clear()
                legs = [person.base.copy() for person in pair]
                for offset in range(-40, 16, 2):
                    car = self.car(station + offset, 5 + offset / 50)
                    self.render(car)
                shots = [s for s in self.press.roll if s.info.station == station]
                self.assertEqual([s.info.long_lens for s in shots], [True, False])
                for shooter, shot, base in zip(pair, shots, legs, strict=True):
                    np.testing.assert_array_equal(shooter.base, base)
                    car = shot.poses[0]
                    self.assertEqual(shot.info.number, car.number)
                    self.assertEqual(shot.info.elapsed, car.elapsed)
                    pos = shot.matrix @ (car.x, car.y, car.z + 0.54, 1)
                    self.assertGreater(pos[3], 0)
                    np.testing.assert_allclose(pos[:2] / pos[3], 0, atol=0.0001)

    def test_short_zoom_can_pick_up_a_fast_car_from_standby(self):
        for station in SITES:
            with self.subTest(station=station):
                if station not in self.press.pairs:
                    self.install(station)
                short = self.press.pairs[station][1]
                shots = []
                for d in range(-50, 16, 2):
                    car = self.car((station + d) % len(self.road), 2 + d / 80, speed=80)
                    shot = short.shoot((car,), (d,), None if d == -50 else 2 / 80)
                    if shot:
                        shots.append(shot.info.number)
                self.assertEqual(shots, [7])

    def test_waiting_photographers_keep_planted_feet_and_held_cameras(self):
        first = self.tv.frame((), now=4.25)
        after = self.tv.frame((), now=9.5)
        self.assertIs(after, self.tv.frame((), now=9.5))
        moves = []
        for shooter in self.press.pairs[650]:
            camera = self.press.gear[shooter.long_lens][0]
            feet, torso, head, lens = [
                next(matrix for other, matrix in after if other is part)
                for part in (shooter.legs, shooter.torso, shooter.head, camera)
            ]
            before = next(matrix for other, matrix in first if other is shooter.head)
            self.assertFalse(np.allclose(before, head))
            np.testing.assert_array_equal(feet, shooter.base)
            grip_frame = rotation(x=shooter.pitch)
            grip_frame[:3, 3] = mesh.EYE
            np.testing.assert_array_equal(torso @ grip_frame, lens)
            moves.append(np.linalg.solve(torso, head))
            self.assertFalse(shooter.fired)
            self.assertIsNone(shooter.number)
        self.assertFalse(np.allclose(*moves))
        self.assertFalse(self.press.roll)

    def test_flash_is_brief_and_not_a_shadow_or_extra_exposure(self):
        self.render(self.car(625, 1))
        car = self.car(629, 1.08)
        scene = self.render(car)
        self.assertIs(scene, self.render(car))
        self.assertEqual(len(self.press.roll), 1)
        flash = self.press.gear[True][1][0]
        planes = np.zeros((6, 4))
        self.tv.draw(Mock(), planes, scene, 1)
        flash.render.assert_not_called()
        self.tv.draw(Mock(), planes, scene, 0)
        flash.render.assert_called_once()
        after = self.render(self.car(633, 1.16))
        self.tv.draw(Mock(), planes, after, 0)
        flash.render.assert_called_once()
        self.assertEqual(len(self.press.roll), 1)

    def test_a_stopped_car_and_a_seek_do_not_create_photos(self):
        for second in (0, 0.04, 1, 1.6):
            self.render(self.car(629, second, speed=0))
        self.render(self.car(653, 10))
        self.assertFalse(self.press.roll)
        self.render(self.car(657, 10.08))
        self.assertEqual(len(self.press.roll), 1)
        self.render(self.car(629, 0))
        self.assertFalse(self.press.roll)

    def test_late_telephoto_skips_a_car_too_close_to_frame(self):
        self.install(3758)
        long, short = self.press.pairs[3758]
        self.render(self.car(3720, 1))
        # The previous shot in a pack kept the shutter busy during the approach.
        long.last_shot = 1
        self.render(self.car(3745, 1.5))
        car = self.car(3757, 1.74)
        self.render(car)
        self.assertEqual(long.number, car.number)
        self.assertLess(math.dist(long.eye[:2], (car.x, car.y)), 12)
        self.assertFalse(long.fired)
        self.render(self.car(3761, 1.82))
        self.assertTrue(short.fired)

    def test_reverse_pass_in_a_pack_keeps_the_subject_through_the_shutter(self):
        self.tv = Television(self.gpu, self.road, self.terrain, True)
        self.press = self.tv.press
        self.install(650)
        for step in range(36):
            station = 690 - 2 * step
            elapsed = 10 + step / 25
            pair = (self.car(station, elapsed), self.car(station + 12, elapsed, 8))
            self.render(*pair)
            self.render(*reversed(pair))
        self.assertEqual(
            [(s.info.number, s.info.long_lens) for s in self.press.roll],
            [(7, True), (7, False)],
        )

    def test_film_is_bounded_and_frozen_while_live_cameras_move(self):
        for i in range(20):
            self.render(self.car(620, i * 2))
            self.render(self.car(630, i * 2 + 0.2))
            self.render(self.car(654, i * 2 + 0.68))
            self.render(self.car(702, i * 2 + 1.64))
        self.assertEqual(len(self.press.roll), 36)
        self.assertAlmostEqual(self.press.roll[0].elapsed, 4.2)
        first = self.press.roll[0]
        camera = first.matrix.copy()
        self.render(self.car(626, 40))
        np.testing.assert_array_equal(first.matrix, camera)

    def test_later_skid_marks_stay_out_of_the_photo_and_on_the_live_road(self):
        texture = self.gpu.rubber = Mock(size=(5, 3))
        self.render(self.car(620, 1))
        cars = (self.car(630, 1.2),)
        view = SimpleNamespace(patches=(((1, 0, 2, 2), b"abcd"),))
        self.press.capture(cars, 0, None, self.tv.frame(cars), view)
        photo = self.press.roll[0]
        view.patches = (((2, 1, 2, 2), b"wxyz"),)
        self.press.capture(cars, 0, None, self.tv.frame(cars), view)
        with self.press.road_at(photo):
            self.assertEqual(texture.write.call_count, 2)
            texture.write.assert_any_call(
                b"\0cd\0\0", viewport=(0, 1, 5, 1), alignment=1
            )
            texture.write.assert_any_call(bytes(5), viewport=(0, 2, 5, 1), alignment=1)
        texture.write.assert_any_call(b"\0cwx\0", viewport=(0, 1, 5, 1), alignment=1)
        texture.write.assert_any_call(b"\0\0yz\0", viewport=(0, 2, 5, 1), alignment=1)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_review_real_shot_from_mirror_first_without_moving_live_time(self):
        from downforce import graphics
        from downforce.renderer3d import CircuitRenderer
        from downforce.scene3d import Pose
        from downforce.scenery import Camera
        from downforce.spectator_events import Moment
        from downforce.storm import Conditions
        from downforce.vehicle import Car

        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        renderer = CircuitRenderer(self.track, grid_size=2, quality=graphics.STANDARD)
        self.addCleanup(renderer.close)
        cam = Camera(self.track, (768, 460))
        screen = pg.Surface(cam.size)
        for station in (625, 629, 629, 641, 652, 659):
            dx, dy = self.track._direction(station)
            car = Car(*self.road[station], math.atan2(dy, dx))
            car.vx, car.vy = dx * 50, dy * 50
            pose = Pose.sample(0, car, renderer.terrain, elapsed=station / 50)
            renderer.draw(screen, cam, (pose,), 0, 3, 0, 0)
        shots = renderer.photos()
        self.assertEqual(
            [(s.number, s.long_lens) for s in shots], [(7, True), (7, False)]
        )
        first = renderer.photo(0)
        saved = pg.surfarray.array3d(first)
        self.assertEqual(first.get_size(), SIZE)
        second = pg.surfarray.array3d(renderer.photo(1))
        self.assertGreater(saved.std(), 10)
        self.assertFalse(np.array_equal(saved, second))
        np.testing.assert_array_equal(saved, pg.surfarray.array3d(first))
        self.assertEqual(renderer.photos(), shots)

        # A stationary incident has no passing-car trigger. The mirror and
        # cockpit must share each exposure, even with the driver omitted
        # from the mirror's visible field.
        car = Car(*self.road[638], 1.2)
        event = Moment("crash", 20, car.x, car.y)
        for tick in range(24):
            now = 20 + tick / 10
            pose = Pose.sample(0, car, renderer.terrain, elapsed=now)
            weather = Conditions(now, crowd_events=(event,))
            renderer.draw(screen, cam, (pose,), 0, 3, 0, 0, weather)
        roll = renderer.photos()
        self.assertEqual(roll[:2], shots)
        self.assertEqual([s.incident for s in roll[2:]], ["crash", "crash"])
        self.assertGreater(roll[3].elapsed, roll[2].elapsed)
        print_a = pg.surfarray.array3d(renderer.photo(2))
        print_b = pg.surfarray.array3d(renderer.photo(3))
        self.assertGreater(print_a.std(), 10)
        self.assertFalse(np.array_equal(print_a, print_b))
        np.testing.assert_array_equal(saved, pg.surfarray.array3d(renderer.photo(0)))
        np.testing.assert_array_equal(print_a, pg.surfarray.array3d(renderer.photo(2)))
        self.assertEqual(renderer.photos(), roll)

        # A pass confirmed between frames keeps its own car numbers even
        # when one car is the driver's (hidden in the first render pass).
        overtake = Moment("pass", 30 - 15 / 35, *self.road[635], (7, 8))
        for tick in range(-36, 15):
            now = 30 + tick / 20
            gap = 4.65 + 8 * (now - overtake.time)
            field = []
            for index, side in enumerate((1, -1)):
                station = round(650 + tick * 35 / 20 + side * gap / 2)
                nx, ny = self.normal[station]
                xy = self.road[station] + self.normal[station] * side * 1.6
                car = Car(*xy, math.atan2(-nx, ny))
                car.vx, car.vy = ny * (35 + side * 4), -nx * (35 + side * 4)
                field.append(Pose.sample(index, car, renderer.terrain, elapsed=now))
            events = (overtake,) if now >= overtake.time else ()
            renderer.draw(screen, cam, tuple(field), 0, 3, 0, 0, Conditions(now, crowd_events=events))
        pairs = renderer.photos()[len(roll):]
        self.assertEqual({s.contest for s in pairs}, {"battle", "overtake"})
        for index, photo in enumerate(pairs, len(roll)):
            self.assertEqual({photo.number, photo.rival}, {7, 8})
            self.assertGreater(pg.surfarray.array3d(renderer.photo(index)).std(), 10)
        self.assertEqual(renderer.photos(), roll + pairs)
