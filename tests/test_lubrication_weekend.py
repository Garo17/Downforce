"""Oil pressure in a race weekend, service work, saved races and older grids."""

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
from downforce.lubrication import OilSetup
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.strategy import ENTRY, Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track

ASSETS = Path(__file__).resolve().parents[1] / "circuits"
PAIR = OilSetup(0, 8, 0, 0), OilSetup(2, 12, 2, 2)


class OilWeekend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(ASSETS / "Goldstone.png"))
        cls.practice.run()

    def race(self, **options):
        return GrandPrix(self.practice, 3, 1967, **options)

    def test_lost_pressure_raises_alert_before_seizure_and_recovery_restores_orders(self):
        gp = self.race()
        gp.auto_pause = True
        gp.set_pace(0, 2)
        car = gp.cars[0]
        car.rpm, car.clutch.throttle = 8400, 0.8
        oil = car.lube
        oil.litres = 1.5
        for _ in range(20):
            gp._temperature()
        self.assertTrue(gp.alert and oil.protected)
        self.assertEqual((gp.running_pace(0), gp.running_pace(1)), (0, 1))
        self.assertEqual(oil.rpm_limit, 0.75)
        wear = oil.bearing_wear
        self.assertGreater(wear, 0)
        gp.set_oil_save(0, True)
        gp.health[0].service(car, ("Oil",), False, 1)
        self.assertEqual(oil.bearing_wear, wear)
        for _ in range(65):
            gp._temperature()
        self.assertFalse(oil.protected)
        self.assertEqual(oil.rpm_limit, 0.85)
        gp.set_oil_save(0, False)
        self.assertEqual((gp.running_pace(0), oil.rpm_limit), (2, 1))
        self.assertFalse(gp.cars[1].lube.warning)

    def test_impact_drops_oil_and_only_selected_work_is_performed(self):
        gp = self.race(oil_setup=PAIR)
        health, car = gp.health[0], gp.cars[0]
        gp.reliability.impact(0, Strike("wall", 11, 0, "rear", "right"))
        gp.reliability.check(0)
        self.assertTrue(health.leaking)
        self.assertTrue(any(h.kind == "oil" for h in gp.hazards))
        oil = car.lube
        oil.bearing_wear = 0.31
        gp._temperature()
        self.assertLess(oil.litres, 8)
        self.assertGreater(oil.pump_wear, 0)
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Oil", "Pump"))])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        self.assertEqual(visit.repair_seconds, 17)
        gp.race.elapsed = visit.arrived + ENTRY + visit.wait + visit.service - 0.05
        gp.pits.tick()
        self.assertGreater(oil.leak, 0)
        gp.race.elapsed += 0.1
        gp.pits.tick()
        self.assertEqual((oil.litres, oil.pump_wear, oil.leak), (8, 0, 0))
        self.assertFalse(health.leaking)
        self.assertGreaterEqual(oil.bearing_wear, 0.31)
        self.assertGreater(health.damage["Rear"], 0)
        health.service(car, ("Engine",), False, 2)
        self.assertEqual(oil.bearing_wear, 0)

    def test_seal_repairs_do_not_reset_engine_fatigue_or_reopen_immediately(self):
        gp = self.race()
        gp.health[1].damage["Engine"] = 0.72
        gp.reliability.check(1)
        self.assertGreater(gp.cars[1].lube.leak, 0)
        gp.health[1].service(gp.cars[1], ("Oil",), False, 2)
        gp.race.elapsed += 5
        gp.reliability.check(1)
        self.assertFalse(gp.health[1].leaking)
        self.assertEqual(gp.health[1].damage["Engine"], 0.72)
        self.assertEqual(len(gp.hazards), 1)

    def test_rival_reduces_revs_and_books_the_failed_system(self):
        gp = self.race()
        oil = gp.cars[3].lube
        oil.leak, oil.pump_wear = 0.48, 0.74
        gp._temperature()
        gp.reliability._wear(3)
        gp._orders()
        self.assertTrue(oil.save)
        self.assertEqual(gp.pace[3], 0)
        gp.race.timers[3].laps = 1
        gp.pits.crossing(3)
        self.assertEqual(gp.pits.visits[3].stop.repairs, ("Oil", "Pump"))

    def test_pump_and_bearing_failures_retire_cars_and_stop_flying_laps(self):
        gp = self.race()
        gp.countdown = 0
        gp.cars[0].lube.pump_wear = 1
        gp.cars[1].lube.bearing_wear = 1
        for _ in range(12):
            gp.step()
        self.assertEqual(gp.reasons[:2], ["Oil pump failure", "Engine seizure"])
        self.assertEqual(set(gp.race.active), {2, 3, 4, 5})
        for qualifying in (False, True):
            run = TimedRun(self.practice, 1967, qualifying, oil_setup=PAIR)
            run.step()
            i = next(iter(run.active))
            run.cars[i].lube.pump_wear = 1
            for _ in range(11):
                run.step()
            self.assertEqual(run.status[i], "STOP")
            self.assertEqual(run.reasons[i], "Oil pump failure")
            self.assertFalse(run.times[i])
            self.assertEqual(run.cars[5].lube.litres, 10)

    def test_rolling_save_preserves_pressure_surge_wear_order_and_pending_repair(self):
        options = {
            "oil_setup": PAIR, "gear_setup": (GearSetup(), GearSetup()),
            "cooling_setup": (CoolingSetup(), CoolingSetup(oil=2)), "weather": "showers",
        }
        gp = self.race(**options)
        for _ in range(733):
            gp.step()
        gp.set_oil_save(1, True)
        oil = gp.cars[0].lube
        oil.litres, oil.leak, oil.surge, oil.pump_wear = 4.5, 0.21, 0.29, 0.35
        gp._temperature()
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Oil", "Pump"))])
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        twin = self.race(**options)
        restore(twin, data)
        self.assertEqual(snapshot(twin), data)
        for _ in range(145):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(gp))

    def test_previous_saves_preserve_hot_oil_and_an_existing_engine_leak(self):
        gp = self.race()
        gp.cars[1].thermal.oil = 127
        gp.health[1].damage["Engine"] = 0.72
        data = snapshot(gp)
        del data["lubrication"]
        for health in data["health"]:
            for key in ("warned", "damage"):
                del health[key]["Pump"], health[key]["Oil"]
        twin = self.race()
        restore(twin, data)
        self.assertEqual(twin.cars[1].thermal.oil, 127)
        self.assertEqual(twin.cars[1].lube.litres, 10)
        self.assertGreater(twin.cars[1].lube.leak, 0)
        self.assertEqual(twin.cars[0].lube.leak, 0)

    def test_invalid_data_rejected_before_applying_any_readings(self):
        gp = self.race()
        original = snapshot(gp)
        for bad in ({"year": 1975}, {"pressure": float("nan")}, {"setup": PAIR[0].to_dict()},
                    {"litres": 12}, {"protected": 0}, {"leak": -0.1}):
            data = deepcopy(original)
            data["lubrication"][0]["pressure"] = 4
            data["lubrication"][5].update(bad)
            self.assertRaises(ValueError, restore, gp, data)
        no_state = deepcopy(original)
        del no_state["lubrication"]
        self.assertRaises(ValueError, restore, gp, no_state)
        self.assertEqual(snapshot(gp), original)
        safe = self.race(reliability="off")
        data = snapshot(safe)
        data["lubrication"][2]["bearing_wear"] = 0.05
        self.assertRaises(ValueError, restore, safe, data)


