"""Station-based escort, steering and light-bar replay on the Adelaide grid."""

import unittest
from types import SimpleNamespace

import numpy as np

from downforce import safety_mesh as mesh
from downforce.adelaide import CIRCUIT, cross_sections, wall_distances
from downforce.race_control import LAP, Neutral
from downforce.safety_car import SafetyCar, car_transform
from downforce.terrain import Terrain
from downforce.track import Track


class SafetyCarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Track(CIRCUIT)
        cls.road, cls.normal, _ = cross_sections(track)
        cls.terrain = Terrain(track)
        cls.right = wall_distances(track)[1]
        cls.car = SafetyCar(SimpleNamespace(_mesh=lambda a: (a, a)), track, cls.terrain)

    def transform(self, neutral):
        return car_transform(neutral, self.road, self.normal, self.terrain)

    def test_waiting_for_release_and_light_bar(self):
        off = self.car.frame(None, 0)
        self.assertIs(self.car.frame(None, 7), off)
        self.assertEqual(len(off), 5)
        np.testing.assert_allclose(
            off[0][1][:2, 3], self.road[40] + 11 * self.normal[40], atol=1e-4
        )
        announced = Neutral("safety", (), None, True)
        flashing = self.car.frame(announced, 11.0)
        later = self.car.frame(announced, 11.08)
        self.assertEqual(len(flashing), 9)
        for ((m, shadow), a), ((n, _), b) in zip(flashing, later, strict=True):
            self.assertIs(m, n)
            if shadow is None:
                self.assertFalse(np.allclose(a, b))
                np.testing.assert_array_equal(a[:3, 3], b[:3, 3])
            else:
                np.testing.assert_array_equal(a, b)
        self.assertEqual(sum(pair[1] is None for pair, _ in flashing), 4)
        for ((_, _), a), ((_, _), b) in zip(off, flashing[:5], strict=True):
            np.testing.assert_array_equal(a, b)

    def test_pit_release_return_clear_the_divider_and_perimeter(self):
        # Project the front and rear corners back onto the surveyed straight.
        for start, end, phase in ((40, 151, "safety"), (-294, 41, "in")):
            offsets = []
            for s in range(start, end):
                n = Neutral(phase, (), s if phase == "safety" else s + LAP, phase == "safety")
                m = self.transform(n)
                offsets.append((m[:2, 3] - self.road[s]) @ self.normal[s])
                for x in (-2.29, 2.24):
                    for y in (-1.05, 1.05):
                        xy = (m @ (x, y, 0, 1))[:2]
                        delta = xy - self.road[s]
                        nx, ny = self.normal[s]
                        index = s + round(delta @ (ny, -nx))
                        lateral = delta @ self.normal[s]
                        self.assertLess(lateral, self.right[index] - 0.3)
                        if -212 <= index <= 48:
                            self.assertGreater(lateral, 8.05 + 0.3)
            if phase == "safety":
                offsets.reverse()
            self.assertAlmostEqual(offsets[0], 0, places=3)
            self.assertAlmostEqual(offsets[-1], 11, places=3)
            self.assertGreater(min(np.diff(offsets)), -0.0002)

    def test_laps_return_red_flag_and_replay(self):
        for s in (-200, 0, 40, 78, 108, 126, 201, 908, 1650, 3457):
            neutral = Neutral("safety", (), s + LAP, True)
            np.testing.assert_allclose(self.transform(neutral)[:2, 3], self.road[s], atol=1e-4)
        entry = Neutral("in", (), LAP - 250, False)
        first = self.car.frame(entry, 21)
        self.assertEqual(len(first), 5)
        np.testing.assert_array_equal(first[0][1], self.transform(entry))
        for phase in ("red", "restart"):
            stopped = Neutral(phase, (), LAP - 250, False, returning=True)
            np.testing.assert_array_equal(self.transform(stopped), first[0][1])
        for (_, a), (_, b) in zip(
            self.car.frame(Neutral("in", (), LAP + 40, False), 34),
            self.car.frame(None, 35),
            strict=True,
        ):
            np.testing.assert_allclose(a, b, atol=1e-6)
        replay = self.car.frame(entry, 21)
        self.assertIs(replay, self.car.frame(entry, 21))
        for ((a, _), m), ((b, _), n) in zip(first, replay, strict=True):
            self.assertIs(a, b)
            np.testing.assert_array_equal(m, n)

    def test_steering_tyre_contact_and_fractional_progress(self):
        for s in (41.0, 77.21, 225.0, 587.0, 1778.12, 3470.5, LAP + 0.12):
            neutral = Neutral("safety", (), s, True)
            parts = self.car.frame(neutral, 15.6)
            base = parts[0][1]
            for _, model in parts[1:5]:
                x, y, z = model[:3, 3]
                self.assertAlmostEqual(z, self.terrain.sample(x, y) + mesh.RADIUS, places=4)
                np.testing.assert_allclose(
                    model[:3, :3].T @ model[:3, :3], np.eye(3), atol=1e-6
                )
            np.testing.assert_allclose(base[:3, 1], parts[1][1][:3, 1], atol=1e-6)
            if s == 225:
                # Inside tyre steers further in this right-hand corner.
                left, right = (-base[:3, 0] @ parts[i][1][:3, 1] for i in (3, 4))
                self.assertGreater(right, left)
                self.assertGreater(left, 0.05)
            if s == 41:
                moved = self.car.frame(Neutral("safety", (), 41.5, True), 15.7)
                self.assertAlmostEqual(
                    np.linalg.norm(moved[0][1][:2, 3] - base[:2, 3]), 0.5, places=3
                )
                self.assertLess(abs(moved[1][1][:3, 0] @ parts[1][1][:3, 0]), 0.1)

    def test_mesh_data_ready_for_colour_and_shadow_passes(self):
        for data in (mesh.body(), mesh.wheel(), mesh.flash()):
            self.assertEqual(data.shape[1], 10)
            self.assertEqual(len(data) % 3, 0)
            self.assertFalse(data.flags.writeable)
            self.assertTrue(np.isfinite(data).all())
            np.testing.assert_allclose(np.linalg.norm(data[:, 3:6], axis=1), 1, atol=1e-6)
        self.assertGreater(mesh.flash()[:, 6:9].max(), 1)


if __name__ == "__main__":
    unittest.main()
