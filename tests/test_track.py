"""Paint import and lap rules. No display, audio or real-time clock needed."""

import math
import tempfile
import unittest
from pathlib import Path

import pygame

from downforce.track import BARRIER, ROAD, RUNOFF, LapTimer, Track

SAMPLES = Path(__file__).resolve().parents[1] / "circuits"


def visit(timer, index, forward=True):
    """Move across the finite gate in one physics step."""
    gate = timer.gates[index]
    x, y = gate.center
    dx, dy = gate.forward
    a, b = (x - dx, y - dy), (x + dx, y + dy)
    return timer.step(a, b, 0.1) if forward else timer.step(b, a, 0.1)


def drive_line(timer, route, duration):
    result = []
    for a, b in zip(route, route[1:] + route[:1]):
        event = timer.step(a, b, duration / len(route))
        if event:
            result.append(event)
    return result


class PaintedCircuit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "Paint loop.png"
        self.bitmap = pygame.Surface((300, 200))
        self.bitmap.fill((62, 128, 45))
        pygame.draw.rect(self.bitmap, "black", self.bitmap.get_rect(), 2)
        pygame.draw.rect(self.bitmap, "white", (20, 20, 260, 160), 20)
        pygame.image.save(self.bitmap, self.path)

    def test_half_metre_pixels_and_start_direction(self):
        t = Track(self.path)
        self.assertEqual((t.width, t.height), (150, 100))
        self.assertEqual(t.surface_at(0, 40), BARRIER)
        self.assertEqual(t.surface_at(75, 9.999), RUNOFF)
        self.assertEqual(t.surface_at(75, 10), ROAD)
        self.assertEqual(t.surface_at(75, 20), RUNOFF)
        for pos in [(-0.1, 0), (0, -0.1), (150, 10), (50, 100)]:
            self.assertEqual(t.surface_at(*pos), BARRIER)
        t.set_start(75, 13)
        gate = t.gates[0]
        self.assertAlmostEqual(math.dist(gate.a, gate.b), 10, places=3)
        self.assertEqual(t.route[0], gate.center)
        self.assertAlmostEqual(gate.center[0] - t.spawn[0], 5, delta=0.1)
        self.assertAlmostEqual(t.spawn[2], 0)
        for _ in range(2):
            t.set_start(75, 13, reverse=True)
            self.assertEqual(t.route[0], gate.center)
            self.assertAlmostEqual(t.spawn[0] - gate.center[0], 5, delta=0.1)
            self.assertAlmostEqual(abs(t.spawn[2]), math.pi)

    def test_black_and_white_with_dead_end(self):
        self.bitmap.fill("black")
        pygame.draw.rect(self.bitmap, "white", (20, 20, 260, 160), 20)
        pygame.draw.line(self.bitmap, "white", (100, 32), (100, 120), 14)
        pygame.image.save(self.bitmap, self.path)
        track = Track(self.path)
        self.assertGreater(track.length, 350)
        self.assertTrue(all(track.surface_at(*p) == ROAD for p in track.route))
        self.assertFalse(any(45 < x < 55 and 30 < y < 70 for x, y in track.route))

    def test_optional_maps_and_bad_dimensions(self):
        t = Track(self.path)
        self.assertEqual(t.grip_at(72, 15), 1)
        self.assertEqual(t.height_at(72, 15), 0)
        self.assertEqual(t.bump_at(72, 15), 0)
        self.assertEqual(t.drainage_at(72, 15), 0.5)
        for name in ("surface", "height", "bumps", "drainage"):
            sidecar = self.path.with_suffix(f".{name}.png")
            self.bitmap.fill("white")
            self.bitmap.set_at((144, 30), "black")
            pygame.image.save(self.bitmap, sidecar)
        t = Track(self.path)
        for sample, low, high in [
            (t.grip_at, 0.5, 1.5),
            (t.height_at, 0, 100),
            (t.bump_at, 0, 0.1),
            (t.drainage_at, 0, 1),
        ]:
            self.assertAlmostEqual(sample(72, 15), low)
            self.assertAlmostEqual(sample(73, 15), high)
        pygame.image.save(pygame.Surface((50, 20)), sidecar)
        with self.assertRaisesRegex(ValueError, "300 by 200"):
            Track(self.path)

    def test_no_loop_can_be_marked_manually(self):
        self.bitmap.fill("white")
        pygame.image.save(self.bitmap, self.path)
        track = Track(self.path)
        self.assertFalse(track.route)
        self.assertIsNone(track.spawn)
        with self.assertRaises(ValueError):
            track.set_route([(10, 10), (10, 10), (50, 50)])
        track.set_route([(70, 10), (120, 10), (120, 80), (20, 80), (20, 10)])
        self.assertEqual(track.gates[0].center, (70, 10))
        self.assertAlmostEqual(track.length, 340)
        timer = LapTimer(track)
        visit(timer, 0)
        self.assertEqual(drive_line(timer, track.route, 24), ["best"])

    def test_missing_road_and_invalid_file(self):
        self.bitmap.fill("black")
        pygame.image.save(self.bitmap, self.path)
        with self.assertRaisesRegex(ValueError, "white"):
            Track(self.path)
        self.path.write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "PNG"):
            Track(self.path)

    def test_start_and_finish_are_substep_accurate(self):
        t = Track(self.path)
        t.set_start(75, 15)
        timer = LapTimer(t)
        x, y = t.route[0]
        self.assertIsNone(timer.step((x - 1, 30), (x + 1, 30), 0.25))
        self.assertFalse(timer.active)
        self.assertEqual(timer.step((x - 1, y), (x + 3, y), 0.4), "start")
        self.assertAlmostEqual(timer.elapsed, 0.3)
        # Excursions on runoff and contacts with walls have no timing penalty.
        timer.step((75, 30), (75, 31), 1)
        timer.step((75, 1), (75, 0.5), 1)
        for i in range(1, len(t.gates)):
            visit(timer, i)
        self.assertEqual(timer.step((x - 3, y), (x + 1, y), 0.4), "best")
        self.assertAlmostEqual(timer.best, 2.6 + 0.1 * (len(t.gates) - 1))
        self.assertAlmostEqual(timer.elapsed, 0.1)

    def test_shortcut_and_reverse_cannot_replace_a_best(self):
        t = Track(self.path)
        timer = LapTimer(t)
        timer.best = 45.0
        self.assertEqual(visit(timer, 0), "start")
        self.assertEqual(visit(timer, 2), "invalid")
        self.assertTrue(timer.invalid)
        visit(timer, 0)
        for i in range(1, len(t.gates) - 1):
            visit(timer, i)
        self.assertEqual(visit(timer, 0), "invalid")
        for i in range(1, len(t.gates)):
            visit(timer, i)
        self.assertEqual(visit(timer, 0, False), "invalid")
        self.assertEqual(timer.laps, 0)
        self.assertIsNone(timer.last)
        self.assertEqual(timer.best, 45.0)
        self.assertEqual(visit(timer, 0), "start")
        self.assertEqual(drive_line(timer, t.route, 42), ["best"])
        self.assertEqual(timer.laps, 1)
        self.assertLess(timer.best, 45)


class BundledCircuits(unittest.TestCase):
    def test_multiple_laps_in_either_direction(self):
        for name in ["Goldstone", "Mizuki"]:
            t = Track(SAMPLES / f"{name}.png")
            self.assertTrue(all(t.surface_at(*p) == ROAD for p in t.route))
            self.assertGreater(t.length, 900)
            for reverse in (False, True):
                with self.subTest(name=name, reverse=reverse):
                    t.set_start(*t.route[0], reverse=reverse)
                    timer = LapTimer(t)
                    self.assertEqual(timer.step(t.spawn[:2], t.route[0], 1), "start")
                    self.assertEqual(drive_line(timer, t.route, 65), ["best"])
                    self.assertEqual(drive_line(timer, t.route, 74), ["lap"])
                    self.assertAlmostEqual(timer.best, 65)
                    self.assertAlmostEqual(timer.last, 74)
                    self.assertEqual(drive_line(timer, t.route, 60), ["best"])
                    self.assertAlmostEqual(timer.best, 60)
                    self.assertEqual(timer.laps, 3)


if __name__ == "__main__":
    unittest.main()
