import math
import unittest

from downforce.terrace_steps import sample


class TerraceStepTests(unittest.TestCase):
    def test_neutral_at_both_landings(self):
        tread, seconds, size = 0.32, 0.41, 1.02
        ankle = 0.09 * size - 0.845 * size
        for count in (0, 1, 8):
            for rise in (-0.19, 0.19):
                for lead in (-1, 1):
                    with self.subTest(count=count, rise=rise, lead=lead):
                        self.assertEqual(
                            sample(0, count, tread, rise, seconds, size, lead),
                            (0.0, 0.845 * size, 0.0, ankle, 0.0, ankle, 0.0),
                        )
                        self.assertEqual(
                            sample(
                                (count + 1) * seconds,
                                count,
                                tread,
                                rise,
                                seconds,
                                size,
                                lead,
                            ),
                            (
                                count * tread,
                                count * rise + 0.845 * size,
                                0.0,
                                ankle,
                                0.0,
                                ankle,
                                0.0,
                            ),
                        )

    def test_plants_alternate_and_swing_matches_the_forward_foot(self):
        count, tread, seconds, size = 7, 0.32, 0.44, 1.03
        for lead in (-1, 1):
            for rise in (-0.18, 0.18):
                for beat in range(count + 1):
                    left_moves = lead == (-1) ** beat
                    for phase in (0.1, 0.3, 0.5, 0.7, 0.9):
                        t = (beat + phase) * seconds
                        distance, z, ly, lz, ry, rz, swing = sample(
                            t,
                            count,
                            tread,
                            rise,
                            seconds,
                            size,
                            lead,
                        )
                        foot_y, foot_z = (ry, rz) if left_moves else (ly, lz)
                        self.assertAlmostEqual(distance + foot_y, beat * tread)
                        self.assertAlmostEqual(z + foot_z, beat * rise + 0.09 * size)
                        self.assertAlmostEqual(swing, (ly - ry) / tread)
                        self.assertLessEqual(abs(swing), 1.0)

    def test_shoes_clear_risers_and_stay_within_leg_reach(self):
        seconds = 0.36
        for count in (1, 8):
            for tread in (0.30, 0.33):
                for rise in (-0.19, -0.17, 0.17, 0.19):
                    for size in (0.91, 1.08):
                        with self.subTest(
                            count=count, tread=tread, rise=rise, size=size
                        ):
                            previous = 0.0
                            for i in range((count + 1) * 100 + 1):
                                distance, z, ly, lz, ry, rz, _ = sample(
                                    i / 100 * seconds,
                                    count,
                                    tread,
                                    rise,
                                    seconds,
                                    size,
                                    1,
                                )
                                self.assertGreaterEqual(distance + 1e-9, previous)
                                previous = distance
                                for y, ankle_z in ((ly, lz), (ry, rz)):
                                    self.assertLessEqual(
                                        math.hypot(y, ankle_z), 0.78 * size
                                    )
                                    # Check the part of the sole that reaches the higher tread first.
                                    edge = size * (0.125 if rise > 0 else -0.07)
                                    step = math.floor(
                                        (distance + y + edge) / tread + 0.5
                                    )
                                    floor = min(count, max(0, step)) * rise
                                    self.assertGreaterEqual(
                                        z + ankle_z - 0.09 * size + 1e-9, floor
                                    )

    def test_hip_and_ankle_speeds_are_continuous_at_contacts(self):
        count, tread, seconds, size = 6, 0.32, 0.4, 0.94
        dt = 1e-5
        for rise in (-0.19, 0.19):
            for beat in range(count + 2):
                t = beat * seconds
                before, at, after = (
                    sample(t + offset, count, tread, rise, seconds, size, 1)
                    for offset in (-dt, 0, dt)
                )
                for previous, current, following in zip(before, at, after, strict=True):
                    self.assertAlmostEqual(
                        (current - previous) / dt,
                        (following - current) / dt,
                        delta=0.002,
                    )
