"""Independent DF-89 policy updates, matched starts and safe readout loading."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from downforce import grid_memory
from downforce.adelaide_1989 import Car1989
from downforce.adelaide_grid import DT, ENTRIES, SIZE, GridRace
from downforce.grid_memory import Memory, reinforced_weights, weights
from tools.evaluate_grid_rl import grids, scaled, selected_policy
from tools.report_grid_rl import driver_totals, export
from tools.train_grid_rl import SHAPE, circuit, lineup, noise, policy, reward, update


class TrainingTests(unittest.TestCase):
    def test_grid_doubles_rack_speed_in_both_directions_without_extra_lock(self):
        track = circuit()
        normal = GridRace(track, steering_rate=1.0).cars[0]
        fast = GridRace(track).cars[0]
        self.assertEqual(Car1989(0, 0, 0).steering_rate_scale, 1.0)
        for start, demand, rate in (
            (0, 1, 3.1),
            (0, -1, -3.1),
            (0.5, 0, -5),
            (-0.5, 1, 5),
        ):
            for car, scale in ((normal, 1), (fast, 2)):
                car._steer_input = start
                car.step(DT, 0, 0, demand, track)
                self.assertAlmostEqual(car._steer_input, start + scale * rate * DT)
        for car in (normal, fast):
            car._steer_input = 0.999
            car.step(DT, 0, 0, 1, track)
            self.assertEqual(car._steer_input, 1)
        self.assertAlmostEqual(fast.steering, normal.steering)

    def test_grid_shuffle_keeps_driver_and_chassis_together(self):
        order = lineup(198912)
        self.assertEqual(order, lineup(198912))
        self.assertNotEqual(order, ENTRIES)
        with self.assertRaises(ValueError):
            GridRace(circuit(), entries=order[:-1] + (order[0],))
        normal = GridRace(circuit())
        shuffled = GridRace(circuit(), entries=order)
        self.assertEqual(
            [p.delay_ticks for p in shuffled.pilots],
            [p.delay_ticks for p in normal.pilots],
        )
        self.assertEqual(tuple(i + 7 for i in shuffled.order), order)
        for i in range(SIZE):
            self.assertIs(shuffled.pilots[i].net, normal.pilots[i].net)
            self.assertEqual(shuffled.cars[i].engine_spec, normal.cars[i].engine_spec)
            self.assertEqual(
                shuffled.progress[i], normal.progress[normal.order[order.index(i + 7)]]
            )

    def test_training_validation_and_test_orders_are_distinct(self):
        orders = [lineup(s) for s in range(198912, 198937)]
        for split in ("validation", "test"):
            orders.extend(order for _, order, _ in grids(split))
        self.assertEqual(len(set(orders)), len(orders))

    def test_smaller_update_applies_to_the_driver_across_all_starting_orders(self):
        theta = noise(89)
        original = scaled(theta, 2.0)
        _, candidate = selected_policy(theta, {"scale": 2.0, "reduced": [9]})
        for number in ENTRIES:
            i = number - 7
            factor = 0.25 if number == 9 else 1
            np.testing.assert_array_equal(candidate[i], factor * original[i])

    def test_individual_rewards_push_in_opposite_directions(self):
        seed = 23
        pos = {"drivers": [{"reward": v} for v in [1, -1] + [0] * (SIZE - 2)]}
        neg = {"drivers": [{"reward": 0} for _ in range(SIZE)]}
        theta = update(np.zeros(SHAPE, "f"), [(seed, pos, neg)], 0.5)
        self.assertTrue((theta[0] * noise(seed)[0] > 0).all())
        self.assertTrue((theta[1] * noise(seed)[1] < 0).all())
        self.assertFalse(theta[2:].any())
        changed = policy(weights(), theta)
        for key in ("bias", "out"):
            np.testing.assert_array_equal(weights()[key][2:], changed[key][2:])
            self.assertFalse(np.array_equal(weights()[key][0], changed[key][0]))
        self.assertIs(changed["wh"], weights()["wh"])

    def test_clean_fast_pass_beats_contact_or_a_dnf(self):
        row = {
            "time": 190,
            "laps": 2,
            "passes": 0,
            "lost": 0,
            "defences": 0,
            "crash": 0,
            "contacts": 0,
            "walls": 0,
            "slide_s": 0,
            "slides": 0,
            "caught": 0,
        }
        clean = reward(row, 2)
        for change in ({"time": 189}, {"passes": 1}, {"defences": 1}):
            self.assertGreater(reward(row | change, 2), clean)
        for change in (
            {"lost": 1},
            {"passes": 1, "contacts": 1},
            {"walls": 1},
            {"laps": 1, "crash": 1},
        ):
            self.assertLess(reward(row | change, 2), clean)
        slide = row | {"slide_s": 0.5, "slides": 1}
        recovered = reward(slide | {"caught": 1}, 2)
        self.assertLess(recovered, clean)
        self.assertGreater(recovered, reward(slide, 2))

    def test_export_round_trip_and_stale_readout(self):
        self.addCleanup(reinforced_weights.cache_clear)
        theta = noise(3)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "readout.npz"
            export(path, theta, [100] * SIZE)
            with patch.object(grid_memory, "REINFORCED", path):
                reinforced_weights.cache_clear()
                m = Memory(reinforced=True)
                self.assertTrue(m.reinforced)
                self.assertFalse(Memory(reinforced=False).reinforced)
                expected = policy(weights(), theta)
                for name in ("out", "bias"):
                    np.testing.assert_array_equal(m.params[name], expected[name])
                    self.assertFalse(m.params[name].flags.writeable)
                np.savez(path, base="stale")
                reinforced_weights.cache_clear()
                with self.assertWarns(UserWarning):
                    self.assertIs(reinforced_weights(), weights())

    def test_report_flags_only_the_driver_over_limit(self):
        rows = [
            dict.fromkeys(
                (
                    "crash",
                    "dnf",
                    "decisions",
                    "passes",
                    "lost",
                    "defences",
                    "contacts",
                    "walls",
                    "slides",
                    "caught",
                    "time",
                    "reward",
                ),
                0,
            )
            | {"laps": 2, "starts": 2}
            for _ in range(SIZE)
        ]
        races = [{"drivers": rows}] * 49 + [
            {"drivers": [rows[0] | {"laps": 1, "dnf": 1, "crash": 1}, *rows[1:]]}
        ]
        records = driver_totals(races)
        self.assertEqual([r["Car"] for r in records if r["Over limit"]], [7])
        self.assertEqual(records[0]["Laps started"], 100)
        self.assertEqual(records[0]["Laps completed"], 99)
