"""Fuel supply belongs to the chassis. Check timing, orders and saved races."""

import json
import unittest
from pathlib import Path

import pygame as pg

from downforce import fuel_service
from downforce.combustion import reading
from downforce.damage import repair_time, valid_work
from downforce.engine_pool import EnginePool
from downforce.fuel_delivery import JOB, STOCK
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from tests import test_weekend


class FuelRaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def race(self, **kwargs):
        return GrandPrix(self.practice, 5, 36, weather="dry", engines=EnginePool(), **kwargs)

    def test_replay_includes_pump_latch_slosh_and_service(self):
        settings = ((2, 1, 0.94, 0), STOCK)
        gp = self.race(fuel_setup=settings)
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=(JOB,))])
        for _ in range(1148):
            gp.step()
        self.assertTrue(gp.cars[0].delivery.backup)
        self.assertGreater(gp.cars[0].delivery.peak, 0.05)
        self.assertNotEqual(gp.cars[0].delivery.fore, 0)
        other = self.race(fuel_setup=settings)
        restore(other, json.loads(json.dumps(snapshot(gp))))
        self.assertEqual(snapshot(gp), snapshot(other))
        for _ in range(240):
            gp.step()
            other.step()
        self.assertEqual(snapshot(gp), snapshot(other))
        self.assertEqual(other.pits.plans[0][0].repairs, (JOB,))

    def test_corrupt_delivery_is_rejected_before_race_mutation(self):
        gp = self.race()
        for _ in range(560):
            gp.step()
        before = snapshot(gp)
        self.assertIn("delivery", before)
        for name, bad in (("tank", 2), ("side", float("nan")), ("cut_mask", 1 << 12),
                          ("tank", True), ("mode", -1), ("fore_speed", float("inf"))):
            with self.subTest(name=name):
                data = json.loads(json.dumps(before))
                data["delivery"][0][name] = bad
                with self.assertRaises(ValueError):
                    restore(gp, data)
                self.assertEqual(snapshot(gp), before)

    def test_legacy_snapshot_starts_primed_without_adding_fuel(self):
        gp = self.race()
        for _ in range(536):
            gp.step()
        data = snapshot(gp)
        del data["delivery"]
        other = self.race()
        restore(other, json.loads(json.dumps(data)))
        self.assertEqual(data, snapshot(other))
        self.assertEqual(other.cars[1].delivery.power, 1)
        self.assertEqual(gp.stints[1].fuel, other.stints[1].fuel)

    def test_pump_repair_does_not_refuel_or_repair_oil_system(self):
        gp = self.race()
        self.assertTrue(valid_work(("Engine", JOB)))
        self.assertFalse(valid_work((JOB, JOB)))
        self.assertEqual(repair_time((JOB, "Pump")), 20)
        d = gp.cars[0].delivery
        d.wear, d.reserve_wear = 0.88, 0.25
        gp.cars[0].lube.pump_wear = 0.21
        gp.health[0].service(gp.cars[0], ("Engine",), False, 0)
        self.assertEqual(d.wear, 0.88)
        before = gp.stints[0].fuel
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=(JOB,))])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        stop = gp.pits.visits[0]
        self.assertEqual(stop.repair_seconds, 8)
        gp.race.elapsed = ENTRY + stop.service - 0.1
        gp.pits.tick()
        self.assertEqual(d.wear, 0.88)
        gp.race.elapsed += 0.2
        gp.pits.tick()
        self.assertEqual(d.config, STOCK)
        self.assertEqual(gp.stints[0].fuel, before)
        self.assertEqual(gp.cars[0].lube.pump_wear, 0.21)

    def test_both_pumps_failed_retires_only_one_car(self):
        gp = self.race()
        d = gp.cars[1].delivery
        d.wear = d.reserve_wear = 1
        for _ in range(510):
            gp.step()
        self.assertIn(1, gp.race.retired)
        self.assertEqual(gp.reasons[1], "Fuel pump failure")
        self.assertIn(0, gp.race.active)
        self.assertGreater(gp.stints[1].fuel, 0)

    def test_rival_pump_swap_and_repair_order(self):
        gp = self.race()
        d = gp.cars[3].delivery
        self.assertEqual(d.mode, 1)
        d.wear = 0.95
        for _ in range(880):
            gp.step()
        self.assertTrue(d.backup)
        gp.race.timers[3].laps = 1
        gp.pits.crossing(3)
        self.assertIn(JOB, gp.pits.visits[3].stop.repairs)


class FuelOrders(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_switch_now_book_cancel_move_and_commit_preserving_later_fuel(self):
        self.click("sky-dry")
        self.click("reliability-trial")
        self.click("lights")
        gp = self.d.gp
        planned = Stop(3, 1, 13)
        gp.pits.schedule(1, [planned])
        self.app.key(pg.K_F1)
        self.click("delivery-reserve-1")
        self.assertTrue(gp.cars[1].delivery.backup)
        self.assertFalse(gp.cars[0].delivery.backup)
        self.click("delivery-pump-1")
        self.assertEqual(self.d.editor.selected.repairs, (JOB,))
        self.click("discard")
        self.assertEqual(gp.pits.plans[1], [planned])
        self.app.key(pg.K_F1)
        self.click("delivery-pump-1")
        self.click("fix-now")
        self.click("commit")
        self.assertEqual(gp.pits.plans[1], [Stop(1, None, 0, repairs=(JOB,)), planned])
        self.assertFalse(any(JOB in row.repairs for row in gp.pits.plans[0]))

    def test_live_combustion_telemetry_reports_starvation_and_recovers(self):
        self.click("sky-dry")
        self.click("lights")
        car = self.d.gp.cars[0]
        normal = reading(self.d, 0)
        car.delivery.starvation = 0.20
        lean = reading(self.d, 0)
        self.assertGreater(lean.afr, normal.afr)
        self.assertLess(lean.power, normal.power)
        self.assertGreater(lean.heat, normal.heat)
        car.delivery.starvation = 1
        cut = reading(self.d, 0)
        self.assertEqual((cut.fuel, cut.power, cut.heat), (0, 0, 0))
        self.app.key(pg.K_F9)
        self.app.draw()
        car.delivery.starvation = 0
        self.assertEqual(reading(self.d, 0), normal)

    def test_pump_wear_is_car_specific_and_the_grid_locks_hardware(self):
        w = self.d
        fuel_service.order(w, 0, "collector")
        w.weekend.briefing(True)
        w.weekend.start()
        run = w.weekend.run
        run.cars[0].delivery.wear = 0.48
        run.cars[1].delivery.reserve_wear = 0.17
        run.active.clear()
        w.weekend._classify()
        self.assertEqual(w.fuel_setup, ((2, 0, 0.48, 0), (0, 0, 0, 0.17)))
        w.entry_sheet()
        self.assertFalse(fuel_service.available(w, 0, "plain"))
        self.assertTrue(fuel_service.available(w, 0, "auto"))
        fuel_service.order(w, 0, "auto")
        w.start()
        self.assertEqual(w.gp.cars[0].delivery.config, (2, 1, 0.48, 0))
        self.assertEqual(w.gp.cars[1].delivery.config, (0, 0, 0, 0.17))
