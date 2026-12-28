"""The floor influences all four tyres, the driver and the lap clock."""

import unittest
from dataclasses import FrozenInstanceError
from itertools import pairwise
from math import cos, sin
from pathlib import Path

from downforce.aerodynamics import Wing
from downforce.ground_effect import Floor, FloorGrid, Reading, fit_floors
from downforce.neural import DT, Driver, Road
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack
from tools.benchmark_ground import flying_lap


class FloorEntryTests(unittest.TestCase):
    def test_rules_adoption_and_independent_heights(self):
        for year in range(1967, 2000):
            legal = 1977 <= year < 1983
            conventional = FloorGrid(year, False)
            self.assertEqual(
                tuple(f.active for f in conventional.floors),
                (False, False, legal, legal, legal and year >= 1979, legal and year >= 1979),
            )
            if not legal:
                with self.assertRaises(ValueError):
                    FloorGrid(year, True)
                continue
            a, b = FloorGrid(year, True, (0, 2)).floors[:2]
            self.assertLess(a.height_mm, b.height_mm)
            self.assertEqual(a.height_mm >= 60, year == 1981)
            self.assertEqual(a.sample(0).gap_mm, a.height_mm)
            self.assertTrue(a.active and b.active)
            if year == 1981:
                self.assertLess(a.sample(40).gap_mm, 60)

    def test_grid_validation_and_json_contract(self):
        for args in (
            (1966, False),
            (2000, False),
            (1977.0, False),
            ("1977", True),
            (1977, 1),
            (1980, True, [1, 2]),
            (1980, True, (1,)),
            (1980, True, (1.0, 2)),
            (1980, True, (True, 1)),
            (1980, True, (0, 3)),
            (1980, True, (-1, 2)),
            (1980, False, (0, 2)),
            (1983, False, (1, 0)),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                FloorGrid(*args)
        grid = FloorGrid(1981, True, (0, 2))
        record = grid.to_dict()
        self.assertEqual(record, {"year": 1981, "tunnels": True, "ride": [0, 2]})
        self.assertEqual(FloorGrid.from_dict(record), grid)
        for obj in (
            None,
            {},
            dict(record, load=42),
            dict(record, ride=(0, 2)),
            dict(record, year=1983),
        ):
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                FloorGrid.from_dict(obj)
        with self.assertRaises(FrozenInstanceError):
            grid.floors[0].ride = 3
        with self.assertRaises(ValueError):
            Floor(1983, True)

    def test_fitting_checks_year_before_modifying_any_car(self):
        cars = [Car(0, 0, 0) for _ in range(6)]
        grid = FloorGrid(1977, True, (2, 0))
        with self.assertRaises(ValueError):
            fit_floors(cars, grid, EraGrid(1983, False))
        with self.assertRaises(ValueError):
            fit_floors(cars[:-1], grid)
        with self.assertRaises(ValueError):
            cars[0].fit_floor(grid)
        self.assertTrue(all(car.floor is None for car in cars))
        self.assertEqual(fit_floors(cars, grid, EraGrid(1977, True)), grid.floors)
        self.assertEqual(tuple(c.floor for c in cars), grid.floors)
        self.assertEqual(fit_floors(cars), (None,) * 6)
        self.assertTrue(all(c.floor is None and c.floor_reading == Reading() for c in cars))


class FloorForceTests(unittest.TestCase):
    def test_development_then_the_legislative_reset(self):
        floors = [Floor(year, True) for year in range(1977, 1983)]
        self.assertEqual(
            [floor.skirt for floor in floors],
            ["Flexible", "Sliding", "Sliding", "Sliding", "Fixed", "Fixed"],
        )
        loads = [floor.sample(40).load for floor in floors]
        self.assertTrue(all(a < b for a, b in pairwise(loads[:4])))
        self.assertGreater(loads[3], loads[4])
        self.assertGreater(loads[5], loads[4])
        self.assertEqual(Floor(1983, False).sample(50), Reading())

    def test_dynamic_pressure_and_seal_loss(self):
        floor = Floor(1982, True)
        for speed in (0, -10):
            self.assertEqual((floor.sample(speed).load, floor.sample(speed).drag), (0, 0))
        fast = floor.sample(40)
        self.assertGreater(fast.load, 4 * floor.sample(20).load)
        self.assertGreater(fast.drag, floor.sample(20).drag)
        for disturbance in ({"roll": 0.04}, {"pitch": -0.03}, {"bump": 0.3}, {"slip": 0.6}):
            reading = floor.sample(40, **disturbance)
            self.assertLess(reading.seal, fast.seal)
            self.assertLess(reading.load, fast.load)
            self.assertGreater(reading.drag, fast.drag)
        with self.assertRaises(FrozenInstanceError):
            fast.load = 0

    def test_low_trim_wins_on_smooth_road_and_chokes_on_a_bump(self):
        low, high = FloorGrid(1980, True, (0, 2)).floors[:2]
        self.assertGreater(low.sample(40).load, high.sample(40).load)
        strike = low.sample(40, bump=0.5)
        self.assertTrue(strike.bottomed)
        self.assertEqual((strike.gap_mm, strike.load, strike.seal), (0, 0, 0))
        self.assertGreater(strike.drag, high.sample(40, bump=0.5).drag)
        self.assertGreater(high.sample(40, bump=0.5).load, 0)
        self.assertTrue(low.sample(60).bottomed)

    def test_wheel_load_and_drag_are_additive_to_wings(self):
        track = FlatTrack()

        def drive(floor):
            car = Car(100, 100, 0)
            car.gear, car.vx = 4, 46
            car.wing = Wing(3, 2, 2)
            car.fit_floor(floor)
            car.step(DT, 1, 0, 0, track)
            return car

        bare, flat, tunnels = drive(None), drive(Floor(1983, False)), drive(Floor(1980, True))
        self.assertEqual((bare.speed, bare.wheels), (flat.speed, flat.wheels))
        self.assertEqual((bare.MASS, bare.YAW_INERTIA), (tunnels.MASS, tunnels.YAW_INERTIA))
        forces = tunnels.floor_reading
        self.assertAlmostEqual((bare.speed - tunnels.speed) * Car.MASS / DT, forces.drag)
        loads = [a.load - b.load for a, b in zip(tunnels.wheels, bare.wheels)]
        self.assertTrue(all(load > 0 for load in loads))
        self.assertAlmostEqual(sum(loads), forces.load)
        self.assertAlmostEqual(sum(loads[:2]), forces.load * Car.REAR / (Car.FRONT + Car.REAR))
        # The raised edge under one pod must break the seal on this tick.
        track.bump_at = lambda x, y: 0.05 if y > 100 else 0
        tunnels.step(DT, 1, 0, 0, track)
        self.assertTrue(tunnels.floor_reading.bottomed)
        self.assertEqual(tunnels.floor_reading.load, 0)


class FloorDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.road = Road(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def test_network_sees_balanced_corner_grip_without_raising_straight_ceiling(self):
        road = self.road
        car = Car(*road.track.spawn)
        driver = Driver(road)

        def demand(limit, floor):
            car.vx, car.vy = limit * cos(car.heading), limit * sin(car.heading)
            car.fit_floor(floor)
            road.limits = [limit] * road.n
            return driver.observe(car, None)[2]

        self.addCleanup(setattr, road, "limits", road.limits)
        tunnels = Floor(1980, True)
        self.assertGreater(demand(35, tunnels), demand(35, None))
        self.assertEqual(demand(48, tunnels), demand(48, None))

    def test_clean_flying_lap_and_flat_bottom_parity(self):
        base = flying_lap(self.road, None)
        ground = flying_lap(self.road, Floor(1980, True))
        self.assertTrue(base.clean and ground.clean)
        self.assertLess(ground.seconds, base.seconds)
        self.assertEqual(flying_lap(self.road, Floor(1983, False)), base)
