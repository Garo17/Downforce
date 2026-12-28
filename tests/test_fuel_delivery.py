"""Reproduce a lateral surge, lost feed, recovery and pump failover."""

import json
import unittest

from downforce.fuel_delivery import STOCK, Delivery, read_setup
from downforce.ignition import COUNTS, Ignition
from downforce.internals import EngineInternals
from downforce.stint import Stint
from downforce.vehicle import Car


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.car = car = Car(0, 0, 0)
        car.ignition = Ignition(12)
        car.internals = EngineInternals()
        car.rpm = car.REDLINE_RPM * 0.95
        car.gear = 3

    def run_for(self, d, secs, fuel=0.6, gas=0.96, mix=1, failures=True):
        self.car.delivery = d
        for _ in range(round(secs * 120)):
            d.advance(self.car, fuel, gas, mix, 21, failures)
        return d

    def test_tank_baffles_and_collector_trade_mass_for_surge_protection(self):
        self.car._lat_g = 1.5
        plain, baffled, collector = states = [
            self.run_for(Delivery(tank=t), 1.8, 0.03) for t in range(3)
        ]
        self.assertLess(plain.side, baffled.side)
        self.assertEqual(plain.power, 0)
        self.assertLess(plain.power, baffled.power)
        self.assertLess(baffled.power, collector.power)
        self.assertEqual(collector.power, 1)
        self.assertLess(collector.collector, 0.65)
        self.assertEqual(collector.pickup, 0)
        self.run_for(collector, 3, 0.03)
        self.assertEqual(collector.power, 0)
        self.assertEqual(self.run_for(Delivery(), 4, 0.6).peak, 0)
        st = Stint(1, 1)
        masses = []
        for d in states:
            self.car.delivery = d
            st.apply(self.car)
            masses.append(self.car.MASS)
        self.assertEqual([m - masses[0] for m in masses], [0, 2, 4])

    def test_braking_rebound_and_recovery_on_the_straight(self):
        self.car._long_g = -1.8
        d = self.run_for(Delivery(), 1, 0.027)
        self.assertGreater(d.fore, 0.80)
        self.assertLess(d.pressure, 0.2)
        self.assertTrue(d.cut_mask)
        self.car._long_g = 0
        self.run_for(d, 2, 0.027)
        self.assertAlmostEqual(d.pressure, d.target)
        self.assertEqual((d.starvation, d.cut_mask), (0, 0))
        self.assertGreater(d.peak, 0.90)
        self.car._long_g = 1.8
        self.run_for(d, 0.5, 0.027)
        self.assertLess(d.fore, 0)
        self.assertEqual(d.pickup, 1)

    def test_pumps_share_a_pickup_and_auto_does_not_misdiagnose_surge(self):
        self.car._lat_g = 1.6
        d = self.run_for(Delivery(mode=1), 2, 0.03)
        self.assertFalse(d.backup)
        self.assertGreater(d.cavitation, 0.9)
        d.select(2)
        self.run_for(d, 1, 0.03)
        self.assertTrue(d.backup)
        self.assertEqual(d.power, 0)
        self.assertGreater(d.reserve_wear, 0)
        d.service()
        self.assertEqual(d.config, (0, 2, 0, 0))
        self.assertEqual(d.collector, 0)
        self.assertEqual(d.starvation, 1)

    def test_pressure_switch_uses_delay_and_only_running_unit_wears(self):
        d = self.run_for(Delivery(mode=1, wear=0.91), 0.20)
        self.assertFalse(d.backup)
        self.assertLess(d.power, 0.5)
        old = d.wear
        self.run_for(d, 1)
        self.assertTrue(d.backup)
        self.assertEqual(d.power, 1)
        self.assertEqual(d.wear, old)
        self.assertGreater(d.reserve_wear, 0)
        d.select(0)
        self.run_for(d, 1)
        self.assertFalse(d.backup)
        self.assertLess(d.power, 0.5)
        self.car.rpm = 0.45 * self.car.REDLINE_RPM
        self.run_for(d, 1, gas=0, mix=0.89)
        self.assertEqual(d.power, 1)

    def test_stopped_main_can_be_rescued_and_failed_pair_is_terminal(self):
        d = self.run_for(Delivery(wear=1), 1)
        self.assertFalse(d.running)
        self.assertEqual(d.power, 0)
        self.assertEqual(d.failure, "")
        self.assertIn("F1", d.message())
        d.select(2)
        self.run_for(d, 1)
        self.assertTrue(d.running)
        self.assertEqual(d.power, 1)
        d.reserve_wear = 1
        self.run_for(d, 1)
        self.assertEqual(d.failure, "Fuel pump failure")

    def test_drive_and_cylinder_cuts_follow_supply_without_misfire_wear(self):
        car = self.car
        self.run_for(Delivery(), 1)
        healthy = car._drive(1 / 120, 32, 1)
        self.assertGreater(healthy, 0)
        for count in COUNTS:
            car.ignition = Ignition(count)
            d = self.run_for(Delivery(wear=1), 1)
            self.assertEqual(d.cut_mask, (1 << count) - 1)
            self.assertEqual(car._drive(1 / 120, 32, 1), 0)
            self.assertEqual(car.ignition.miss_mask, 0)
        d.select(2)
        self.run_for(d, 1)
        self.assertAlmostEqual(car._drive(1 / 120, 32, 1), healthy)

    def test_no_failures_still_models_surge_but_never_wears_pumps(self):
        self.car._lat_g = -1.6
        d = self.run_for(Delivery(), 2, 0.02, failures=False)
        self.assertEqual(d.config, STOCK)
        self.assertGreater(d.side, 0.7)
        self.assertGreater(d.starvation, 0.99)

    def test_setup_and_telemetry_round_trip_and_bad_values(self):
        self.car._lat_g = 0.7
        d = self.run_for(Delivery(tank=1, mode=1, wear=0.91), 0.17, 0.031)
        other = Delivery.from_dict(json.loads(json.dumps(d.to_dict())))
        self.run_for(d, 0.62)
        self.run_for(other, 0.62)
        self.assertEqual(d, other)
        for k, value in (("side", float("nan")), ("mode", True), ("target", 0), ("tank", 3),
                         ("pressure", 7), ("wear", -1), ("cut_mask", 65536), ("tick", 2.0)):
            with self.subTest(key=k), self.assertRaises(ValueError):
                Delivery.from_dict({**d.to_dict(), k: value})
        for item in (None, [], [STOCK], [STOCK, (1, False, 0, 0)], [(2, 1, 0, 1.1), STOCK]):
            with self.assertRaises(ValueError):
                read_setup(item)
