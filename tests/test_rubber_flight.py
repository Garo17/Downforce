"""1989 tyre debris at simulation speed, without creating a graphics context."""

import pickle
import random
import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from downforce.rubber_flight import RubberFlight, airborne_rubber
from downforce.terrain import Terrain
from downforce.tyre_1989 import Scrub
from downforce.vehicle import Car
from downforce.wheel_data import Wheel


def _car(speed=45, wheel=None):
    car = Car(15, 10, 0)
    car.vx = speed
    car.wheels = [wheel or Wheel(speed, 1800, 0.8, 0.3)] * 4
    return car


def _race(car, *, wet=0, slip=0.4, frequency=120, wear=None, field=1):
    rubber = RubberFlight()
    seen = set()
    schedule = range(4 * frequency + 1)
    for step in schedule:
        now = step / frequency
        for k in range(field):
            car.x = 15 + k * 5 + now * car.vx
            rubber.capture(k, car, now, slip, wet, wear=wear)
        seen.update(f.radius for f in rubber.snapshot(now))
    return rubber.snapshot(now), len(seen)


class RubberFlightTests(unittest.TestCase):
    def test_shedding_is_deterministic_pause_safe_and_uses_no_global_randomness(self):
        state = random.getstate()
        fast, count = _race(_car())
        self.assertEqual(_race(_car()), (fast, count))
        self.assertEqual(random.getstate(), state)
        self.assertEqual(pickle.loads(pickle.dumps(fast)), fast)
        sampled, count_at_60 = _race(_car(), frequency=60)
        self.assertEqual(count_at_60, count)
        self.assertEqual(len(sampled), len(fast))

    def test_worn_loaded_cornering_tyres_shed_more(self):
        car = _car()
        _, fresh = _race(car)
        _, wet = _race(car, wet=1)
        _, fitted_worn = _race(car, wear=[1.0] * 12)
        car.tyre_scrub = Scrub()
        car.tyre_scrub.wear[:] = [1.0] * 12
        _, scrubbed = _race(car)
        straight = Wheel(45, 1800, 0.04, 0.3)
        _, straight_count = _race(_car(wheel=straight), slip=0)
        _, lightly_loaded = _race(_car(wheel=replace(straight, load=200)), slip=0)
        self.assertGreater(fresh, 3 * wet)
        self.assertGreater(fresh, 2 * straight_count)
        self.assertGreater(straight_count, lightly_loaded)
        self.assertGreater(fitted_worn, 1.4 * fresh)
        self.assertEqual(scrubbed, fitted_worn)

    def test_stationary_off_road_unloaded_and_flat_tyres_do_not_shed(self):
        road = Wheel(45, 1800, 1.2, 0.7)
        cases = (
            _car(0, road),
            _car(wheel=replace(road, grass=True)),
            _car(wheel=replace(road, load=40)),
            _car(wheel=replace(road, flat=True)),
        )
        for car in cases:
            with self.subTest(wheel=car.wheels[0], speed=car.vx):
                self.assertEqual(_race(car, slip=1), ((), 0))

    def test_one_rear_tyre_casts_a_low_skip_away_from_the_driving_line(self):
        car = _car()
        good = Wheel(45, 1800, 1.2, 0.7)
        blocked = replace(good, grass=True)
        car.wheels = [blocked, blocked, good, blocked]
        rubber = RubberFlight()
        for step in range(121):
            now = step / 120
            car.x = 15 + car.vx * now
            rubber.capture(0, car, now, 0.7)
            if rubber.snapshot(now):
                break
        (start,) = rubber.snapshot(now)
        self.assertAlmostEqual(start.x, car.x - car.REAR, delta=0.60)
        self.assertLess(start.y, car.y - car.HALF_TRACK)
        self.assertEqual(rubber.snapshot(now), (start,))

        car.y += 20
        car.heading += 1.8
        chip = rubber._chips[0]
        (flight,) = rubber.snapshot(chip.born + chip.hop * 0.5)
        (land,) = rubber.snapshot(chip.born + chip.hop)
        (bounce,) = rubber.snapshot(chip.born + chip.hop + 0.085)
        (roll,) = rubber.snapshot(chip.born + chip.hop + 0.23)
        self.assertGreater(flight.lift, 0.18)
        self.assertAlmostEqual(land.lift, 0.0)
        self.assertGreater(bounce.lift, 0.03)
        self.assertGreater(roll.x, start.x)
        self.assertLess(roll.y, start.y - 2)
        self.assertLess(abs(roll.y - start.y), 4.5)
        self.assertNotEqual(start.tumble, flight.tumble)
        self.assertLess(roll.alpha, bounce.alpha)
        self.assertEqual(rubber.snapshot(now + 1.0), ())

    def test_shards_use_rendered_banked_road_and_keep_the_bridge_level(self):
        fragments, _ = _race(_car())
        row, col = np.mgrid[:48, :420]
        field = (10 + 0.022 * col + 0.045 * row).astype("f4")

        def crossing(_, __, reference):
            return (25.0, True) if reference >= 12.5 else None

        deck = SimpleNamespace(contact=crossing)
        track = SimpleNamespace(
            width=210, height=24, layers={"height": field}, decks=(deck,)
        )
        terrain = Terrain(track)
        view = SimpleNamespace(eye=(0.37, 0.13, 0.9197))
        ground = []
        airborne_rubber(ground, view, terrain, fragments)
        points = np.asarray(ground)
        self.assertEqual(points.shape[1], 10)
        self.assertEqual(len(points) % 3, 0)
        self.assertTrue(np.isfinite(points).all())
        road = terrain.sample(*points[:, :2].T)
        self.assertTrue(((road < points[:, 2]) & (points[:, 2] < road + 0.65)).all())
        self.assertLess(points[:, 6:9].max(), 0.18)
        self.assertGreater(len(np.unique(points[:, 6])), 3)
        bridge = []
        upper = tuple(f._replace(road_height=25) for f in fragments)
        airborne_rubber(bridge, view, terrain, upper)
        self.assertTrue(all(25 < vertex[2] < 25.65 for vertex in bridge))

    def test_peak_full_grid_is_bounded(self):
        hard_corner = Wheel(50, 4000, 1.7, 1.7)
        fragments, count = _race(_car(50, hard_corner), slip=1, wear=[1] * 12, field=26)
        self.assertGreater(count, 600)
        self.assertLessEqual(len(fragments), 192)

    def test_contact_shadow_fades_with_height_and_is_skipped_at_distance(self):
        fragments, _ = _race(_car())
        chip = fragments[0]._replace(radius=0.05, alpha=1.0)
        terrain = Terrain(SimpleNamespace(width=200, height=20, layers={}))
        near = SimpleNamespace(eye=(0, 0, 1), ppm=50)
        distant = SimpleNamespace(eye=(0, 0, 1), ppm=9)
        subpixel = SimpleNamespace(eye=(0, 0, 1), ppm=0.5)
        offscreen = SimpleNamespace(matrix=np.identity(4))

        def vertices(lift, view):
            out = []
            airborne_rubber(out, view, terrain, (chip._replace(lift=lift),))
            return out

        def shadow(lift):
            return [vertex for vertex in vertices(lift, near) if vertex[5] < 0.5]

        low = shadow(0.03)
        high = shadow(0.19)
        self.assertEqual(len(low), 6)
        self.assertEqual(len(high), 6)
        self.assertTrue(all(vertex[2] == 0.012 for vertex in low + high))
        self.assertGreater(low[0][-1], high[0][-1])
        self.assertEqual(shadow(0.32), [])
        distant_vertices = vertices(0.03, distant)
        self.assertTrue(
            distant_vertices and all(vertex[5] == 1 for vertex in distant_vertices)
        )
        self.assertEqual(vertices(0.03, subpixel), [])
        self.assertEqual(vertices(0.03, offscreen), [])
