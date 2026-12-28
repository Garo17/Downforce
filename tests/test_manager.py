"""End-to-end tests for the manager controls, including actual mouse dispatch."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.draw import H, W, font
from downforce.grand_prix import POINTS, GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.track import Track

TRACKS = Path(__file__).resolve().parents[1] / "circuits"


class ManagementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(TRACKS / "Goldstone.png"))
        cls.practice.run()

    def test_pass_is_earned_and_hold_is_applied(self):
        gp = GrandPrix(self.practice, 3, 1967)
        r = gp.race
        self.assertGreater(r.distance[1], r.distance[0])
        before = [(c.x, c.y) for c in gp.cars]
        gp.set_pace(0, 2)
        gp.order(1, "yield")
        self.assertEqual(before, [(c.x, c.y) for c in gp.cars])
        for _ in range(120 * 65):
            gp.step()
            if gp.tactics[1] == "hold":
                break
        self.assertEqual(gp.tactics[:2], ["race", "hold"])
        self.assertGreater(r.distance[0], r.distance[1] + 4)
        self.assertTrue(any("Swap complete" in message for _, message, _ in gp.board))

    def test_temperature_limit_and_retirement(self):
        gp = GrandPrix(self.practice, 5, 1967)
        gp.auto_pause = True
        gp.set_pace(0, 2)
        gp.temperature[0] = 102.999
        # Temperatures are integrated every 12 ticks, after the lights.
        for _ in range(372):
            gp.step()
        self.assertTrue(gp.alert)
        self.assertFalse(gp.cooling[0])
        gp.temperature[0] = 109.999
        for _ in range(12):
            gp.step()
        self.assertTrue(gp.cooling[0])
        self.assertEqual(gp.pace[0], 1)
        gp.temperature[0] = 93.9
        for _ in range(12):
            gp.step()
        self.assertFalse(gp.cooling[0])
        gp.race.retire(1)
        gp.order(0, "yield")
        self.assertEqual(gp.tactics[0], "race")
        self.assertEqual(gp.points(1), 0)
        self.assertNotIn(1, gp.race.active)


class PitWallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        drivers = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        drivers.start()
        cls.addClassCleanup(drivers.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((900, 600))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = App(self.window, Path(folder.name))
        with patch("downforce.pit_wall.random.randrange", return_value=1967):
            self.app.key(pg.K_RETURN)
        self.assertEqual(self.app.state, "gp")
        self.assertTrue(self.app.practice.done.wait(30))
        self.desk = self.app.desk

    def click(self, name):
        box = next(pg.Rect(r) for cmd, r, *_ in self.app.buttons() if cmd == name)
        vp = self.app.viewport()
        pixel = (
            round(vp.x + box.centerx * vp.w / W),
            round(vp.y + box.centery * vp.h / H),
        )
        self.app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=pixel))

    def test_keyboard_mouse_and_results(self):
        app, desk = self.app, self.desk
        app.draw()
        self.assertEqual(desk.laps, 10)
        self.assertEqual(desk.forecast.mode, "showers")
        self.click("sky-dry")
        for _ in range(3):
            self.click("less")
        self.assertEqual(desk.laps, 1)
        self.click("lights")
        self.assertEqual(desk.phase, "live", app.notice)
        gp = desk.gp
        self.click("freeze")
        self.click("pace-0-2")
        self.click("pace-1-0")
        self.click("order-1-1")
        self.assertEqual(gp.pace[:2], [2, 0])
        self.assertEqual(gp.tactics[1], "defend")
        app.update(0.5, {})
        self.assertEqual(gp.countdown, 360)
        self.click("watch-3")
        self.assertEqual(desk.focus, 3)
        app.key(pg.K_TAB)
        self.assertTrue(desk.overview)
        app.draw()
        app.key(pg.K_SPACE)
        self.click("rate-4")
        app.update(3, {})
        self.assertEqual(gp.countdown, 0)
        self.assertEqual(gp.steps, 0)
        app.update(0.25, {})
        self.assertEqual(gp.steps, 120)
        self.click("events")
        app.draw()
        app.update(0.5, {})
        self.assertEqual(gp.steps, 120)
        app.key(pg.K_ESCAPE)
        self.click("watch-1")
        self.assertFalse(desk.overview)
        self.assertEqual(desk.focus, 1)
        app.draw()
        app.key(pg.K_ESCAPE)
        app.draw()
        self.click("restart")
        self.assertEqual(desk.gp.start, gp.start)
        self.assertEqual(desk.gp.steps, 0)
        self.assertEqual(desk.gp.pace[:2], [1, 1])
        self.click("rate-16")
        app.update(3, {})
        app.update(4, {})
        self.assertEqual(desk.phase, "result")
        app.draw()
        self.assertEqual(sum(desk.gp.team_points(k) for k in range(3)), sum(POINTS))
        self.assertTrue(all(t.laps == 1 for t in desk.gp.race.timers))
        self.assertFalse(app.best.times)
        app.key(pg.K_RETURN)
        self.assertEqual(app.desk.phase, "entry")
        self.assertEqual(app.desk.laps, 1)
        self.click("garage")
        self.assertEqual(app.state, "garage")

    def test_strategy_editor_has_independent_drafts_and_preserves_restart(self):
        app, desk = self.app, self.desk
        self.click("sky-dry")
        for _ in range(3):
            self.click("more")
        self.assertEqual(desk.laps, 50)
        app.key(pg.K_b)
        self.click("preset-2")
        self.assertEqual(len(desk.editor.stops), 5)
        self.click("pick-4")
        self.click("lap-3")
        self.assertEqual(desk.editor.selected.lap, 45)
        self.click("remove")
        self.click("car-1")
        self.click("mix-2")
        app.key(pg.K_ESCAPE)
        self.assertEqual(desk.mixes, [1, 1])
        self.assertEqual([len(p) for p in desk.plans], [2, 3])
        self.click("strategy")
        self.click("pressure-2")
        self.click("pick-1")
        self.click("lap-1")
        self.click("fill")
        app.key(pg.K_2)
        self.click("mix-0")
        self.click("fill")
        self.click("commit")
        self.click("lights")
        gp = desk.gp
        self.assertEqual(gp.stints[0].setup, 2)
        self.assertEqual(gp.stints[1].mixture, 0)
        self.assertEqual([gp.pits.target(i) for i in (0, 1)], [24, 20])
        app.update(4, {})
        self.click("mix-0-2")
        self.assertEqual([s.mixture for s in gp.stints[:2]], [2, 0])
        app.key(pg.K_n)
        self.click("stay")
        self.assertTrue(desk.editor.preview()[2])
        app.draw()
        steps = gp.steps
        app.update(2, {})
        self.assertEqual(gp.steps, steps)
        self.click("discard")
        self.assertEqual(gp.pits.target(1), 20)
        self.click("freeze")
        self.click("box-0")
        self.click("now")
        self.click("tyre-4")
        self.click("car-1")
        self.click("stay")
        app.key(pg.K_RETURN)
        self.assertTrue(desk.paused)
        self.assertEqual(gp.pits.target(0), 1)
        self.assertIsNone(gp.pits.plans[0][0].compound)
        self.assertFalse(gp.pits.plans[1])
        app.key(pg.K_ESCAPE)
        self.click("restart")
        self.assertEqual([desk.gp.pits.target(i) for i in (0, 1)], [24, 20])
        self.assertEqual([s.mixture for s in desk.gp.stints[:2]], [1, 0])

    def test_service_camera_and_report(self):
        app, desk = self.app, self.desk
        for cmd in [
            "sky-dry",
            "less",
            "less",
            "strategy",
            "add",
            "tyre-1",
            "fill",
            "car-1",
            "add",
            "tyre-0",
            "fill",
            "commit",
            "lights",
        ]:
            self.click(cmd)
        gp = desk.gp
        phase_seen = set()
        for _ in range(185):
            app.update(1, {})
            if desk.phase == "result":
                break
            for i, visit in enumerate(gp.pits.visits[:2]):
                if visit and visit.phase not in phase_seen:
                    phase_seen.add(visit.phase)
                    app.key(pg.K_1 + i)
                    app.draw()
                    self.assertNotIn(f"box-{i}", [b[0] for b in app.buttons()])
        self.assertTrue({"in", "queue", "service", "out"} <= phase_seen)
        self.assertEqual(desk.phase, "result")
        self.assertEqual([len(log) for log in gp.pits.history[:2]], [1, 1])
        self.click("report")
        app.draw()
        self.assertEqual(desk.menu, "report")
        app.key(pg.K_RIGHT)
        self.assertEqual(desk.page, 0)
        app.key(pg.K_ESCAPE)
        self.assertFalse(desk.menu)
        self.assertEqual(desk.phase, "result")
        self.click("replan")
        self.assertEqual(desk.phase, "entry")
        self.assertEqual(desk.plans[0][1].compound, 1)
        app.key(pg.K_b)
        self.click("preset-0")
        self.click("commit")
        self.click("lights")
        self.assertEqual(desk.gp.start, gp.start)
        self.assertFalse(desk.gp.pits.plans[0])
        self.assertEqual(desk.gp.stints[0].compound, 0)
        self.assertEqual(desk.gp.pits.plans[1][0].lap, 1)
        app.draw()

    def test_weather_preset_forecast_and_wet_orders(self):
        app, desk = self.app, self.desk
        self.assertEqual([s.compound for s in desk.plans[0]], [2, 3, 2])
        self.assertNotEqual(desk.plans[0][1].lap, desk.plans[1][1].lap)
        app.key(pg.K_t)
        self.assertEqual(desk.forecast.mode, "rain")
        self.click("strategy")
        self.click("tyre-1")
        self.assertTrue(desk.editor.preview()[2])
        self.click("preset-3")
        self.assertEqual(desk.editor.selected.compound, 3)
        self.click("car-1")
        self.click("tyre-2")
        self.click("commit")
        self.click("lights")
        app.update(6, {})
        gp = desk.gp
        self.assertEqual([s.compound for s in gp.stints], [3, 2, 3, 3, 3, 3])
        self.assertTrue(gp.weather.wet)
        app.draw()
        self.click("forecast")
        self.assertEqual(desk.menu, "forecast")
        w = gp.weather
        before = gp.steps, w.elapsed, w.water, w.sectors
        app.draw()
        app.update(4, {})
        self.assertEqual(before, (gp.steps, w.elapsed, w.water, w.sectors))
        app.key(pg.K_n)
        self.click("now")
        self.click("tyre-3")
        self.click("commit")
        self.assertEqual(gp.pits.plans[1][0].compound, 3)
        self.assertFalse(gp.pits.plans[0])
        app.key(pg.K_t)
        self.click("menu")
        self.click("map")
        app.draw()
        self.click("rate-8")
        app.update(7, {})
        self.assertEqual(gp.stints[1].compound, 3)
        self.assertGreater(gp.stints[0].age, gp.stints[1].age)

    def test_repair_order_preserves_rain_stops_and_discards_other_driver_draft(self):
        app, desk = self.app, self.desk
        self.click("reliability-trial")
        self.click("lights")
        gp = desk.gp
        self.click("alerts")
        app.update(30, {})
        self.assertTrue(desk.paused)
        self.assertEqual(gp.health[1].suspect, "Engine")
        original = gp.pits.plans[0].copy()
        self.click("health-1")
        self.click("repair-0")
        self.assertIn("Engine", desk.editor.selected.repairs)
        self.click("discard")
        self.assertFalse(gp.pits.plans[1][0].repairs)
        self.click("watch-0")
        app.key(pg.K_h)
        self.assertTrue(desk.editor.workshop)
        self.click("repair-0")
        self.click("fix-now")
        self.assertEqual(desk.editor.selected.lap, 1)
        self.assertEqual(desk.editor.stops[2:], original)
        self.assertEqual(desk.editor.selected.repairs, ("Engine",))
        # Eight seconds in transit, plus the repair-only service by the actual crew.
        crew = gp.crews[0]
        estimate = crew.estimate(crew.mode, 15.5, [0, 5], gp.weather.wet)[0]
        self.assertAlmostEqual(desk.editor.preview()[0][1][2], 8.0 + estimate)
        app.draw()
        app.key(pg.K_h)
        self.assertFalse(desk.editor.workshop)
        app.draw()
        self.click("commit")
        self.assertTrue(desk.paused)
        self.assertEqual(gp.pits.plans[0][1:], original)
        self.assertEqual(gp.pits.plans[0][0].repairs, ("Engine",))

    def test_fault_trial_repair_one_driver_and_review_failure(self):
        app, desk = self.app, self.desk
        for cmd in ["less", "sky-dry", "reliability-trial", "lights"]:
            self.click(cmd)
        gp = desk.gp
        app.update(27, {})
        self.click("health-0")
        self.click("repair-0")
        self.click("repair-0")
        self.assertEqual(len(desk.editor.stops), 1)
        self.click("repair-0")
        self.click("commit")
        self.click("watch-0")
        app.update(25, {})
        self.assertEqual(gp.pits.visits[0].phase, "service")
        app.draw()
        self.click("rate-16")
        app.update(12, {})
        self.assertEqual(desk.phase, "result")
        self.assertEqual(gp.pits.history[0][0].repair_seconds, 14)
        self.assertEqual(gp.reasons[1], "Dropped valve")
        self.assertEqual(gp.cars[1].internals.wear["Valves"], 1.0)
        self.assertEqual(gp.points(1), 0)
        self.assertNotIn(0, gp.race.retired)
        app.key(pg.K_h)
        self.assertEqual(desk.menu, "review")
        app.draw()
        app.key(pg.K_ESCAPE)
        self.click("report")
        app.draw()
        self.click("close-report")
        self.click("replan")
        self.assertEqual(desk.reliability, "trial")
        self.click("reliability-off")
        self.click("lights")
        self.assertEqual(gp.start, desk.gp.start)
        app.key(pg.K_h)
        self.assertIsNone(desk.editor)
        self.assertFalse(any(cmd.startswith("health-") for cmd, *_ in app.buttons()))

    def test_alerts_and_lost_focus_pause(self):
        app, desk = self.app, self.desk
        app.key(pg.K_r)  # Quick Race, with the provisional grid
        self.click("alerts")
        app.key(pg.K_e)
        desk.gp.temperature[0] = 102.999
        app.update(3 + 12 * DT, {})
        self.assertTrue(desk.paused)
        app.key(pg.K_SPACE)
        self.assertFalse(desk.paused)
        app.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        self.assertTrue(desk.paused)
        app.key(pg.K_ESCAPE)
        self.click("garage")
        self.assertIsNone(app.desk)
