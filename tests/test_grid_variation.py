"""Live DF-89 input variation at the boundaries of the trained policies."""

import math
import unittest
from unittest.mock import patch

import numpy as np

from downforce import grid_pedals, grid_racecraft, neural
from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import GridRace
from downforce.grid_policy import DECISION_TICKS
from downforce.grid_senses import INPUTS
from downforce.track import Track


class GridVariationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def assertVaried(self, clean, live):
        clean, live = np.atleast_2d(clean, live)
        np.testing.assert_allclose(live, clean, rtol=0.05, atol=0)
        self.assertTrue(np.all(np.any(live != clean, axis=0)))

    def test_reaction_delays_follow_the_race_seed_and_stay_fixed(self):
        def delays(race):
            return tuple(p.delay_ticks for p in race.pilots)

        race = GridRace(self.track, variation_seed=1989)
        initial = delays(race)
        self.assertGreater(len(set(initial)), 1)
        self.assertEqual(initial, delays(GridRace(self.track, variation_seed=1989)))
        self.assertNotEqual(initial, delays(GridRace(self.track, variation_seed=1995)))
        race.retire(1, "Accident")
        for _ in range(48):
            race.step()
        self.assertEqual(delays(race), initial)

    def test_memory_keeps_categories_empty_slots_and_retirements(self):
        def read(seed):
            race = GridRace(self.track, variation_seed=seed)
            race.retire(1, "Accident")
            race.pilots[0].lane = 1
            car = race.cars[0]
            car._lat_g = -0.8
            car._contacts = [(5, 2050, -1.1, 0.7, 0, 0.024, True, False, 0)] * 4
            with patch.object(race.memory, "step", wraps=race.memory.step) as memory:
                race.step()
            self.assertFalse(race.memory.state[1].any())
            return np.asarray(memory.call_args.args[0])

        clean, live = read(None), read(1989)
        np.testing.assert_array_equal(read(1989), live)
        np.testing.assert_array_equal(live[1], 0)
        np.testing.assert_array_equal(live[clean == 0], 0)
        for name in ("gear", "top_gear", "lane", "fl_offroad"):
            i = INPUTS.index(name)
            np.testing.assert_array_equal(live[:, i], clean[:, i])
        cols = [
            INPUTS.index(k) for k in ("lat_g", "fl_load", "left_wall", "front_distance")
        ]
        self.assertVaried(clean[:, cols], live[:, cols])

    def test_pedals_wheel_and_commands_before_actuator_lag(self):
        def decision(seed):
            race = GridRace(self.track, recurrent=False, variation_seed=seed)
            pilot, car = race.pilots[0], race.cars[0]
            car.vx, car.vy = 18 * math.cos(car.heading), 18 * math.sin(car.heading)
            car.yaw_rate, pilot.check = 0.25, 0.4
            observation = race.observations[0]
            with (
                patch.object(
                    grid_pedals, "predict", return_value=(0.6, 0.2, 0)
                ) as pedals,
                patch.object(neural, "predict", return_value=(0, 0, -0.5)) as wheel,
            ):
                for _ in range(DECISION_TICKS):
                    pilot.controls(car, observation)
                self.assertEqual((pedals.call_count, wheel.call_count), (1, 1))
                result = pedals.call_args.args, wheel.call_args.args[0], pilot.command
                pilot.limit = 0
                pilot.controls(car, observation._replace(speed=0.0))
                self.assertEqual(pilot.command[0], 0)
                self.assertEqual(pilot.command[1], 0.38)
                return result

        pedals, wheel, command = decision(None)
        inputs, steering, varied = decision(1989)
        for i in (2, 4, 5, 9):  # Gear, attack, low-gear style and reaction clock.
            self.assertEqual(pedals[i], inputs[i])
        self.assertEqual(wheel[3], steering[3])
        self.assertVaried(pedals[:2], inputs[:2])
        self.assertVaried(wheel[4:], steering[4:])
        self.assertEqual(command, (0.6, 0.2, -0.5))
        self.assertVaried(command, varied)

    def test_racecraft_sees_relative_errors_without_moving_the_track(self):
        def pairs(seed):
            race = GridRace(self.track, recurrent=False, variation_seed=seed)
            a, b = race.order[:2]
            car = race.cars[b]
            car.vx, car.vy = 3 * math.cos(car.heading), 3 * math.sin(car.heading)
            race.duels[b] = a
            race.pilots[b].mode = 1
            with (
                patch.object(
                    grid_racecraft, "challenges", wraps=grid_racecraft.challenges
                ) as challenges,
                patch.object(grid_racecraft, "hold", return_value=(True, 0, 0)) as hold,
            ):
                race._traffic()
            return np.asarray(challenges.call_args.args[0]), hold.call_args.args

        clean, held = pairs(None)
        live, varied = pairs(1989)
        np.testing.assert_array_equal(live[:, [0, 4]], clean[:, [0, 4]])
        self.assertVaried(clean[:, 1:4], live[:, 1:4])
        self.assertEqual(held[::2], varied[::2])
        self.assertVaried(held[1], varied[1])
