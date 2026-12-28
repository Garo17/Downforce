"""Internal wear rates, external stress inputs, failure identity and parts service."""

import json
import unittest

from downforce.internals import CRITICAL, FAILURES, PARTS, WARN, EngineInternals
from downforce.neural import DT
from tools.benchmark_internals import rig, run


class LoadTests(unittest.TestCase):
    def test_standard_sprint_is_repeatable_and_keeps_full_power(self):
        normal = run(rig(), 120)
        self.assertEqual(normal.to_dict(), run(rig(), 120).to_dict())
        self.assertEqual(tuple(normal.wear), PARTS)
        self.assertTrue(all(0 < value < WARN for value in normal.wear.values()))
        self.assertEqual(normal.power, 1)
        self.assertEqual((normal.heat, normal.oil_burn, normal.coolant_loss), (0, 0, 0))
        self.assertFalse(normal.failure)

    def test_steady_revs_and_a_wheel_driven_over_rev_are_different(self):
        normal = run(rig(), 60)
        fast = run(rig(rpm=0.98), 60)
        for part in ("Valves", "Rods"):
            self.assertGreater(fast.wear[part], 2 * normal.wear[part])
            self.assertEqual(fast.cause[part], "High revs")
        car = rig(rpm=1.095)
        brief = run(car, 0.1, throttle=0)
        self.assertLess(brief.severity, WARN)
        failure = run(car, 10, throttle=0)
        self.assertEqual(failure.failure, "Dropped valve")
        self.assertEqual(failure.cause["Valves"], "Valve float")
        self.assertGreater(failure.wear["Rods"], normal.wear["Rods"])
        self.assertEqual(failure.power, 0)
        frozen = failure.to_dict()
        self.assertEqual(run(car, 3).to_dict(), frozen)

    def test_turbo_pressure_and_driver_commands(self):
        normal = run(rig(), 90)
        boosted = run(rig(boost=2.4), 90)
        fragile = rig(boost=2.4)
        fragile.turbo.fatigue = 1.2
        early = run(fragile, 90)
        for part in ("Rods", "Crankshaft", "Head gasket"):
            self.assertGreater(boosted.wear[part], normal.wear[part])
            self.assertGreater(early.wear[part], boosted.wear[part])
        save = run(rig(boost=2.4), 90, pace=0)
        push = run(rig(boost=2.4), 90, pace=2)
        self.assertLess(save.wear["Rods"], boosted.wear["Rods"])
        self.assertGreater(push.wear["Rods"], boosted.wear["Rods"])
        self.assertGreater(run(rig(), 90, mixture=2).wear["Rings"], normal.wear["Rings"])

    def test_heat_lean_mix_and_leaking_gasket(self):
        normal_mix = run(rig(coolant=118), 30)
        car = rig(coolant=118)
        lean = run(car, 30, mixture=0)
        self.assertGreater(lean.wear["Pistons"], normal_mix.wear["Pistons"])
        self.assertEqual(lean.worst, "Head gasket")
        self.assertGreater(lean.coolant_loss, 0)
        self.assertGreater(lean.heat, 0)
        self.assertLess(lean.power, 1)
        self.assertEqual(run(car, 40, mixture=0).failure, "Blown head gasket")

    def test_starvation_cold_flow_and_bearings(self):
        healthy = run(rig(), 15)
        dry = rig(starvation=1)
        scored = run(dry, 15)
        self.assertEqual(scored.worst, "Crankshaft")
        self.assertEqual(scored.cause["Pistons"], "Bore scuffing")
        self.assertGreater(scored.wear["Pistons"], WARN)
        self.assertGreater(scored.wear["Rings"], healthy.wear["Rings"])
        self.assertEqual(dry.lube.bearing_wear, 0)
        cold = rig(oil=30)
        cold.lube.cold = 0.9
        self.assertGreater(run(cold, 15).wear["Rings"], healthy.wear["Rings"])
        self.assertGreater(run(rig(oil=140), 15).wear["Pistons"], healthy.wear["Pistons"])
        loose = rig()
        loose.lube.bearing_wear = 0.85
        self.assertGreater(run(loose, 15).wear["Crankshaft"], healthy.wear["Crankshaft"])
        self.assertEqual(loose.lube.bearing_wear, 0.85)

    def test_stalls_pits_and_mechanical_failures_off(self):
        car = rig(rpm=1.1, boost=2.0)
        self.assertEqual(run(car, 15, failures=False).severity, 0)
        car.clutch.stalled = True
        self.assertEqual(run(car, 15).severity, 0)
        car.clutch.stalled = False
        self.assertLess(run(car, 15, in_pit=True).severity, 0.001)
        before = car.internals.to_dict()
        car.rpm = 0
        self.assertEqual(run(car, 5).to_dict(), before)

    def test_vehicle_multiplies_only_positive_drive_once(self):
        def force(wear, throttle):
            car = rig()
            car.clutch = None
            car.internals.damage("Rings", wear)
            return car._drive(DT, 20, throttle)

        engine = EngineInternals()
        engine.damage("Rings", CRITICAL)
        self.assertAlmostEqual(force(CRITICAL, 1), force(0, 1) * engine.power)
        self.assertEqual(force(WARN, 1), force(0, 1))
        self.assertEqual(force(1, 1), 0)
        self.assertEqual(force(CRITICAL, 0), force(0, 0))


