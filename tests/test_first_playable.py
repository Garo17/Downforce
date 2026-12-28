"""Drive the first playable acceptance circuit through the desktop controls."""

import math
import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.draw import H, W, font
from downforce.drive import DT
from downforce.engine_specs import for_number
from downforce.track import BARRIER, ROAD, RUNOFF

WASD = pg.K_w, pg.K_s, pg.K_a, pg.K_d
ARROWS = pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT
START = 80, 43
INPUT_TICKS = 6


def paint_circuit(path):
    """A 20-pixel road, grass inside the loop and a short wall by the straight."""
    image = pg.Surface((480, 320))
    grass = (45, 145, 60)
    image.fill(grass)
    for radius, colour in ((84, "white"), (64, grass)):
        pg.draw.rect(image, colour, (96, 160 - radius, 288, 2 * radius))
        for x in (96, 384):
            pg.draw.circle(image, colour, (x, 160), radius)
    pg.draw.rect(image, "black", (168, 64, 76, 4))
    pg.image.save(image, path)


class FirstPlayable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        drivers = patch.dict(
            os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"
        )
        drivers.start()
        cls.addClassCleanup(drivers.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.png = self.home / "Paint Circuit.png"
        paint_circuit(self.png)
        self.app = App(self.window, self.home)
        self.key(pg.K_m)
        self.app.event(pg.event.Event(pg.DROPFILE, file=str(self.png)))
        self.assertEqual(self.app.state, "edit", self.app.notice)
        editor = self.app.editor
        point = tuple(round(value) for value in editor.point(START))
        self.app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=point))
        self.assertFalse(editor.error)
        track = editor.track
        self.assertTrue(track.route)
        self.assertFalse(track.layers)
        self.assertEqual((track.width, track.height), (240, 160))
        self.assertEqual(track.surface_at(100, 33), BARRIER)
        self.assertEqual(track.surface_at(100, 35), RUNOFF)
        self.assertEqual(track.surface_at(*START), ROAD)
        self.assertLess(math.dist(track.route[0], START), 0.6)
        self.assertAlmostEqual(
            math.dist(track.gates[0].a, track.gates[0].b), 10, delta=0.01
        )
        self.key(pg.K_d)
        self.assertLess(track.gates[0].forward[0], -0.99)
        self.app.draw()
        self.key(pg.K_d, pg.K_RETURN, pg.K_SPACE)
        self.assertEqual(self.app.state, "drive", self.app.notice)
        self.track = track
        self.session = self.app.session
        self.addCleanup(self.session.close)
        self.car = self.session.car
        self.timer = self.session.timer
        self.assertIs(self.session.track, self.track)
        if not self.session.classic:
            self.key(pg.K_x)
        self.assertTrue(self.session.classic)
        self.assertGreater(track.gates[0].forward[0], 0.99)
        self.assertEqual((self.car.x, self.car.y, self.car.heading), track.spawn)
        self.keys = WASD

    def key(self, *keys):
        for key in keys:
            self.app.event(pg.event.Event(pg.KEYDOWN, key=key))

    def drive(self, throttle=False, brake=False, steer=0, *, ticks=INPUT_TICKS):
        pressed = defaultdict(
            bool, zip(self.keys, (throttle, brake, steer < 0, steer > 0), strict=True)
        )
        for _ in range(ticks):
            self.app.update(DT, pressed)
            if self.car.contact:
                return True
        return False

    def aim(self, point, speed):
        car = self.car
        angle = math.atan2(point[1] - car.y, point[0] - car.x) - car.heading
        error = math.sin(angle) - 0.25 * car.yaw_rate
        steer = 1 if error > 0.015 else -1 if error < -0.015 else 0
        return self.drive(car.speed < speed, car.speed > speed + 1, steer)

    def head_to(self, point, speed, *, expect_contact=False):
        for _ in range(240):
            if math.dist(point, (self.car.x, self.car.y)) < 2:
                self.assertFalse(expect_contact, "Reached the far side of the wall")
                return
            if self.aim(point, speed):
                self.assertTrue(
                    expect_contact, f"Unexpected wall contact on the way to {point}"
                )
                return
        self.fail(
            f"Did not reach {point}. Last position was {(self.car.x, self.car.y)}"
        )

    def follow_route(self, finish, *, speed):
        """Choose held digital keys from a moving target about a second ahead."""
        route, car = self.track.route, self.car
        n = len(route)
        i = min(range(n), key=lambda j: math.dist(route[j], (car.x, car.y)))
        for _ in range(1200):
            if finish():
                return
            i = min(
                range(i - 5, i + 11),
                key=lambda j: math.dist(route[j % n], (car.x, car.y)),
            )
            target = route[(i + round(0.95 * max(car.speed, 8))) % n]
            self.assertFalse(
                self.aim(target, speed),
                f"Unexpected wall contact at {(car.x, car.y)} near {route[i % n]}",
            )
        self.fail(
            f"Did not reach timing target near {(car.x, car.y)}: {self.timer.message}"
        )

    def stop(self):
        for _ in range(60):
            if self.car.speed == 0:
                return
            self.drive(brake=True)
        self.fail(f"The car was still moving at {self.car.speed} m/s after braking")

    def test_first_playable_laps_and_timing_recovery(self):
        car, timer, session = self.car, self.timer, self.session
        engine = for_number(7, session.team_engine)
        self.assertEqual((engine.code, engine.litres), ("V12", 3.0))
        self.assertEqual(car.MASS, 600)
        self.assertAlmostEqual(car.POWER / 745.7, 440)
        self.assertGreater(car.FRONT, car.REAR)
        self.assertFalse(car.wing.fitted)
        self.assertIsNone(session.pilot)
        self.assertIsNone(session.rival)
        self.follow_route(lambda: timer.active and car.x > START[0] + 3, speed=12)
        self.assertGreater(car.speed, 0)
        self.assertEqual(session.gas, 1)
        self.assertEqual(car.gear, 1)
        self.key(pg.K_e)
        self.assertEqual(car.gear, 2)
        self.key(pg.K_q)
        self.assertEqual(car.gear, 1)

        # Operate the 2D camera with the car already moving on a timed lap.
        def snapshot():
            return car.x, car.y, car.vx, car.vy, car.heading, timer.elapsed

        before = snapshot()
        car_up, zoom = session.cam.up, session.cam.zoom
        self.key(pg.K_c, pg.K_MINUS)
        self.assertNotEqual(session.cam.up, car_up)
        self.assertLess(session.cam.zoom, zoom)
        self.app.draw()
        expected_angle = -math.pi / 2 - car.heading if session.cam.up else 0
        self.assertAlmostEqual(session.cam.angle, expected_angle)
        self.assertEqual(snapshot(), before)
        self.key(pg.K_TAB)
        self.assertTrue(session.cam.overview)
        self.app.draw()
        self.assertEqual(snapshot(), before)
        for world in ((0, 0), (self.track.width, self.track.height)):
            self.assertTrue(
                self.app.canvas.get_rect().collidepoint(session.cam.screen(world))
            )
        self.drive(throttle=True)
        self.assertGreater(car.x, before[0])
        self.assertAlmostEqual(timer.elapsed, before[-1] + INPUT_TICKS * DT)
        self.key(pg.K_TAB)
        self.assertFalse(session.cam.overview)

        # Run off the first straight and hit the wall before checkpoint 1.
        self.assertEqual(car.steering, 0)
        self.drive(steer=-1, ticks=1)
        initial_steering = car.steering
        self.assertLess(initial_steering, 0)
        self.drive(steer=-1, ticks=INPUT_TICKS - 1)
        self.assertLess(car.steering, initial_steering)
        self.head_to((109, 30), 11, expect_contact=True)
        self.assertEqual(self.track.surface_at(car.x, car.y), RUNOFF)
        self.assertGreater(car.y, 34)
        self.assertTrue(car.clear_of_barriers(self.track))
        self.assertFalse(timer.invalid)
        self.assertEqual(timer.next_gate, 1)
        self.head_to((132, 43), 11)
        self.assertEqual(self.track.surface_at(car.x, car.y), ROAD)
        self.follow_route(lambda: timer.laps == 1, speed=16)
        first = timer.best
        self.assertEqual(first, timer.last)
        self.assertEqual(first, self.app.best.times[self.app.ident])
        self.assertGreater(first, self.track.length / 17)

        # Cut through the grass to rejoin the far straight after checkpoint 1.
        for point in (
            (106, 48),
            (132, 77),
            (135, 94),
            (124, 110),
            (108, 117),
            (90, 117),
        ):
            self.head_to(point, 10)
        self.assertTrue(timer.invalid)
        self.assertEqual(timer.message, "Missed checkpoint 1")
        self.follow_route(
            lambda: timer.active and timer.next_gate == 1 and not timer.invalid,
            speed=16,
        )
        self.assertEqual(session.event, "start")
        self.assertEqual(timer.laps, 1)
        self.assertEqual(timer.best, first)
        self.assertEqual(self.app.best.times[self.app.ident], first)

        # Brake, shift through neutral and drive back across the line in reverse.
        self.stop()
        self.key(pg.K_q, pg.K_q)
        self.assertEqual(car.gear, -1)
        for _ in range(200):
            self.drive(throttle=True)
            if timer.invalid:
                break
        self.assertEqual(timer.message, "Wrong way across the line")
        self.assertFalse(timer.active)
        self.assertEqual(timer.laps, 1)
        self.assertEqual(timer.best, first)
        self.assertEqual(self.app.best.times[self.app.ident], first)

        # Recover without a reset, with the other complete set of driving keys.
        self.keys = ARROWS
        self.stop()
        self.key(pg.K_e, pg.K_e)
        self.assertEqual(car.gear, 1)
        self.follow_route(lambda: timer.laps == 2, speed=20)
        self.assertEqual(session.event, "best")
        self.assertLess(timer.best, first)
        self.assertEqual(timer.best, timer.last)
        self.assertEqual(
            App(self.window, self.home).best.times[self.app.ident], timer.best
        )
