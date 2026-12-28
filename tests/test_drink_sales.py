"""Check the whole path from a stocked tray to an empty-handed visitor."""

import math
import unittest
from types import SimpleNamespace

import numpy as np

from downforce import drink_handover, drink_stops
from downforce.adelaide import CIRCUIT
from downforce.pedestrians import Pedestrians, sample, transaction
from downforce.staff_attention import StaffAttention
from downforce.terrain import Terrain
from downforce.track import Track


class DrinkSalesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Track(CIRCUIT)
        cls.terrain = Terrain(track)
        mesh = SimpleNamespace(render=lambda: None)
        cls.crowd = Pedestrians(
            SimpleNamespace(_mesh=lambda data: (mesh, mesh)), track, cls.terrain
        )
        cls.pairs = [
            (w, cls.crowd.walkers[cls.crowd.index[w.partner]])
            for w in cls.crowd.walkers
            if w.sales and w.role == "vendor"
        ]

    def test_independent_sales_and_private_replay_clocks(self):
        self.assertGreater(len(self.pairs), 15)
        self.assertTrue(any(v.trackside for v, _ in self.pairs))
        self.assertTrue(any(v.key.startswith("booth/") for v, _ in self.pairs))
        self.assertTrue(any(v.key.startswith("fair/") for v, _ in self.pairs))
        self.assertEqual(len({b.key for _, b in self.pairs}), len(self.pairs))
        lengths, phases = set(), set()
        for v, b in self.pairs:
            self.assertEqual((b.role, b.partner), ("customer", v.key))
            self.assertEqual((b.sales, b.phase), (v.sales, v.phase))
            phases.add(round(v.phase, 2))
            for s in v.sales:
                lengths.add(round(s.beats[-1] - s.beats[0], 2))
                self.assertLess(s.beats[-1], min(s.discard, s.refill))
                self.assertLess(s.discard + drink_stops.DISCARD, s.end)
                self.assertLess(s.refill + drink_stops.REFILL, s.end)
        self.assertEqual(len(phases), len(self.pairs))
        self.assertGreater(len(lengths), 20)
        for now in range(300):
            active = sum(
                s.beats[0] <= t <= s.beats[-1]
                for s, t in (transaction(v, now) for v, _ in self.pairs)
            )
            self.assertLess(active, len(self.pairs) / 2)

    def test_both_people_stop_face_each_other_and_drink_only_after_purchase(self):
        for v, b in self.pairs:
            for s in v.sales:
                for clock in s.beats:
                    p = sample(v, clock - v.phase)
                    q = sample(b, clock - b.phase)
                    for step in (p, q):
                        self.assertEqual(
                            (step.motion, step.pivot, step.sip), (0, None, 0)
                        )
                    self.assertAlmostEqual(math.cos(p.angle - q.angle), -1)
                    self.assertAlmostEqual(
                        q.x - p.x,
                        -math.sin(p.angle) * drink_handover.DISTANCE,
                        places=4,
                    )
                    self.assertAlmostEqual(
                        q.y - p.y, math.cos(p.angle) * drink_handover.DISTANCE, places=4
                    )
                for w, start, duration in (
                    (v, s.refill, drink_stops.REFILL),
                    (b, s.discard, drink_stops.DISCARD),
                ):
                    for t in (start, start + duration):
                        step = sample(w, t - w.phase)
                        self.assertEqual((step.x, step.y), (w.legs[0].x, w.legs[0].y))
                        self.assertIsNone(step.pivot)
                self.assertTrue(
                    any(
                        l.sip is not None
                        and s.beats[-1] < l.start + l.duration + l.sip < s.discard
                        for l in b.legs
                    )
                )

    def snapshot(self, v, b, time, layer=0):
        # Interpolated camera timestamps may be NumPy doubles. The shader
        # always expects a single-precision 4x4 matrix.
        t = np.float64(time - v.phase)
        p = sample(v, t)
        camera = np.eye(4) * 0.5
        camera[3, 3] = 1
        camera[:3, 3] = -0.5 * np.array([p.x, p.y, self.terrain.sample(p.x, p.y) + 1])
        planes = np.vstack((camera[3] + camera[:3], camera[3] - camera[:3]))
        self.crowd.draw(
            SimpleNamespace(write=lambda data: self.assertEqual(len(data), 64)),
            camera,
            planes,
            layer,
            StaffAttention(t, ()),
        )
        return tuple(self.crowd.transforms[self.crowd.index[w.key]] for w in (v, b))

    def test_one_continuous_cup_and_one_note_with_seeking_and_shadows(self):
        for v, b in self.pairs[::5]:
            s = v.sales[0]
            cup = self.crowd.kits[b.variant, "customer"][-1]
            positions = []
            for t in (
                s.beats[0] - 1,
                s.beats[2],
                s.beats[4],
                s.beats[5] - 0.0001,
                s.beats[5] + 0.0001,
                s.beats[6] + 1,
            ):
                staff, fan = self.snapshot(v, b, t)
                drinks = [pose for mesh, pose in staff + fan if mesh is cup]
                self.assertEqual(len(drinks), 1)
                self.assertEqual(any(m is cup for m, _ in fan), t > s.beats[5])
                self.assertEqual(
                    sum(m is self.crowd.cash for m, _ in staff + fan),
                    int(t == s.beats[2]),
                )
                positions.append(np.frombuffer(drinks[0], "f4").reshape(4, 4).T[:3, 3])
            np.testing.assert_allclose(positions[3], positions[4], atol=0.0003)
            shadow = self.snapshot(v, b, s.beats[2], 1)
            self.snapshot(v, b, s.beats[5])
            self.assertEqual(self.snapshot(v, b, s.beats[2]), shadow)

    def test_restock_and_disposal_return_to_walking_grips(self):
        for v, b in self.pairs[::6]:
            for time in (0, 0.5, 0.99, 1, 1.3, 2, 2.9, drink_stops.REFILL):
                vendor, cup = drink_stops.refill(v.variant, b.variant, time, 0)
                self.assertEqual(cup is None, time < 1)
                if time >= 2:
                    np.testing.assert_allclose(
                        cup, vendor["tray"] @ self.crowd.slot, atol=1e-6
                    )
            heights = []
            for time in (0.92, 0.95, 1.02, 1.1, 1.19):
                _, cup = drink_stops.discard(b.variant, time, 0)
                heights.append(cup[2, 3])
            self.assertTrue(np.all(np.diff(heights) < 0))
            self.assertIsNone(drink_stops.discard(b.variant, drink_stops.DISCARD, 0)[1])
