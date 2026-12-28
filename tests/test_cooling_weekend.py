"""Cooling on the clock, in traffic, at the garage and across a saved weekend."""

import json
import os
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.championship import Season
from downforce.contact_data import Strike
from downforce.cooling import CoolingSetup
from downforce.draw import H, W, font
from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.strategy import ENTRY, Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track

ASSETS = Path(__file__).resolve().parents[1] / "circuits"
PAIR = CoolingSetup(0, 60, 2), CoolingSetup(2, 95, 0)


class CoolingWeekend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(ASSETS / "Goldstone.png"))
        cls.practice.run()

    def race(self, **opts):
        return GrandPrix(self.practice, 3, 1967, **opts)

    def test_wake_depends_on_alignment_and_ignores_retirees_and_bridges(self):
        gp = self.race()
        for i, car in enumerate(gp.cars):
            car.heading = car.vy = car.y = 0
            car.vx = 40
            car.x = 100 * i
        trailer, lead = gp.cars[:2]
        lead.x = 8
        gp._temperature()
        self.assertGreater(trailer.thermal.wake, 0.3)
        self.assertLess(trailer.thermal.airflow, lead.thermal.airflow)
        for lead.y, lead.road_height, lead.heading in ((6, 0, 0), (0, 8, 0), (0, 0, 3.14)):
            gp._temperature()
            self.assertEqual(trailer.thermal.wake, 0)
        lead.heading = 0
        gp.race.retire(1)
        gp._temperature()
        self.assertEqual(trailer.thermal.wake, 0)

    def test_oil_alone_triggers_alert_protection_and_recovery(self):
        gp = self.race()
        gp.auto_pause = True
        gp.set_pace(0, 2)
        heat = gp.cars[0].thermal
        heat.oil = 126
        gp._temperature()
        self.assertTrue(gp.alert and gp.warned[0])
        self.assertFalse(gp.cooling[0])
        heat.oil = 141
        gp._temperature()
        self.assertTrue(gp.cooling[0])
        self.assertLess(heat.power, 1)
        self.assertEqual(gp.pace[0], 1)
        heat.coolant, heat.oil = 91, 116
        gp._temperature()
        self.assertTrue(gp.cooling[0])
        heat.coolant, heat.oil = 95, 114
        gp._temperature()
        self.assertTrue(gp.cooling[0])
        heat.coolant = 92
        gp._temperature()
        self.assertFalse(gp.cooling[0] or gp.warned[0])
        self.assertEqual(heat.power, 1)

    def test_driver_and_engine_both_respond_to_hot_oil(self):
        gp = self.race()
        for i in (2, 3):
            car = gp.cars[i]
            car.heading, car.vx, car.vy = 0, 43, 0
            car.thermal.oil = 133 if i == 2 else 95
            gp.health[i].fault = None
            gp.reliability._wear(i)
        self.assertGreater(gp.health[2].damage["Engine"], gp.health[3].damage["Engine"])
        gp._orders()
        self.assertEqual(gp.pace[2], 0)

    def test_impact_leak_and_timed_repair_keep_engine_wear(self):
        gp = self.race(cooling_setup=PAIR)
        car, health = gp.cars[0], gp.health[0]
        gp.reliability.impact(0, Strike("wall", 12, 0, "front", "right"))
        self.assertGreater(car.thermal.damage, 0.35)
        gp._temperature()
        self.assertLess(car.thermal.level, 1)
        health.damage["Engine"] = 0.24
        car.thermal.blockage = 0.25
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Radiator",))])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        self.assertEqual(visit.repair_seconds, 8)
        gp.race.elapsed = visit.arrived + ENTRY + visit.wait + visit.service - 0.02
        gp.pits.tick()
        self.assertGreater(car.thermal.damage, 0)
        gp.race.elapsed += 0.03
        gp.pits.tick()
        self.assertTrue(visit.fitted)
        self.assertEqual((car.thermal.damage, car.thermal.blockage, car.thermal.level), (0, 0, 1))
        self.assertEqual(car.thermal.setup, PAIR[0])
        self.assertEqual(health.damage["Engine"], 0.24)
        self.assertEqual(health.damage["Radiator"], 0)
        self.assertGreater(health.damage["Front"], 0)

    def test_severe_heat_retires_one_car_only_with_failures_enabled(self):
        for mode in ("normal", "off"):
            gp = self.race(reliability=mode)
            gp.countdown = 0
            core = gp.cars[0].thermal
            core.oil = 174
            for _ in range(90):
                gp._temperature()
                if mode != "off":
                    gp.reliability.advance([0])
            self.assertTrue(core.protected)
            self.assertIn(1, gp.race.active)
            if mode == "normal":
                self.assertEqual(gp.reasons[0], "Oil failure")
                self.assertIn(0, gp.race.retired)
            else:
                self.assertFalse(core.failure)
                self.assertIn(0, gp.race.active)

    def test_timed_runs_heat_only_active_cars_and_stop_on_failure(self):
        for qualifying in (False, True):
            run = TimedRun(self.practice, 1967, qualifying, cooling_setup=PAIR)
            run.step()
            i = next(iter(run.active))
            core = run.cars[i].thermal
            self.assertEqual(core.setup, PAIR[i])
            core.coolant, core.exposure = 138, 0.999
            for _ in range(11):
                run.step()
            self.assertEqual(run.status[i], "STOP")
            self.assertEqual(run.reasons[i], "Overheating")
            self.assertFalse(run.times[i])
            self.assertEqual(run.cars[5].thermal.oil, 90)

    def test_checkpoint_preserves_both_fluids_and_future_dynamics(self):
        opts = {"gear_setup": (GearSetup(), GearSetup()), "cooling_setup": PAIR, "weather": "showers"}
        gp = self.race(**opts)
        for _ in range(725):
            gp.step()
        core = gp.cars[0].thermal
        core.damage, core.blockage, core.level, core.oil = 0.39, 0.18, 0.83, 142
        gp._temperature()
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Radiator",))])
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        twin = self.race(**opts)
        restore(twin, data)
        self.assertEqual(snapshot(twin), data)
        for _ in range(130):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(gp))

    def test_previous_checkpoint_keeps_readings_and_malformed_state_is_atomic(self):
        gp = self.race()
        gp.temperature[1] = 112
        gp._temperature()
        original = snapshot(gp)
        for key, value in (("oil", float("nan")), ("level", -1), ("coolant", 95),
                           ("setup", PAIR[0].to_dict()), ("exposure", True)):
            bad = deepcopy(original)
            bad["thermal"][5][key] = value
            self.assertRaises(ValueError, restore, gp, bad)
            self.assertEqual(snapshot(gp), original)
        old = deepcopy(original)
        del old["thermal"]
        self.assertRaises(ValueError, restore, gp, old)
        for health in old["health"]:
            del health["damage"]["Radiator"], health["warned"]["Radiator"]
        twin = self.race()
        restore(twin, old)
        self.assertTrue(twin.cars[1].thermal.protected)
        self.assertEqual(twin.cars[1].thermal.oil, gp.temperature[1] + 5)
        self.assertEqual(twin.health[1].damage["Radiator"], 0)


