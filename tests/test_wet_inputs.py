"""Read-only rainfall and four contact-patch depths for race audio."""

import unittest
from math import pi
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace
from unittest.mock import Mock, call

import numpy as np

from downforce.acoustics import Listener
from downforce.damage import Health
from downforce.pit_wall import CAMERAS, PitWall
from downforce.vehicle import Car
from downforce.weather import Forecast, Weather
from downforce.weekend import Weekend
from downforce.wheel_data import conditions


class WetInputs(unittest.TestCase):
    def test_pit_wall_can_reach_the_visor_microphone_after_trackside(self):
        self.assertEqual(tuple(CAMERAS), (0, 1, 2, 4, 3, 5))
        self.assertEqual(CAMERAS[3], "COCKPIT")
        self.assertEqual(CAMERAS[5], "HELICOPTER")

    def test_four_wheels_can_straddle_a_dry_line_in_either_direction(self):
        track = SimpleNamespace(
            route=[(10, 12), (12, 12), (14, 12)],
            cells=np.ones((60, 60), np.uint8),
            layers={},
        )
        weather = Weather(track, Forecast("rain", 1967, 3, 60))
        # The centre cell is dry, with four different water depths around it.
        weather.grid.fill(0)
        weather.grid[7:9, 9] = (0.125, 0.25)
        weather.grid[7:9, 7] = (0.5, 0.875)
        before = weather.grid.copy()
        car = Car(12.75, 12, 0)
        run = SimpleNamespace(cars=[car], weather=weather)
        first = conditions(run, [0])[car]
        self.assertEqual(first.water, 0)
        self.assertEqual(first.patches, (0.125, 0.25, 0.5, 0.875))
        car.heading = pi
        self.assertEqual(conditions(run, [0])[car].patches, first.patches[::-1])
        np.testing.assert_array_equal(weather.grid, before)
        self.assertEqual(weather.elapsed, 0)
        weather.grid.fill(0)
        self.assertEqual(conditions(run, [0])[car].patches, (0,) * 4)
        self.assertEqual(
            ForkingPickler.loads(ForkingPickler.dumps(first)).patches,
            (0.125, 0.25, 0.5, 0.875),
        )

    def test_lateral_water_follows_heading(self):
        car = Car(10, 10, pi / 2)
        weather = SimpleNamespace(enabled=True, water_at=lambda x, y: float(x > 10))
        sample = conditions(SimpleNamespace(cars=[car], weather=weather), [0])[car]
        self.assertEqual(sample.patches, (1, 0, 1, 0))
        self.assertEqual((sample.rain, sample.plume, sample.plume_side), (0, 0, 0))

    def test_no_patch_queries_on_a_dry_circuit(self):
        weather = Weather(
            SimpleNamespace(route=[(10, 12)]), Forecast("dry", 1967, 3, 60)
        )
        weather.water_at = Mock(wraps=weather.water_at)
        car = Car(10, 12, 0)
        sample = conditions(SimpleNamespace(cars=[car], weather=weather), [0])[car]
        self.assertEqual(sample.patches, ())
        self.assertEqual((sample.rain, sample.water), (0, 0))
        weather.water_at.assert_called_once_with(10, 12)

    def test_trackside_rain_stays_at_the_listener_in_every_session(self):
        cars = [Car(2, 3, 0), Car(7, 6, pi)]
        weather = SimpleNamespace(
            enabled=True,
            forecast=SimpleNamespace(bearing=0.0),
            rain_at=Mock(side_effect=lambda x, y: x / 10),
            water_at=lambda x, y: y / 10,
        )
        session = SimpleNamespace(
            cars=cars,
            weather=weather,
            pack=SimpleNamespace(drivers=[Mock(gas=0.6)] * 2),
            race=SimpleNamespace(active=(0, 1)),
            countdown=0,
            pits=SimpleNamespace(visits=[None, None]),
            health=[Health(), Health()],
            human=None,
            active=(0, 1),
        )
        desk = SimpleNamespace(
            focus=0,
            paused=False,
            menu=False,
            rate=1,
            accum=0,
            gp=session,
            track=Mock(),
            overview=False,
            classic=False,
            render3d=True,
            cam=SimpleNamespace(
                angle=0, overview=False, tv_mic=Listener("trackside", (9, 2, 5))
            ),
        )
        desk.weekend = Weekend(desk)
        desk.weekend.run = session
        motor = Mock()
        for phase, qualifying in (("live", False), ("timed", False), ("timed", True)):
            desk.phase, desk.weekend.is_q = phase, qualifying
            for mode in (4, 3, 1, 2):
                with self.subTest(phase=phase, qualifying=qualifying, mode=mode):
                    weather.rain_at.reset_mock()
                    desk.view_mode = mode
                    PitWall.update(desk, 0, motor, False)
                    args = motor.update.call_args.kwargs
                    if mode == 3:
                        self.assertEqual(args["listener"].mode, "cockpit")
                    self.assertEqual(args["rain"], 0.9 if mode == 4 else 0.2)
                    self.assertEqual(args["water"], 0.3)
                    samples = args["conditions"]
                    self.assertEqual([samples[c].rain for c in cars], [0.2, 0.7])
                    self.assertEqual([samples[c].water for c in cars], [0.3, 0.6])
                    queries = [call(2, 3), call(7, 6)]
                    if mode == 4:
                        queries.append(call(9, 2))
                    self.assertCountEqual(weather.rain_at.call_args_list, queries)
