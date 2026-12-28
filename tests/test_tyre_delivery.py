"""Follow each spare through a delivery, the empty return and collection."""

import unittest
from types import SimpleNamespace

import numpy as np

from downforce import garage_activity as activity
from downforce import garage_mesh, tyre_delivery
from downforce.car_1989_mesh import NAVY
from downforce.scene3d import rotation
from downforce.staff_attention import StaffAttention

_SLOPE = SimpleNamespace(sample=lambda x, y: 0.016 * x - 0.013 * y)


def _time(duty, trip, beat):
    w = duty.walker
    return w.legs[trip * 2].start - w.phase + duty.transfers[trip].beats[beat]


def _frame(duty, now):
    terrain = None if duty.walker.key.startswith("box/") else _SLOPE
    parts = activity._parts(duty, now, StaffAttention(now, ()), rotation(), terrain)
    return {p.name.rsplit("/", 1)[-1]: p.model for p in parts}


def _local(frame, name):
    cart = frame["trolley"]
    return cart[:3, :3].T @ (frame[name][:3, 3] - cart[:3, 3])


class TyreDeliveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        duties = (*activity._apron(), *activity._service(NAVY))
        cls.pairs = [(d, duties[i + 1]) for i, d in enumerate(duties) if d.transfers]

    def test_staggered_visits_wait_for_the_engineer_and_a_parked_cart(self):
        starts = set()
        for duty, engineer in self.pairs:
            w = duty.walker
            starts.add(round(_time(duty, 0, 9) % w.ends[-1]))
            durations = set()
            for i, transfer in enumerate(duty.transfers):
                self.assertEqual(transfer.collect, bool(i % 2))
                out, back = w.legs[2 * i : 2 * i + 2]
                start, end = _time(duty, i, 0), _time(duty, i, -1)
                durations.add(round(end - start, 2))
                self.assertGreater(start, out.start + out.duration - w.phase)
                self.assertLess(end, back.start - w.phase)
                other = engineer.walker
                if transfer.collect:
                    self.assertLess(end, other.legs[2 * i].start - other.phase)
                else:
                    away = other.legs[2 * i + 1]
                    self.assertGreater(start, away.start + away.duration - other.phase)
            self.assertGreater(len(durations), 3)
        self.assertGreaterEqual(len(starts), 4)

    def test_one_at_a_time_top_first_in_both_directions(self):
        for duty, _ in self.pairs:
            for i, transfer in enumerate(duty.transfers):
                start, first, between, second, end = (
                    _frame(duty, _time(duty, i, k)) for k in (8, 10, 13, 16, 19)
                )
                deck, ground = (end, start) if transfer.collect else (start, end)
                for name, z in garage_mesh.LOAD.items():
                    np.testing.assert_allclose(
                        _local(deck, name), (0, garage_mesh.LOAD_Y, z), atol=3e-5
                    )
                    height = 0.15 if name == "front_slick" else 0.50
                    np.testing.assert_allclose(
                        _local(ground, name),
                        (0, tyre_delivery.STACK_Y, height),
                        atol=3e-5,
                    )
                    np.testing.assert_allclose(
                        between[name],
                        (deck if name == "rear_slick" else ground)[name],
                        atol=3e-5,
                    )
                top, bottom = (
                    ("rear_slick", "front_slick")
                    if transfer.collect
                    else ("front_slick", "rear_slick")
                )
                for frame, held, stationary in (
                    (first, top, bottom),
                    (second, bottom, top),
                ):
                    np.testing.assert_allclose(
                        frame[stationary], between[stationary], atol=3e-5
                    )
                    self.assertAlmostEqual(_local(frame, held)[2], 1.0, places=4)
                    self.assertAlmostEqual(
                        _local(frame, "left_hand")[1],
                        _local(frame, "right_hand")[1],
                        places=4,
                    )
                    self.assertGreater(_local(frame, "left_hand")[2], 1.0)

    def test_pile_stays_behind_until_the_same_trolley_returns_even_when_seeking(self):
        for duty, _ in self.pairs:
            w = duty.walker
            for i in range(0, len(duty.transfers), 2):
                parked = _frame(duty, _time(duty, i, 20))
                later = _frame(duty, _time(duty, i + 1, 8))
                away = _frame(duty, w.legs[2 * i + 2].start - w.phase - 1)
                self.assertGreater(
                    abs(away["trolley"][0, 3] - parked["trolley"][0, 3]), 1.3
                )
                for name in garage_mesh.LOAD:
                    np.testing.assert_allclose(away[name], parked[name], atol=3e-5)
                    np.testing.assert_allclose(later[name], parked[name], atol=3e-5)
                x, y, z = away["front_slick"][:3, 3]
                floor = 0 if w.key.startswith("box/") else _SLOPE.sample(x, y)
                self.assertAlmostEqual(z - floor, 0.15, places=3)

    def test_no_jumps_at_pickup_release_or_walk_transitions(self):
        for duty, _ in (self.pairs[0], self.pairs[-1]):
            for i in (0, 1):
                for beat in range(len(duty.transfers[i].beats)):
                    now = _time(duty, i, beat)
                    before, after = (_frame(duty, now + dt) for dt in (-1e-5, 1e-5))
                    for name in before:
                        np.testing.assert_allclose(
                            before[name][:3, 3],
                            after[name][:3, 3],
                            atol=0.0003,
                            err_msg=f"{name} at {beat}",
                        )
