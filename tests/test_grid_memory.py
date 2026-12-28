"""Delayed telemetry, independent recurrent state and DF-89 control authority."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import SIZE, GridRace
from downforce.grid_memory import HIDDEN, NUMBERS, WINDOW, Intent, Memory, load_base
from downforce.grid_policy import DECISION_TICKS
from downforce.grid_senses import INPUTS
from downforce.neural import DT
from downforce.track import Track


class GridMemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def test_every_driver_has_individually_trained_gates_and_readout(self):
        m = Memory()
        self.assertEqual((len(INPUTS), HIDDEN, len(Intent._fields)), (88, 128, 16))
        self.assertEqual(m.state.shape, (SIZE, 128))
        self.assertEqual(len(set(INPUTS)), len(INPUTS))
        self.assertEqual(WINDOW * DECISION_TICKS * DT, 2)
        self.assertEqual(m.params["wi"].shape, (SIZE, 3 * HIDDEN, len(INPUTS)))
        self.assertEqual(m.params["out"].shape, (SIZE, len(Intent._fields), HIDDEN))
        self.assertTrue(np.any(m.params["wi"][:, :, 76:] != 0, axis=1).all())
        self.assertTrue(np.any(m.params["out"][:, 11:] != 0, axis=2).all())
        for name in ("wi", "wh", "out"):
            values = m.params[name]
            self.assertFalse(values.flags.writeable)
            self.assertEqual(len({w.tobytes() for w in values}), SIZE)

    def test_new_units_remember_telemetry_and_contribute_to_each_drivers_plan(self):
        m = Memory()
        rows = np.tile(m.params["mean"], (SIZE, 1))
        rows[:, INPUTS.index("speed")] = 0.75
        m.step(rows, range(SIZE))
        half = HIDDEN // 2
        extra = m.state[:, half:]
        self.assertTrue(np.all(np.any(extra != 0, axis=1)))
        self.assertTrue(np.all(np.any(m.params["out"][:, :, half:] != 0, axis=1)))
        without = Memory()
        without.state[:, :half] = m.state[:, :half]
        actual = np.asarray(m.step(rows, range(SIZE)))
        reset = np.asarray(without.step(rows, range(SIZE)))
        self.assertTrue(np.all(np.max(np.abs(actual - reset), axis=1) > 1e-6))

    def test_expanded_network_rejects_missing_or_unrecognised_channels(self):
        m = Memory()
        for width in (76, len(INPUTS) + 1):
            with self.assertRaisesRegex(ValueError, "telemetry shape"):
                m.step(np.zeros((SIZE, width)), range(SIZE))

    def test_old_checkpoint_uses_its_own_gate_width(self):
        # A 64-unit teacher still needs to run alongside a 128-unit student.
        path = Path(self.enterContext(TemporaryDirectory())) / "teacher.npz"
        hidden = 64
        biases = np.zeros((SIZE, 3 * hidden), dtype="f")
        biases[:, -1] = 1
        np.savez(
            path,
            numbers=NUMBERS,
            inputs=INPUTS,
            outputs=Intent._fields,
            window=WINDOW,
            mean=np.zeros(len(INPUTS)),
            scale=np.ones(len(INPUTS)),
            wi=np.zeros((SIZE, 3 * hidden, len(INPUTS)), dtype="f"),
            wh=np.zeros((SIZE, 3 * hidden, hidden), dtype="f"),
            bi=biases,
            bh=np.zeros_like(biases),
            out=np.zeros((SIZE, len(Intent._fields), hidden)),
            bias=np.zeros((SIZE, len(Intent._fields))),
        )
        teacher = Memory(params=load_base(path))
        teacher.step(np.zeros((SIZE, len(INPUTS))), range(SIZE))
        self.assertEqual(teacher.state.shape, (SIZE, hidden))
        np.testing.assert_allclose(teacher.state[:, -1], 0.5 * np.tanh(1))
        self.assertFalse(teacher.state[:, :-1].any())

    def test_only_the_driver_who_saw_the_slide_remembers_it(self):
        a, b = Memory(), Memory()
        active = tuple(range(SIZE))
        rows = np.tile(a.params["mean"], (SIZE, 1))
        altered = rows.copy()
        altered[0, INPUTS.index("side_speed")] = 1
        for _ in range(8):
            a.step(altered, active)
            b.step(rows, active)
        left, right = a.step(rows, active), b.step(rows, active)
        self.assertNotEqual(left[0].steering, right[0].steering)
        self.assertEqual(left[1:], right[1:])
        np.testing.assert_array_equal(a.state[1:], b.state[1:])
        self.assertTrue(np.isfinite(left).all())
        a.step(rows, active[1:])
        self.assertFalse(a.state[0].any())
        self.assertFalse(Memory().state.any())

    def test_telemetry_waits_for_driver_delay_and_memory_advances_at_30hz(self):
        race = GridRace(self.track)
        delay = race.pilots[0].delay_ticks
        # Inject telemetry on the first physics tick that this driver sees
        # after the stationary grid, even if it falls between decisions.
        first_seen = (delay // DECISION_TICKS + 1) * DECISION_TICKS
        car = race.cars[0]
        with patch.object(race.memory, "step", wraps=race.memory.step) as step:
            race.step()
            first = step.call_args.args[0][0]
            self.assertEqual(len(first), len(INPUTS))
            previous = race.memory.state.copy()
            while race.ticks < first_seen - delay:
                race.step()
            np.testing.assert_array_equal(race.memory.state, previous)
            car._lat_g = 1.62
            car._spin = 0.75
            car._contacts[0] = (5, 2050, -1.1, 0.7, 0, 0.024, False, False, 0)
            while race.ticks < first_seen:
                race.step()
            self.assertEqual(step.call_count, first_seen // DECISION_TICKS)
            self.assertEqual(first[:44], step.call_args.args[0][0][:44])
            race.step()
            observed = dict(zip(INPUTS, step.call_args.args[0][0], strict=True))
            self.assertEqual(observed["lat_g"], 0.81)
            self.assertEqual(observed["wheelspin"], 0.75)
            self.assertEqual(observed["fl_load"], 2050 / 3000)
            self.assertEqual(observed["fl_lateral"], -1.1)
            self.assertEqual(observed["fl_longitudinal"], 0.7)
            self.assertGreater(observed["left_wall"], 0)
            self.assertGreater(observed["right_wall"], 0)

    def test_traffic_slots_wrap_the_line_and_exclude_retirements(self):
        race = GridRace(self.track)
        cars = list(race.observations)
        dx, dy = race.road.tangent[0]
        x, y = race.road.points[0]
        for i, (gap, side) in enumerate(((0, 0), (12, 0), (-9, 0), (0, -3), (0, 3))):
            cars[i] = cars[i]._replace(
                progress=gap % race.distance,
                x=x + dx * gap - dy * side,
                y=y + dy * gap + dx * side,
            )
        for active in (tuple(range(5)), tuple(range(4))):
            rows = race.sensors.read(cars, race.pilots, active)
            view = dict(zip(INPUTS, rows[0], strict=True))
            self.assertEqual(view["front_distance"], 12 / 50)
            self.assertEqual(view["rear_distance"], -9 / 50)
            self.assertAlmostEqual(view["left_across"], -0.5)
            self.assertAlmostEqual(view["right_across"], 0.5 if 4 in active else 0)

    def test_gru_influences_real_commands_and_obeys_a_red_flag(self):
        race = GridRace(self.track)
        reference = GridRace(self.track, recurrent=False)
        self.assertIsNone(reference.memory)
        for _ in range(120):
            race.step()
            reference.step()
        i = race.order[0]
        pilot = race.pilots[i]
        self.assertIsInstance(pilot.intent, Intent)
        self.assertNotEqual(pilot.command, reference.pilots[i].command)
        self.assertNotEqual(race.cars[i].speed, reference.cars[i].speed)
        pilot.limit = 0
        race.step()
        self.assertEqual(pilot.command[0], 0)
        self.assertGreaterEqual(pilot.command[1], 0.38)