class ServiceTests(unittest.TestCase):
    def test_component_failure_and_selective_service(self):
        self.assertEqual(len(set(FAILURES.values())), 6)
        for part in PARTS:
            with self.subTest(part=part):
                car = rig()
                engine = car.internals
                engine.damage(part, 0.999999, "Supplier fault")
                self.assertEqual(engine.worst, part)
                self.assertGreater(engine.power, 0)
                self.assertEqual(run(car, 1).failure, FAILURES[part])
                self.assertEqual(engine.power, 0)
                engine.service(("Oil", "Bearings"))
                self.assertEqual(engine.failure, FAILURES[part])
                engine.service((part,))
                self.assertEqual(engine.wear[part], 0)
                self.assertEqual(engine.cause[part], "")
                self.assertEqual(engine.power, 1)
                self.assertFalse(engine.failure)

    def test_new_rings_stop_excess_oil_burn_without_fixing_other_wear(self):
        engine = EngineInternals()
        engine.damage("Head gasket", 0.44)
        engine.damage("Rings", 0.84)
        leak, power = engine.coolant_loss, engine.power
        self.assertGreater(engine.oil_burn, 0)
        engine.service(("Rings",))
        self.assertEqual(engine.oil_burn, 0)
        self.assertEqual(engine.coolant_loss, leak)
        self.assertGreater(engine.power, power)
        self.assertLess(engine.power, 1)
        self.assertEqual(engine.worst, "Head gasket")
        engine.service(("Engine",))
        self.assertEqual(engine.to_dict(), EngineInternals().to_dict())

    def test_legacy_pre_wear_preserves_nominal_power(self):
        for damage in (0, 0.55, 1):
            engine = EngineInternals.from_legacy(damage)
            self.assertAlmostEqual(engine.severity, 0.27 * damage)
            self.assertEqual(engine.power, 1)
        for invalid in (None, -1, 1.1, False, float("nan")):
            with self.assertRaises(ValueError):
                EngineInternals.from_legacy(invalid)

    def test_snapshot_is_independent_and_resumes_exactly(self):
        original = rig(rpm=1.095)
        raw = json.loads(json.dumps(run(original, 3).to_dict(), allow_nan=False))
        copy = rig(rpm=1.095)
        copy.internals = EngineInternals.from_dict(raw)
        baseline = copy.internals.to_dict()
        self.assertEqual(run(original, 5).to_dict(), run(copy, 5).to_dict())
        self.assertEqual(raw, baseline)
        failed = copy.internals.to_dict()
        self.assertEqual(EngineInternals.from_dict(failed).to_dict(), failed)

    def test_invalid_or_contradictory_snapshots_rejected(self):
        state = EngineInternals().to_dict()
        for bad in (None, {}, dict(state, extra=1), dict(state, failure="Thrown rod"),
                    dict(state, cause=[]), dict(state, wear={})):
            with self.assertRaises(ValueError):
                EngineInternals.from_dict(bad)
        for field, values in (
            ("wear", (-0.01, 1.01, 1, "0", False, float("nan"), float("inf"))),
            ("cause", (0, None, "x" * 33, "Invalid\nline")),
        ):
            for value in values:
                bad = EngineInternals().to_dict()
                bad[field]["Valves"] = value
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    EngineInternals.from_dict(bad)
