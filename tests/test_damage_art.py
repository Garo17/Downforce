"""Mechanical repair camera and on-track effects are race-clock sampled."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.aerodynamics import Wing
from downforce.car_art import draw_car
from downforce.damage import WING_JOBS, Hazard, Health, repair_time
from downforce.damage_art import draw_damage, draw_hazards
from downforce.draw import font
from downforce.pit_art import draw_pit
from downforce.strategy import service_time
from downforce.vehicle import Car


class DamageArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        drivers = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        drivers.start()
        cls.addClassCleanup(drivers.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((1, 1))

    def setUp(self):
        self.view = pg.Surface((914, 434))
        self.cam = SimpleNamespace(angle=0.0, ppm=27, screen=lambda p: pg.Vector2(p) * 27)
        self.car = Car(19, 8, 0)
        self.car.wing = Wing(3, 3, 3)
        self.car.vx = 31
        self.state = Health()

    def field(self, t, marks=()):
        self.view.fill("grey")
        draw_hazards(self.view, self.cam, marks, t)
        draw_car(self.view, self.cam.screen((self.car.x, self.car.y)), self.cam.ppm, 0,
                 wing=self.car.wing, wing_damage=tuple(self.state.damage[p] for p in WING_JOBS))
        draw_damage(self.view, self.cam, self.car, self.state, t)
        return pg.image.tobytes(self.view, "RGB")

    def test_damage_is_visible_and_reversible(self):
        clear = self.field(0)
        self.assertEqual(clear, self.field(1))
        for part in self.state.damage:
            self.state.damage[part] = 0.91
            self.assertNotEqual(clear, self.field(0))
            self.state.damage[part] = 0
        tyres = set()
        for flat in ("FL", "FR", "RL", "RR"):
            self.state.puncture = flat
            tyres.add(self.field(1))
        self.assertEqual(len(tyres), 4)
        self.state.damage["Engine"] = 0.82
        smoke = self.field(8.2)
        self.assertNotEqual(smoke, self.field(8.3))
        self.assertEqual(smoke, self.field(8.2))
        self.state.service(self.car, ("Engine",), True, 3)
        self.assertEqual(clear, self.field(8.2))

    def test_marks_follow_hazard_lifetime(self):
        clear = self.field(0)
        for kind in ("oil", "debris"):
            marks = [Hazard(kind, 11.2, 7.4, 1.2, 12.35, 1, 0)]
            fresh = self.field(1, marks)
            self.assertNotEqual(fresh, clear)
            self.assertEqual(fresh, self.field(5, marks))
            self.assertEqual(self.field(12.35, marks), clear)

    def test_repairs_sequence_before_tyres_and_fuel(self):
        jobs = ("Engine", "Brakes", "Rear", "Clutch", "Front")
        extra = repair_time(jobs)
        routine = service_time(3, 6)

        def frame(seconds, repairs=jobs):
            duration = routine + repair_time(repairs)
            draw_pit(
                self.view,
                7,
                "service",
                seconds / duration,
                duration - seconds,
                1,
                3,
                4,
                10,
                repairs=repairs,
                repair_seconds=repair_time(repairs),
            )
            # Compare the camera view independently of the countdown caption.
            return pg.image.tobytes(self.view.subsurface((0, 0, 914, 381)), "RGB")

        clock = 0.0
        jobs_seen = set()
        for part in jobs:
            mid = repair_time([part]) / 2
            shot = frame(clock + mid)
            self.assertEqual(shot, frame(mid, (part,)))
            self.assertNotEqual(shot, frame(clock + mid + 0.23))
            jobs_seen.add(shot)
            clock += 2 * mid
        self.assertEqual(len(jobs_seen), len(jobs))
        self.assertEqual(frame(extra + 3), frame(3, ()))
        self.assertEqual(frame(extra + 7), frame(7, ()))
