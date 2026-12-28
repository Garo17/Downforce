"""Spark hardware belongs to the serial. Race telemetry is reproducible."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce import ignition_service
from downforce.damage import repair_time, valid_work
from downforce.engine_pool import BUDGET, MINUTES, EnginePool
from downforce.engine_specs import ENGINES
from downforce.engine_store import EngineStore
from downforce.grand_prix import GrandPrix
from downforce.ignition import Ignition
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track


class RaceIgnitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def test_grade_and_wear_follow_the_serial_and_spend_shared_workshop_time(self):
        pool = EnginePool()
        w = SimpleNamespace(phase="entry", engines=pool, tyre_run=None, team_engine=ENGINES["H16"])
        ignition_service.order(w, 0, "cold")
        s = pool.current(0).ignition
        self.assertEqual((s.count, s.grade), (16, 0))
        self.assertEqual((pool.funds[0], pool.minutes[0]), (BUDGET - 300, MINUTES - 10))
        s.plugs[10].wear = 0.72
        s.distributor = 0.1
        # The limited F8 hardware list should still have a valid selection.
        store = EngineStore(w)
        self.assertEqual(store.part, "Engine")
        pool.work(0, 1, "Fit")
        self.assertEqual(ignition_service.state(w, 0).grade, 1)
        pool.work(0, 0, "Fit")
        self.assertIs(ignition_service.state(w, 0), s)
        ignition_service.order(w, 0, "electrics")
        self.assertEqual(s.distributor, 0)
        self.assertEqual(s.plugs[10].wear, 0.72)
        pool.minutes[0] = 9
        before = pool.to_dict()
        ignition_service.order(w, 0, "plugs")
        self.assertEqual(pool.to_dict(), before)
        self.assertFalse(ignition_service.available(w, 1, "hot"))

    def test_session_boundary_cools_the_same_plugs_and_preserves_prior_results(self):
        pool = EnginePool()
        pool.current(0).ignition = s = Ignition(4, 2)
        s.plugs[3].wear, s.plugs[3].temp = 0.92, 743
        race = GrandPrix(self.practice, 3, 7, engines=pool, team_engine=ENGINES["I4"])
        timed = TimedRun(self.practice, 7, True, engines=pool, team_engine=ENGINES["I4"])
        for run in (race, timed):
            spark = run.cars[0].ignition
            self.assertIs(spark, run.engines.current(0).ignition)
            self.assertEqual((spark.count, spark.grade), (4, 2))
            self.assertEqual(spark.plugs[3].temp, 280)
            self.assertEqual(spark.plugs[3].wear, 0.92)
            spark.service(("Plugs",))
        self.assertEqual(s.plugs[3].temp, 743)
        self.assertEqual(s.plugs[3].wear, 0.92)

    def test_mid_race_fault_and_service_draft_round_trip(self):
        for pool in (EnginePool(), None):
            gp = GrandPrix(self.practice, 3, 14, engines=pool)
            gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Plugs",))])
            gp.cars[0].ignition.plugs[1].wear = 0.86
            for _ in range(710):
                gp.step()
            other = GrandPrix(self.practice, 3, 14, engines=pool)
            restore(other, json.loads(json.dumps(snapshot(gp))))
            self.assertGreater(other.cars[0].ignition.plugs[1].misses, 0)
            for _ in range(200):
                gp.step()
                other.step()
            self.assertEqual(snapshot(gp), snapshot(other))
            self.assertEqual(other.cars[0].ignition.power, gp.cars[0].ignition.power)
            if pool:
                self.assertIs(other.cars[0].ignition, other.engines.current(0).ignition)

    def test_corrupt_spark_checkpoint_is_rejected_before_mutation(self):
        gp = GrandPrix(self.practice, 3, 14, engines=EnginePool())
        gp.cars[0].ignition.plugs[1].wear = 0.9
        before = snapshot(gp)
        bad = json.loads(json.dumps(before))
        bad["engine_pool"]["units"][0][0]["ignition"] = Ignition(6).to_dict()
        with self.assertRaises(ValueError):
            restore(gp, bad)
        self.assertEqual(snapshot(gp), before)

    def test_replacing_a_plug_does_not_repair_electrical_or_mechanical_wear(self):
        gp = GrandPrix(self.practice, 3, 14, engines=EnginePool())
        car, health = gp.cars[0], gp.health[0]
        s = car.ignition
        car.internals.damage("Pistons", 0.45)
        s.coil = 0.7
        s.plugs[1].wear = 1
        s.plugs[1].damage = 0.45
        health.service(car, ("Plugs",), False, 1)
        self.assertEqual(s.plugs[1].wear, 0)
        self.assertEqual(s.plugs[1].damage, 0.45)
        self.assertEqual(car.internals.wear["Pistons"], 0.45)
        self.assertEqual(s.coil, 0.7)
        health.service(car, ("Electrics", "Pistons"), False, 2)
        self.assertEqual((s.plugs[1].damage, s.coil, car.internals.wear["Pistons"]), (0, 0, 0))
        self.assertEqual(repair_time(("Plugs", "Electrics")), 16)
        self.assertFalse(valid_work(("Engine", "Plugs")))
        self.assertFalse(valid_work(("Engine", "Electrics")))

    def test_failures_off_and_complete_ignition_failure(self):
        gp = GrandPrix(self.practice, 3, 54, reliability="off", engines=EnginePool())
        for _ in range(500):
            gp.step()
        self.assertFalse(any(c.ignition.recorded for c in gp.cars))
        live = GrandPrix(self.practice, 3, 54, engines=EnginePool())
        live.cars[0].ignition.coil = 1
        for _ in range(480):
            live.step()
        self.assertEqual(live.reasons[0], "Ignition failure")
        self.assertIn(0, live.race.retired)
        self.assertIn(1, live.race.active)
