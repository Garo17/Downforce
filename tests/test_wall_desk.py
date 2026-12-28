"""The timing display and the hand-written sheet must always agree."""

import unittest

import numpy as np

from downforce.constructors_1989 import TEAMS
from downforce.wall_desk import _FONT, VERTICES, screen, station


def _decode(data, x, z, pitch, count):
    """Read the displayed scanlines from the pit side, with +X on the left."""
    glass = data[data[:, 2] > 1.1].reshape(-1, 6, 10)
    pixels = np.arange(6 * count - 1)
    xs = x + (3 * count - 1 - pixels) * pitch
    zs = z + (3 - np.arange(7)) * 0.0104
    lit = np.zeros((7, len(xs)), bool)
    for quad in glass:
        horizontal, vertical = quad[:, 0], quad[:, 2]
        row = (zs > vertical.min()) & (zs < vertical.max())
        col = (xs > horizontal.min()) & (xs < horizontal.max())
        lit[np.ix_(row, col)] = True
    letters = {mask: letter for letter, mask in _FONT.items()}
    return "".join(
        letters[tuple(lit[:, i : i + 5] @ (16, 8, 4, 2, 1))]
        for i in range(0, len(xs), 6)
    )


class WallDeskTests(unittest.TestCase):
    def test_all_station_kits_fit_between_the_operators(self):
        for i, team in enumerate(TEAMS):
            data = station(team, 7 + 2 * i)
            self.assertTrue(np.isfinite(data).all())
            self.assertLessEqual(np.abs(data[:, 0]).max(), 2.651)
            self.assertGreaterEqual(data[:, 1].min(), -0.761)
            self.assertLess(data[:, 1].max(), 0.87)
            self.assertLessEqual(data[:, 2].max(), 1.471)
            np.testing.assert_allclose(
                np.linalg.norm(data[:, 3:6], axis=1), 1, atol=2e-5
            )
            for x in (-0.625, 0.625):
                top = data[np.isclose(data[:, 2], 1.044)]
                self.assertTrue(
                    (np.hypot(top[:, 0] - x - 0.40, top[:, 1] - 0.215) < 0.034).any()
                )
        repaint = TEAMS[0]._replace(base=0x337722, trim=0xAABBCC)
        painted = station(repaint, 7)
        self.assertTrue(
            np.all(
                np.isclose(painted[:, 6:9], np.array([0x33, 0x77, 0x22]) / 255), axis=1
            ).any()
        )

    def test_read_both_terminal_and_live_chart_from_pit_side(self):
        data = screen(7, 14, 1, 92552, "PASS")
        self.assertEqual(_decode(data, 0.182, 1.35, 0.011, 2), "07")
        self.assertEqual(_decode(data, -0.12, 1.35, 0.0103, 4), "PASS")
        self.assertEqual(_decode(data, 0.145, 1.25, 0.011, 3), "P14")
        self.assertEqual(_decode(data, -0.145, 1.25, 0.011, 3), "L01")
        self.assertEqual(_decode(data, 0, 1.15, 0.495 / 47, 8), "1:32.552")
        retired = screen(8, 0, 0, None, "OUT")
        self.assertEqual(_decode(retired, 0.145, 1.25, 0.011, 3), "P--")
        self.assertEqual(_decode(retired, 0, 1.15, 0.495 / 47, 8), "-:--.---")
        for model, offset, y in ((data, -0.625, 0.42), (retired, 0.625, 0.356)):
            chart = model[model[:, 2] < 1.1]
            self.assertGreater(len(chart), 0)
            self.assertLess(abs(chart[:, 0] + offset - 1.875).max(), 0.15)
            self.assertLess(abs(chart[:, 1] - y).max(), 0.015)
            self.assertGreater(chart[:, 2].min(), 1.0106)
        changed = screen(7, 13, 2, 89111, "RACE")
        self.assertFalse(
            np.array_equal(data[data[:, 2] < 1.1], changed[changed[:, 2] < 1.1])
        )

    def test_all_messages_fit_the_reusable_buffer(self):
        for state in (
            "GRID",
            "RACE",
            "PASS",
            "BOX",
            "SC",
            "RED",
            "WIN",
            "FIN",
            "OUT",
            "YEL",
        ):
            data = screen(28, 18, 108, 608888, state)
            self.assertLessEqual(len(data), VERTICES)
            self.assertTrue(data.flags.c_contiguous)
            self.assertEqual(data.dtype, np.dtype("f4"))
            self.assertFalse(data.flags.writeable)
            self.assertTrue(np.isfinite(data).all())
            self.assertIs(data, screen(28, 18, 108, 608888, state))
            glass = data[data[:, 2] > 1.1]
            self.assertTrue(np.all(glass[:, 4] == -1))
            self.assertLess(np.abs(glass[:, 0]).max(), 0.266)
            self.assertLess(np.abs(glass[:, 2] - 1.25).max(), 0.16)
            self.assertEqual(_decode(data, -0.12, 1.35, 0.0103, len(state)), state)
