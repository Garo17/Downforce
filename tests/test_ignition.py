"""Deterministic plug life, misfires and their effect on the rest of the engine."""

import json
import unittest
from itertools import product

from downforce.combustion import solve
from downforce.cooling import Cooling
from downforce.engine_pool import EnginePool
from downforce.engine_specs import SPECS
from downforce.engine_tuning import Tune
from downforce.ignition import Ignition, cylinders
from downforce.internals import EngineInternals
from downforce.vehicle import Car


def rig(count=12, grade=1):
    c = Car(0, 0, 0)
    c.clutch, c.gear = None, 4
    c.ignition, c.thermal, c.internals = Ignition(count, grade), Cooling(), EngineInternals()
    c.rpm = 9200
    return c


class IgnitionTests(unittest.TestCase):
    def test_layout_and_single_dead_cylinder_change_actual_torque(self):
        for spec in SPECS:
            with self.subTest(spec=spec.code):
                c = rig()
                c.fit_engine(spec)
                count = cylinders(c, 2)
                self.assertEqual(count, spec.cylinders)
                c.ignition = s = Ignition(count)
                speed = c.REDLINE_SPEED[4] * 0.87
                full = c._drive(1 / 120, speed, 1)
                s.plugs[-1].wear = 1
                s.step(c, 0.1, 1, 1)
                self.assertEqual(s.miss_mask, 1 << (count - 1))
                self.assertFalse(s.failure)
                self.assertAlmostEqual(c._drive(1 / 120, speed, 1) / full, (count - 1) / count)
                self.assertGreater(s.plugs[-1].misses, 0)
                self.assertFalse(s.plugs[0].misses)
                s.service(("Plugs",))
                self.assertEqual(s.power, 1)

    def test_cold_rich_running_fouls_and_hot_clean_running_burns_deposits(self):
        c = rig(6, 0)
        s = c.ignition
        c.rpm = c.IDLE_RPM
        for _ in range(900):
            s.step(c, 0.1, 2, 0, 3)
        soot = max(p.fouling for p in s.plugs)
        self.assertGreater(soot, 0.5)
        self.assertGreater(sum(p.misses for p in s.plugs), 0)
        c.rpm = 9800
        for _ in range(900):
            s.step(c, 0.1, 1, 1, 3)
        self.assertLess(max(p.fouling for p in s.plugs), soot)
        self.assertEqual(s.power, 1)

    def test_progressive_preignition_on_hot_plugs_and_cooling_with_cold_plugs(self):
        hot, cold = rig(8, 2), rig(8, 0)
        for c in (hot, cold):
            c.rpm, c.thermal.coolant = 10200, 105
            c.engine_tune = Tune(mixture=-2)
            for _ in range(150):
                c.ignition.step(c, 0.1, 0, 1)
        self.assertTrue(any(p.preignition for p in hot.ignition.plugs))
        self.assertFalse(any(p.preignition for p in cold.ignition.plugs))
        self.assertGreater(hot.internals.wear["Pistons"], cold.internals.wear["Pistons"])
        self.assertEqual(hot.internals.cause["Rings"], "Pre-ignition")
        damage = [p.damage for p in hot.ignition.plugs]
        hot.ignition.service(("Plugs",))
        self.assertEqual([p.damage for p in hot.ignition.plugs], damage)
        hot.ignition.service(("Pistons",))
        self.assertFalse(any(p.damage for p in hot.ignition.plugs))

    def test_detonation_loads_seals_and_pistons_and_responds_to_timing(self):
        c = rig()
        c.combustion = solve(9200, 10500, 1, 1, 98, 1, -2, 2)
        for _ in range(50):
            c.ignition.step(c, 0.1, 1, 1)
        self.assertGreater(c.ignition.plugs[0].knock, 0.3)
        for part in ("Rings", "Head gasket", "Pistons"):
            self.assertGreater(c.internals.wear[part], 0)
            self.assertEqual(c.internals.cause[part], "Detonation")
        before = c.internals.wear.copy()
        c.combustion = solve(9200, 10500, 1, 1, 98, 1, 0, -1)
        c.ignition.step(c, 0.1, 1, 1)
        self.assertEqual(c.internals.wear, before)
        self.assertEqual(c.ignition.warning, 0)

    def test_coil_distributor_and_leads_are_independent_of_plugs(self):
        for name in ("coil", "distributor", "wiring"):
            c = rig()
            s = c.ignition
            s.plugs[3].wear = 0.40
            setattr(s, name, 1.0)
            s.step(c, 0.1, 1, 1, 7)
            self.assertEqual(s.miss_mask.bit_count(), 2 if name == "wiring" else s.count)
            self.assertEqual(bool(s.failure), name != "wiring")
            s.service(("Electrics",))
            self.assertGreater(s.plugs[3].wear, 0.40)
            self.assertEqual((s.power, s.electrics, s.miss_mask), (1, 0, 0))

    def test_serialization_is_strict_and_intermittent_misses_replay(self):
        c = rig(16)
        s = c.ignition
        s.plugs[3].wear = 0.86
        s.step(c, 0.1, 1, 0.88, 7)
        raw = json.loads(json.dumps(s.to_dict()))
        twin = Ignition.from_dict(raw)
        masks = set()
        for _ in range(120):
            for system in (s, twin):
                system.step(c, 0.1, 1, 0.88, 7)
            self.assertEqual(s.miss_mask, twin.miss_mask)
            masks.add(s.miss_mask)
        self.assertEqual(masks, {0, 8})
        self.assertEqual(s.to_dict(), twin.to_dict())
        for key, value in (("coil", True), ("grade", 3), ("tick", -1), ("plugs", []),
                           ("miss_mask", 1 << 16), ("wiring", float("nan")), ("extra", 2)):
            with self.assertRaises(ValueError):
                Ignition.from_dict({**raw, key: value})
        for name, value in product(("misses", "wear", "temp"), (-1, False, None)):
            raw = s.to_dict()
            raw["plugs"][2][name] = value
            with self.assertRaises(ValueError):
                Ignition.from_dict(raw)

    def test_parked_car_and_complete_rebuild(self):
        c = rig()
        pool = EnginePool()
        u = pool.current(0)
        u.ignition = s = c.ignition
        s.coil = 1
        s.step(c, 0.1, 1, 1)
        c.rpm = 0
        before = s.to_dict()
        s.step(c, 1, 1, 1)
        self.assertEqual(s.to_dict(), before)
        other = EnginePool.from_dict(pool.to_dict())
        self.assertEqual(other.current(0).failure, "Ignition failure")
        other.work(0, 0, "Engine")
        self.assertFalse(other.current(0).failure)
        self.assertEqual(other.current(0).ignition.power, 1)
        self.assertEqual(u.ignition.coil, 1)
