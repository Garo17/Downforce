"""Engine condition follows all six cars through the manager weekend and pit clock."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from downforce.grand_prix import GrandPrix
from downforce.internals import FAILURES
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track


class InternalWeekend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def race(self, mode="normal"):
        return GrandPrix(self.practice, 3, 1967, reliability=mode)

    def test_specific_reasons_and_no_points(self):
        gp = self.race()
        for car, part in zip(gp.cars, FAILURES, strict=True):
            car.internals.damage(part, 1.0)
        gp.reliability.advance(range(6))
        self.assertTrue(gp.race.done)
        self.assertEqual(gp.reasons, list(FAILURES.values()))
        self.assertFalse(any(gp.points(i) for i in range(6)))
        self.assertTrue(all(h.damage["Engine"] == 1 for h in gp.health))

    def test_timed_laps_stop_on_the_correct_part(self):
        for qualifying in (False, True):
            run = TimedRun(self.practice, 1967, qualifying)
            run.step()
            i = next(iter(run.active))
            run.cars[i].internals.damage("Rods", 1)
            for _ in range(12):
                run.step()
            self.assertEqual((run.status[i], run.reasons[i]), ("STOP", "Thrown rod"))
            self.assertFalse(run.times[i])

    def test_worn_rings_and_gasket_cost_fluids_and_raise_heat(self):
        gp = self.race()
        worn, sound = gp.cars[:2]
        for car in (worn, sound):
            car.rpm, car.clutch.throttle = 8300, 0.75
        worn.internals.damage("Rings", 0.7)
        worn.internals.damage("Head gasket", 0.7)
        for _ in range(10):
            gp._temperature()
        self.assertLess(worn.lube.litres, sound.lube.litres)
        self.assertLess(worn.thermal.level, sound.thermal.level)
        self.assertGreater(worn.thermal.coolant, sound.thermal.coolant)
        self.assertLess(worn.internals.power, sound.internals.power)

    def test_wear_threshold_alerts_once_and_damage_switch_blocks_wear(self):
        gp = self.race()
        car = gp.cars[0]
        car.rpm, car.clutch.throttle = 8300, 0.75
        gp.auto_pause = True
        for threshold in (0.30, 0.65):
            car.internals.wear["Valves"] = threshold - 0.00000001
            gp._temperature()
            self.assertTrue(gp.alert)
            gp.alert = False
            gp._temperature()
            self.assertFalse(gp.alert)
        gp = self.race("off")
        gp.cars[0].rpm = 12000
        gp._temperature()
        self.assertFalse(any(c.internals.severity for c in gp.cars))

    def test_shared_supplier_defect_can_be_prevented_on_the_second_car(self):
        gp = self.race("trial")
        a, b = gp.health[:2]
        a.damage["Engine"] = 0.12
        a.fault.stress = 1
        gp.reliability.advance([0])
        self.assertEqual((a.engine_defect, b.engine_defect), ("Valves", "Valves"))
        self.assertGreaterEqual(gp.cars[0].internals.wear["Valves"], 0.34)
        self.assertEqual(gp.cars[1].internals.wear["Valves"], 0)
        block = a.damage["Engine"] - a.defect_share
        self.assertGreaterEqual(block, 0.12 - 1e-10)
        twin = self.race("trial")
        restore(twin, snapshot(gp))
        for i in range(2):
            twin.health[i].service(twin.cars[i], ("Valves",), False, 1)
            self.assertIsNone(twin.health[i].fault)
        self.assertAlmostEqual(twin.health[0].damage["Engine"], block)

    def test_selective_service_runs_on_pit_clock_and_preserves_independent_wear(self):
        gp = self.race()
        car = gp.cars[0]
        car.internals.damage("Pistons", 0.4)
        car.internals.damage("Valves", 0.68)
        car.lube.bearing_wear, car.lube.pump_wear = 0.42, 0.27
        for jobs in (("Engine", "Bearings"), ("Engine", "Rings"), ("Rods", "Rods")):
            with self.assertRaises(ValueError):
                gp.pits.schedule(0, [Stop(1, None, 0, repairs=jobs)])
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Valves", "Bearings"))])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        v = gp.pits.visits[0]
        self.assertEqual(v.repair_seconds, 13)
        gp.race.elapsed = v.arrived + ENTRY + v.wait + v.service - 0.05
        gp.pits.tick()
        self.assertEqual(car.internals.wear["Valves"], 0.68)
        gp.race.elapsed += 0.1
        gp.pits.tick()
        self.assertEqual((car.internals.wear["Valves"], car.lube.bearing_wear), (0, 0))
        self.assertEqual(car.internals.wear["Pistons"], 0.4)
        gp.health[0].service(car, ("Engine",), False, 2)
        self.assertEqual(car.internals.severity, 0)
        self.assertEqual(car.lube.pump_wear, 0.27)

    def test_rival_backs_off_and_compares_repair_times(self):
        gp = self.race()
        for i in (2, 4):
            gp.cars[i].internals.damage("Rings", 0.70)
            gp.race.timers[i].laps = 1
        gp.cars[4].internals.damage("Rods", 0.7)
        gp._orders()
        self.assertTrue(gp.cars[2].lube.save)
        for i in (2, 4):
            gp.pits.crossing(i)
        self.assertEqual(gp.pits.visits[2].stop.repairs, ("Rings",))
        self.assertEqual(gp.pits.visits[4].stop.repairs, ("Engine",))

    def test_save_preserves_engine_damage_repairs_and_timing(self):
        gp = self.race()
        for _ in range(474):
            gp.step()
        gp.cars[0].internals.damage("Crankshaft", 0.52, "Journal wear")
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Crankshaft",))])
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        twin = self.race()
        restore(twin, saved)
        self.assertEqual(snapshot(twin), saved)
        for _ in range(119):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(gp))

    def test_bad_checkpoint_rejected_atomically_and_old_damage_migrates(self):
        gp = self.race()
        gp.health[0].damage["Engine"] = 0.55
        gp.cars[0].lube.bearing_wear = 0.46
        data = snapshot(gp)
        for edit in (
            lambda engines: engines.pop(),
            lambda engines: engines[-1].update(defect_share=0.5),
            lambda engines: engines[-1]["state"]["wear"].update(Rods=float("nan")),
            lambda engines: engines[-1]["state"].update(failure="Dropped valve"),
        ):
            bad = deepcopy(data)
            edit(bad["internals"])
            with self.assertRaises(ValueError):
                restore(gp, bad)
            self.assertEqual(snapshot(gp), data)
        data.pop("internals")
        twin = self.race()
        restore(twin, data)
        car = twin.cars[0]
        self.assertEqual(car.lube.bearing_wear, 0.46)
        self.assertGreater(car.internals.severity, 0)
        self.assertEqual(car.internals.power, 1.0)
        self.assertEqual(twin.health[0].damage["Engine"], 0.55)
