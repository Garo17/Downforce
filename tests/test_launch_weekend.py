"""The formation lap, lights and corrected results in a six-car weekend."""

import json
import math
import os
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.championship import Season
from downforce.draw import H, W, font
from downforce.grand_prix import GrandPrix
from downforce.launch import LaunchPlan
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.track import Track

ASSETS = Path(__file__).resolve().parents[1] / "circuits"
PLANS = LaunchPlan(0, 4250, 40), LaunchPlan(2, 5750, 55)


class StartSequence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(ASSETS / "Goldstone.png"))
        cls.practice.run()

    def grid(self, formation=True, weather="dry"):
        return GrandPrix(
            self.practice, 3, 1967, launch_plans=PLANS, formation=formation, weather=weather
        )

    def test_warmup_uses_the_actual_road_and_returns_every_car_to_its_box(self):
        gp = self.grid()
        slots = [(c.x, c.y, c.heading) for c in gp.cars]
        fuel = [s.fuel for s in gp.stints]
        warm = gp.formation
        while warm.active:
            gp.step()
            if warm.tick % 60 == 0:
                for i, car in enumerate(gp.cars):
                    self.assertEqual(gp.track.surface_at(car.x, car.y), 1)
                    for other in gp.cars[:i]:
                        self.assertGreater(math.hypot(car.x - other.x, car.y - other.y), 4.0)
        self.assertEqual([(c.x, c.y, c.heading) for c in gp.cars], slots)
        self.assertEqual((gp.countdown, gp.race.elapsed, gp.steps, gp.pack.ticks), (360, 0, 0, 0))
        self.assertTrue(all(t.laps == 0 and not t.active for t in gp.race.timers))
        for i, stint in enumerate(gp.stints):
            self.assertLess(stint.fuel, fuel[i])
            self.assertAlmostEqual(stint.age, 1, places=3)
            self.assertGreater(stint.wear, 0)
        self.assertGreater(gp.stints[1].temp, gp.stints[0].temp + 5)
        self.assertGreater(gp.stints[0].temp, 58)
        self.assertTrue(all(c.speed == 0 for c in gp.cars))
        gp.step()
        self.assertEqual(gp.countdown, 359)

    def test_wet_warmup_and_precise_jump_tick_replay(self):
        gp = self.grid(weather="rain")
        for _ in range(980):
            gp.step()
        for phase in ("formation", "jump"):
            if phase == "jump":
                while gp.formation.active or gp.countdown > 5:
                    gp.step()
                self.assertTrue(gp.launch.rows[1].jump)
                self.assertEqual(gp.race.elapsed, 0)
            saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
            twin = self.grid(weather="rain")
            restore(twin, saved)
            self.assertEqual(snapshot(twin), saved)
            for _ in range(180):
                gp.step()
                twin.step()
            self.assertEqual(snapshot(twin), snapshot(gp))
        self.assertEqual(sum("Jump start" in msg for _, msg, _ in gp.board), 1)

    def test_invalid_sequences_are_rejected_atomically(self):
        gp = self.grid()
        before = snapshot(gp)
        for key, value in (("formation", False), ("formation", -1), ("road_heights", [0])):
            with self.assertRaises(ValueError):
                restore(gp, {**before, key: value})
        for key, value in (("jump", True), ("reaction", -1), ("spin", 0.9), ("time100", 4)):
            invalid = deepcopy(before)
            invalid["launch"]["rows"][1][key] = value
            self.assertRaises(ValueError, restore, gp, invalid)
        self.assertEqual(before, snapshot(gp))

    def test_pre_launch_save_never_arms_new_getaway(self):
        gp = self.grid(False)
        old = snapshot(gp)
        for key in ("launch", "formation", "road_heights"):
            del old[key]
        restore(gp, old)
        for _ in range(500):
            gp.step()
        self.assertTrue(gp.launch.legacy)
        self.assertFalse(gp.launch.armed)
        self.assertFalse(any(r.jump for r in gp.launch.rows))
        self.assertGreater(gp.race.elapsed, 0)
        self.assertGreater(gp.cars[0].speed, 0)

    def test_classification_accounts_for_laps_retirements_and_points(self):
        gp = self.grid(False)
        race = gp.race
        race.winner = 1
        race.order[:] = [1, 0, 2, 3, 4, 5]
        race.finish[:] = [104.0, 103.0, 110.0, 118.0, 106.0, None]
        gp.launch.rows[1].jump = True
        self.assertTrue(gp.start_verdict_pending)
        race.active = ()
        race.retired.add(5)
        for i, timer in enumerate(race.timers):
            timer.laps = 3 if i < 4 else 2
        gp._classify_starts()
        self.assertFalse(gp.start_verdict_pending)
        self.assertEqual(race.finish[1], 113)
        self.assertEqual(race.order, [0, 2, 1, 3, 4, 5])
        self.assertEqual(race.winner, 0)
        self.assertGreater(gp.points(0), gp.points(1))
        self.assertEqual(gp.points(5), 0)
        self.assertEqual(gp.team_points(0), gp.points(0) + gp.points(1))


class StartWeekend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def test_round_save_keeps_both_orders_and_the_formation_clock(self):
        season = Season(1967, 3, "dry")
        desk = open_round(season, ASSETS)
        desk.launch_plans, desk.formation = PLANS, True
        season.checkpoint = checkpoint(desk)
        desk = open_round(season, ASSETS)
        self.assertTrue(desk.formation)
        self.assertEqual(desk.launch_plans, PLANS)
        desk.weekend.grid = SimpleNamespace(
            times=[[31 + i, 32 + i, 33 + i] for i in range(6)],
            status=["DONE"] * 6,
            reasons=[""] * 6,
            order=list(range(6)),
        )
        desk.start()
        for _ in range(125):
            desk.gp.step()
        season.checkpoint = checkpoint(desk)
        decoded = Season._decode(json.dumps(season.to_dict(), allow_nan=False))
        saved = open_round(decoded, ASSETS)
        self.assertEqual(saved.launch_plans, PLANS)
        self.assertTrue(saved.gp.formation.active)
        self.assertEqual(saved.gp.formation.tick, 125)
        self.assertEqual(snapshot(saved.gp), snapshot(desk.gp))
        decoded.checkpoint["launch_plans"][1]["rpm"] = 9999
        self.assertRaisesRegex(ValueError, "Cannot resume", open_round, decoded, ASSETS)
