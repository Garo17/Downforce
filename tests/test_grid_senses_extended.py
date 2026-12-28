"""Delayed risk, traffic, steering and tyre signals in the DF-89 GRUs."""

import math
import unittest

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import GridRace
from downforce.grid_policy import DECISION_TICKS, DT
from downforce.grid_senses import INPUTS, Field, Sensors
from downforce.track import Track


class ExtendedSensorsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.race = GridRace(cls.track, recurrent=False, observation_ms=100)
        cls.road = cls.race.road
        cls.initial = cls.race.observations

    def setUp(self):
        self.sensors = Sensors(self.road)

    def placed(self, station, speed=0, side=0, drift=0, decel=0):
        j = station % self.road.n
        dx, dy = self.road.tangent[j]
        x, y = self.road.points[j]
        return self.initial[0]._replace(
            progress=j,
            x=x - dy * side,
            y=y + dx * side,
            heading=math.atan2(dy, dx),
            vx=dx * speed - dy * drift,
            vy=dy * speed + dx * drift,
            speed=math.hypot(speed, drift),
            long_g=-decel,
        )

    def view(self, *cars, active=None):
        field = cars + self.initial[len(cars) :]
        if active is None:
            active = tuple(range(len(cars)))
        row = self.sensors.read(field, self.race.pilots, active)[0]
        return dict(zip(INPUTS, row, strict=True))

    def test_two_leaders_across_timing_line_skip_adjacent_and_retired_cars(self):
        cars = (
            self.placed(-5, speed=40),
            self.placed(9, speed=30),
            self.placed(24, speed=22, decel=1.5),
            self.placed(-4, speed=39, side=-3),
        )
        view = self.view(*cars)
        self.assertAlmostEqual(view["time_to_collision"], (14 - 4.1) / 10 / 5)
        self.assertAlmostEqual(view["braking_margin"], (9.9 - 4 - 700 / 32) / 50)
        self.assertEqual(view["front_distance"], 14 / 50)
        self.assertEqual(view["second_distance"], 29 / 50)
        self.assertAlmostEqual(view["second_closing"], 18 / 12)
        self.assertEqual(view["second_deceleration"], 0.75)
        view = self.view(*cars, active=(0, 2, 3))
        self.assertEqual(view["front_distance"], 29 / 50)
        for key in ("second_distance", "second_closing", "second_deceleration"):
            self.assertEqual(view[key], 0)
        view = self.view(*cars, active=(0, 3))
        self.assertEqual(view["time_to_collision"], 1)
        self.assertEqual(view["braking_margin"], 1)

    def test_time_and_braking_margin_are_finite_when_spacing_is_stable(self):
        view = self.view(self.placed(0), self.placed(9))
        self.assertEqual(view["time_to_collision"], 1)
        self.assertAlmostEqual(view["braking_margin"], 4.9 / 50)
        view = self.view(self.placed(0, 70), self.placed(4), self.placed(105))
        self.assertEqual(view["time_to_collision"], 0)
        self.assertEqual(view["braking_margin"], -1)
        self.assertEqual(view["second_distance"], 0)
        view = self.view(self.placed(0, 15), self.placed(20, 30))
        self.assertEqual(view["time_to_collision"], 1)

    def test_each_viewer_uses_one_snapshot_for_both_leaders_and_the_neighbour(self):
        active = (0, 1, 2, 3)
        early = (
            self.placed(0, 50),
            self.placed(10, 30),
            self.placed(20, 20, decel=1.2),
            self.placed(1, 50, side=-3, drift=2),
        )
        late = (
            self.placed(3, 50),
            self.placed(12, 28),
            self.placed(21, 19, decel=1.4),
            self.placed(4, 50, side=-3, drift=-2),
        )
        old, new = (Field(cars, active, self.road.n) for cars in (early, late))
        fields = (old, new, new, new)
        observations = tuple(fields[i].cars[i] for i in active)
        rows = self.sensors.read(observations, self.race.pilots, active, fields=fields)
        first = dict(zip(INPUTS, rows[0], strict=True))
        self.assertAlmostEqual(first["time_to_collision"], (10 - 4.1) / 20 / 5)
        self.assertAlmostEqual(first["second_distance"], 20 / 50)
        self.assertAlmostEqual(first["second_closing"], 30 / 12)
        self.assertAlmostEqual(first["second_deceleration"], 0.6)
        self.assertAlmostEqual(first["left_lateral_closing"], 2 / 4)
        self.assertAlmostEqual(rows[1][INPUTS.index("front_distance")], 9 / 50)

    def test_lateral_closing_signs_and_predicted_body_clearance(self):
        # Both nearby rivals move right but the one on the left closes faster.
        view = self.view(
            self.placed(0, drift=1),
            self.placed(-1, side=-3, drift=3),
            self.placed(1, side=3, drift=2),
        )
        self.assertAlmostEqual(view["left_lateral_closing"], 2 / 4)
        self.assertAlmostEqual(view["right_lateral_closing"], -1 / 4)
        self.assertAlmostEqual(
            view["predicted_left_wall"], view["left_wall"] + (0.4 - 0.88) / 12
        )
        self.assertAlmostEqual(
            view["predicted_right_wall"], view["right_wall"] - (0.4 + 0.88) / 12
        )
        view = self.view(self.placed(0, drift=-1))
        self.assertEqual(view["left_lateral_closing"], 0)
        self.assertEqual(view["right_lateral_closing"], 0)

    def test_steering_and_grip_wait_for_same_delayed_snapshot(self):
        race = GridRace(self.track, recurrent=False, observation_ms=100)
        car = race.cars[0]

        def sample():
            for _ in range(DECISION_TICKS):
                race.step()
            return dict(
                zip(
                    INPUTS,
                    self.sensors.read(race.observations, race.pilots, race.active)[0],
                    strict=True,
                )
            )

        first = sample()
        self.assertEqual(first["steering_rate"], 0)
        car.steering = 0.03
        # Half the combined demand on a lightly loaded wheel, full demand on
        # its more heavily loaded partner. The rear axle is entirely unloaded.
        car._contacts = [
            (0, 1000, 0.3, 0.4, 0, 0, False, False, 0),
            (0, 3000, -0.6, 0.8, 0, 0, False, False, 0),
            *((0, 0, 0, 0, 0, 0, False, False, 0),) * 2,
        ]
        for _ in range(round(0.1 / (DT * DECISION_TICKS))):
            view = sample()
            self.assertEqual(view["steering_rate"], 0)
            self.assertEqual(view["front_grip_reserve"], 1)
            self.assertEqual(view["rear_grip_reserve"], 1)
        view = sample()
        self.assertAlmostEqual(view["steering_rate"], 0.03 * 30 / 2)
        self.assertAlmostEqual(view["front_grip_reserve"], 0.125)
        self.assertEqual(view["rear_grip_reserve"], 0)
        again = self.sensors.read(race.observations, race.pilots, race.active)
        self.assertEqual(again[0][INPUTS.index("steering_rate")], view["steering_rate"])