class RoundCooling(unittest.TestCase):
    @patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    def test_round_save_keeps_team_settings_and_formation_temperatures(self):
        pg.init()
        self.addCleanup(pg.quit)
        self.addCleanup(font.cache_clear)
        pg.display.set_mode((W, H))
        season = Season(1967, 3, "dry")
        desk = open_round(season, ASSETS)
        desk.cooling_setup = PAIR
        desk.formation = True
        season.checkpoint = checkpoint(desk)
        desk = open_round(season, ASSETS)
        self.assertEqual(desk.cooling_setup, PAIR)
        desk.weekend.grid = SimpleNamespace(
            times=[[31 + i, 32 + i, 33 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        desk.start()
        for _ in range(125):
            desk.gp.step()
        self.assertNotEqual(desk.gp.cars[0].thermal.oil, 90)
        season.checkpoint = checkpoint(desk)
        decoded = Season._decode(json.dumps(season.to_dict(), allow_nan=False))
        restored = open_round(decoded, ASSETS)
        self.assertEqual(restored.cooling_setup, PAIR)
        self.assertEqual(snapshot(restored.gp), snapshot(desk.gp))
        decoded.checkpoint["cooling_setup"][0]["opening"] = 12
        self.assertRaisesRegex(ValueError, "Cannot resume", open_round, decoded, ASSETS)
