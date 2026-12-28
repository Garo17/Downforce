"""Daylight reports use the race simulation even with no OpenGL device."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce import session_board, sun_board, weather_board
from downforce.draw import text
from downforce.grand_prix import GrandPrix
from tests import test_weekend


def labels(spy):
    return [call.args[1] for call in spy.call_args_list]


class DaylightDesk(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_uniform_road_and_moving_shade_draw_separate_traces(self):
        gp = GrandPrix(self.practice, 3, 1967)
        n = len(gp.track.route)
        gp.climate = SimpleNamespace(
            line=np.full(n, 27.2),
            exposure=np.zeros(n),
            sun=(0, 0, 1),
            ambient=21.3,
            road=27.2,
            hour=9.25,
            wheels=lambda car: (27.3, 26.1, 26.9, 27.1),
        )
        with patch.object(sun_board, "text", wraps=text) as spy:
            first = sun_board.report(gp, "GOLDSTONE")
        self.assertEqual(first.get_size(), (1280, 768))
        self.assertIn("09:15  LOCAL", labels(spy))
        self.assertIn("21.3°C", labels(spy))
        self.assertIn("27.2°C", labels(spy))
        self.assertEqual(labels(spy).count("26.9°"), 2)
        gp.climate.exposure[: n // 2] = 1
        second = sun_board.report(gp, "GOLDSTONE")
        a, b = map(pg.surfarray.array3d, (first, second))
        self.assertTrue(np.array_equal(a[51:617, 154:490], b[51:617, 154:490]))
        self.assertTrue(np.any(a[112:1168, 556:651] != b[112:1168, 556:651]))

    def test_wet_weather_and_grip_readings_stay_visible_beside_air_and_road(self):
        for mode, reading in (("dry", "RUBBER"), ("rain", "WATER")):
            gp = GrandPrix(self.practice, 3, 1967, weather=mode)
            with patch.object(weather_board, "text", wraps=text) as spy:
                weather_board.strip(self.app.canvas, gp, "")
            values = labels(spy)
            self.assertIn(reading, values)
            self.assertIn(f"{gp.climate.ambient:.0f}°C", values)
            self.assertIn(f"{gp.climate.road:.0f}°C", values)
            self.assertTrue(any(word.startswith("S3 ") for word in values))

    def test_practice_and_qualifying_preview_actual_start_conditions(self):
        for qualifying, mode in ((False, "dry"), (True, "rain")):
            self.w.briefing(qualifying)
            self.w.action(f"session-{mode}")
            with patch.object(session_board, "text", wraps=text) as spy:
                session_board.briefing(self.w)
            self.w.start()
            c = self.w.run.climate
            self.assertIn(f"{sun_board.clock(c.hour)} LOCAL", labels(spy))
            self.assertIn(f"{c.ambient:.1f}°C", labels(spy))
            self.assertIn(f"{c.road:.1f}°C", labels(spy))
            with patch.object(session_board, "text", wraps=text) as spy:
                self.app.draw()
            self.assertIn(f"AIR {c.ambient:.0f}°C   TRACK {c.road:.0f}°C", labels(spy))

    def test_inspection_and_weather_switch_do_not_advance_simulation(self):
        self.click("sky-rain")
        self.click("lights")
        self.app.update(5, {})
        gp = self.d.gp
        before = gp.steps, gp.climate.hour, gp.climate.line.tobytes()
        cmd = self.d.key(pg.K_k)
        self.assertIsNotNone(cmd)
        self.click(cmd)
        self.app.draw()
        self.app.update(7, {})
        self.app.key(pg.K_t)
        self.assertEqual(self.d.menu, "forecast")
        self.app.key(pg.K_k)
        self.app.draw()
        self.app.update(7, {})
        self.assertEqual(before, (gp.steps, gp.climate.hour, gp.climate.line.tobytes()))
        self.app.key(pg.K_ESCAPE)
        self.assertFalse(self.d.menu)
        self.app.update(0.1, {})
        self.assertGreater(gp.steps, before[0])