class OilSeason(unittest.TestCase):
    @patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    def test_season_retains_setting_and_clock_when_returning_to_grid(self):
        pg.init()
        self.addCleanup(pg.quit)
        self.addCleanup(font.cache_clear)
        pg.display.set_mode((W, H))
        season = Season(1967, 3, "dry")
        desk = open_round(season, ASSETS)
        desk.oil_setup, desk.formation = PAIR, True
        season.checkpoint = checkpoint(desk)
        desk = open_round(season, ASSETS)
        self.assertEqual(desk.oil_setup, PAIR)
        desk.weekend.grid = SimpleNamespace(
            times=[[31 + i, 32 + i, 33 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        desk.start()
        for _ in range(120):
            desk.gp.step()
        self.assertLess(desk.gp.cars[0].lube.litres, 8)
        season.checkpoint = checkpoint(desk)
        decoded = Season._decode(json.dumps(season.to_dict(), allow_nan=False))
        saved = open_round(decoded, ASSETS)
        self.assertEqual(saved.oil_setup, PAIR)
        self.assertEqual(snapshot(saved.gp), snapshot(desk.gp))
        decoded.checkpoint["oil_setup"][1]["capacity"] = 99
        self.assertRaisesRegex(ValueError, "Cannot resume", open_round, decoded, ASSETS)
