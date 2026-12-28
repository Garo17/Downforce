"""Weather visuals must obey the camera, tyre positions and race clock."""

import unittest
from pathlib import Path
from types import SimpleNamespace

import pygame as pg

from downforce.pit_art import _spare
from downforce.rain_art import RainArt
from downforce.scenery import Camera
from downforce.stint import WET
from downforce.track import Track
from downforce.vehicle import Car
from downforce.weather import Forecast, Weather


class RainArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")

    def setUp(self):
        car = Car(*self.track.spawn)
        self.art = RainArt(self.track)
        self.gp = SimpleNamespace(
            race=SimpleNamespace(elapsed=3.4),
            countdown=0,
            cars=[car],
            weather=Weather(self.track, Forecast("rain", 1967, 10, 34)),
        )
        self.cam = SimpleNamespace(
            angle=0, ppm=13, origin=pg.Vector2(car.x, car.y), middle=pg.Vector2(210, 80)
        )
        self.cam.screen = lambda point: Camera.screen(self.cam, point)

    def frame(self, active=(0,)):
        dst = pg.Surface((300, 160))
        dst.fill((99, 98, 91))
        self.art.draw(dst, self.cam, self.gp, active, 0)
        return pg.image.tobytes(dst, "RGB")

    def test_dry_race_and_wet_pit_marking(self):
        self.gp.weather = Weather(self.track, Forecast("dry", 1967, 10, 34))
        self.assertEqual(self.frame(), bytes((99, 98, 91)) * 300 * 160)
        stripe = _spare(True, WET).get_at((62, 22))
        self.assertGreater(stripe.b, 2 * stripe.r)

    def test_rain_pauses_and_spray_requires_a_moving_car(self):
        parked = self.frame()
        self.assertEqual(parked, self.frame(()))
        self.gp.cars[0].vx = 33
        moving = self.frame()
        self.assertNotEqual(parked, moving)
        self.assertEqual(moving, self.frame())
        self.gp.race.elapsed += 0.1
        self.assertNotEqual(moving, self.frame())
        self.cam.angle = 1.8
        self.cam.ppm = 35
        self.assertNotEqual(moving, self.frame())
