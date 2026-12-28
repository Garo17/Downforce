"""Bench checks for the charging circuit, including its three consumers."""

import json
import unittest

from downforce.clutch import Clutch
from downforce.cooling import Cooling
from downforce.electrical import STOCK, Electrical, read_setup
from downforce.fuel_delivery import Delivery
from downforce.ignition import Ignition
from downforce.internals import EngineInternals
from downforce.vehicle import Car


class CircuitTests(unittest.TestCase):
    def setUp(self):
        self.car = car = Car(0, 0, 0)
        car.ignition, car.internals = Ignition(12), EngineInternals()
        car.delivery, car.thermal, car.clutch = Delivery(), Cooling(), Clutch()
        car.gear, car.rpm = 3, 8400
        car.electrical = self.bus = Electrical()

    def sample(self, ticks=1, **kwargs):
        for _ in range(ticks):
            self.bus.step(self.car, 0.1, 0.9, 22, **kwargs)

    def test_charge_balance_idle_recovery_and_full_pack(self):
        b = self.bus
        self.sample()
        self.assertEqual(b.charge, 1)
        self.assertEqual(b.load, b.output)
        self.assertIsNone(b.minutes)
        self.sample(in_pit=True)
        self.assertLess(b.output, b.load)
        self.assertAlmostEqual(1 - b.charge, (b.load - b.output) * 0.1 / (14 * 3600))
        b.charge = 0.4
        self.sample()
        self.assertGreater(b.output, b.load)
        self.assertAlmostEqual(b.charge - 0.4, (b.output - b.load) * 0.088 / (14 * 3600))
        self.assertAlmostEqual(b.voltage, 14.15)
        self.assertLess(b.drive_factor(self.car.POWER), 1)
        self.assertGreater(b.alternator_temp, 22)

    def test_size_cold_and_save_change_actual_reserve(self):
        times = []
        for size in range(3):
            b = self.bus = Electrical(size=size, belt=1, charge=0.2)
            self.sample()
            times.append(b.minutes)
            left = b.charge
            b.select(1)
            self.sample()
            self.assertGreater(b.minutes, times[-1])
            self.assertLess(b.charge, left)
            self.assertLess(b.drive_factor(self.car.POWER), 1)
            b.temperature = -20
            self.assertLess(b.usable, b.capacity)
        self.assertAlmostEqual(times[2] / times[0], 20 / 8, places=3)
        self.assertEqual([Electrical(size=k).extra_mass for k in range(3)], [-2, 0, 3])

    def test_belt_slip_and_break_are_independent_of_alternator_wear(self):
        b = self.bus
        b.belt = 0.93
        self.sample()
        self.assertGreater(b.slip, 0.5)
        self.assertTrue(b.message())
        self.assertFalse(b.message())
        b.belt = 1
        self.sample()
        self.assertEqual(b.output, 0)
        self.assertEqual(b.fault, "Broken belt")
        b.belt, b.wear = 0, 1
        self.sample()
        self.assertEqual(b.output, 0)
        self.assertEqual(b.fault, "Alternator failure")

    def test_regulator_isolation_stops_overcharging_and_service_reconnects(self):
        b = self.bus
        b.regulator = 1
        self.sample(10)
        self.assertEqual(b.fault, "Overvoltage")
        before = b.health
        self.assertLess(before, 0.995)
        b.select(2)
        self.sample(10)
        self.assertLess(b.voltage, 13)
        self.assertEqual(b.output, 0)
        self.assertLess(before - b.health, 0.00001)
        left = b.charge
        b.service(("Alternator",))
        self.assertFalse(b.isolated)
        self.assertEqual(b.charge, left)
        self.sample()
        self.assertGreater(b.output, b.load)
        self.assertEqual(b.fault, "")

    def test_wiring_intermittency_replays_and_heat_reduces_output(self):
        b = self.bus
        b.wiring = 0.84
        self.sample()
        self.assertEqual(b.output, 0)
        clone = Electrical.from_dict(json.loads(json.dumps(b.to_dict())))
        for _ in range(55):
            self.sample()
            clone.step(self.car, 0.1, 0.9, 22)
            self.assertEqual(b, clone)
        self.assertGreater(b.output, 0)
        b.wiring, b.alternator_temp, b.charge = 0, 165, 0.4
        self.sample()
        self.assertLess(b.output, b.load)
        self.assertGreater(b.regulator, 0.0001)

    def test_low_voltage_causes_real_misfires_and_pump_starvation(self):
        c = self.car
        c.electrical.voltage = 7.7
        c.ignition.step(c, 0.1, 1, 0.95, 7)
        self.assertEqual(c.ignition.miss_mask, 0xfff)
        for _ in range(120):
            c.delivery.advance(c, 0.6, 0.95, 1, 22, True)
        self.assertLess(c.delivery.power, 0.2)
        self.sample()
        c.ignition.step(c, 0.1, 1, 0.95, 7)
        for _ in range(120):
            c.delivery.advance(c, 0.6, 0.95, 1, 22, True)
        self.assertEqual(c.delivery.power, 1)
        self.assertEqual(c.ignition.miss_mask, 0)

    def test_stalled_car_needs_cranking_voltage(self):
        c, b = self.car, self.bus
        c.clutch.stalled, c.clutch.restart = True, 0.5
        b.charge = 0
        self.sample(16)
        self.assertEqual(b.failure, "Starter failure")
        self.assertGreater(b.load, 120)
        self.assertIsNone(b.minutes)
        self.assertEqual(b.output, 0)
        c.clutch.advance(c, 0.1, 0, 0)
        self.assertEqual(c.clutch.restart, 0.5)
        b.service(("Battery",))
        for _ in range(8):
            self.sample()
            c.clutch.advance(c, 0.1, 0, 0)
        self.assertFalse(c.clutch.stalled)
        self.assertLess(b.charge, 1)
        self.assertEqual(b.failure, "")

    def test_failures_off_preserves_safe_reserve_and_prevents_wear(self):
        b = self.bus
        b.select(2)
        b.charge = 0.12001
        self.sample(100, failures=False)
        self.assertEqual(b.charge, 0.12)
        self.assertEqual(b.config[2:], STOCK[2:])
        self.assertEqual(b.failure, "")

    def test_bad_setup_and_telemetry_are_rejected(self):
        for row in (STOCK[:-1], (*STOCK, 0), (True, *STOCK[1:]), (0, 0, -1, 0, 0, 0, 0)):
            with self.assertRaises(ValueError):
                read_setup((row, STOCK))
        for key, bad in (("voltage", float("inf")), ("tick", False), ("cranking", 1),
                         ("load", -1), ("blackout", 2), ("charge", float("nan")), ("mode", 3)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Electrical.from_dict({**self.bus.to_dict(), key: bad})
