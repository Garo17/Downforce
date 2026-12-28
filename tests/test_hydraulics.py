"""Pressure, fluid balance, temperature and real effects at the wheels and gears."""

import json
import unittest

from downforce.brakes import Brakes
from downforce.gear_setup import GearSetup
from downforce.hydraulics import JOBS, STOCK, Hydraulics, read_setup
from downforce.neural import DT
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight


class HydraulicBench(unittest.TestCase):
    def rig(self, year=1989, paddles=True):
        car = Car(0, 0, 0)
        car.brakes = Brakes()
        car.gear, car.rpm = 3, 7200.0
        car.fit_gears(GearSetup(paddles=paddles and year >= 1989))
        car.hydraulics = Hydraulics.build(year, car.gear_setup)
        return car, car.hydraulics

    def test_evolution_and_pedal_stroke(self):
        c, h = self.rig(1967)
        self.assertFalse(h.powered)
        h.step(c, 0.1, 22)
        self.assertEqual((h.flow, h.pressure, h.reserve), (0, 0, 0))
        with self.assertRaises(ValueError):
            h.select(2)
        h.shift(False)
        self.assertEqual(h.pressure, 38)
        for _ in range(5):
            h.step(c, 0.1, 22)
        self.assertEqual(h.pressure, 0)
        self.assertFalse(self.rig(1985)[1].powered)
        self.assertTrue(self.rig(1986)[1].powered)
        self.assertFalse(self.rig(1988)[1].assisted)
        self.assertFalse(self.rig(1992, False)[1].assisted)
        self.assertTrue(self.rig(1989)[1].assisted)

    def test_calibrated_brake_pressure_and_independent_losses(self):
        c, h = self.rig()
        h.pedal, h.brake_leak = 0.85, (0.5, 0)
        h.step(c, 0.1, 25)
        self.assertAlmostEqual(h.brake_pressure[0], 85 * c.brakes.setup.bias / 100 * 0.75)
        self.assertAlmostEqual(h.brake_pressure[1], 85 * (100 - c.brakes.setup.bias) / 100)
        self.assertAlmostEqual((1 - h.brake_fluid[0]) * 300, h.brake_rate[0] * 0.1)
        self.assertEqual((h.brake_fluid[1], h.fluid, h.clutch_factor), (1, 1, 1))
        self.assertAlmostEqual(h.minutes, 300 * h.brake_fluid[0] / (60 * h.brake_rate[0]))
        self.assertIn("F11", h.message())
        self.assertEqual(h.message(), "")

    def test_actual_braking_distance_increases_on_a_damaged_front_line(self):
        stops = []
        for damage in (0, 0.76):
            car, h = self.rig(1967)
            car.vx, car.gear = 40, 0
            h.brake_leak = (damage, 0.0)
            h.refresh()
            for n in range(2400):
                car.step(DT, 0, 0.65, 0, Straight())
                if n % 12 == 0:
                    h.step(car, 0.1, 20)
                if not car.speed:
                    break
            self.assertEqual(car.speed, 0)
            stops.append(car.x)
        self.assertGreater(stops[1], stops[0] * 1.15)

    def test_displacement_storage_and_engine_driven_recharge(self):
        c, h = self.rig()
        h.shift(True)
        self.assertAlmostEqual(h.reserve, 0.895)
        c.clutch.stalled = True
        h.step(c, 0.1, 20)
        self.assertEqual(h.flow, 0)
        self.assertLess(h.reserve, 0.895)
        c.clutch.stalled = False
        h.step(c, 0.1, 20)
        self.assertGreater(h.flow, 1)
        self.assertEqual(h.pressure, 140)
        h.accumulator = 0.9
        h.shift(True)
        self.assertLess(h.reserve, 0.65)
        self.assertLess(h.clutch_factor, 1)

    def test_isolation_and_loss_of_drive_leave_both_brake_circuits_live(self):
        c, h = self.rig()
        h.select(2)
        h.pedal = 0.6
        for _ in range(24):
            h.step(c, 0.1, 22)
        self.assertGreater(h.reserve, 0)
        self.assertEqual(h.flow, 0)
        self.assertEqual(h.brake_factor, (1, 1))
        h.select(0)
        for _ in range(6):
            h.step(c, 0.1, 22)
        self.assertEqual(h.pressure, h.target)
        h.wear = 1
        for _ in range(100):
            h.step(c, 0.1, 22)
        self.assertEqual(h.failure, "Hydraulic failure")
        self.assertEqual(h.pressure, 0)
        self.assertGreater(min(h.brake_pressure), 0)

    def test_real_shift_duration_and_conserve_tradeoff(self):
        times = []
        for mode, reserve in ((0, 1), (1, 1), (0, 0.35)):
            c, h = self.rig()
            h.select(mode)
            h.reserve = reserve
            c.clutch.select(c, 4)
            times.append(c._shift_time)
        self.assertGreater(times[1], times[0])
        self.assertGreater(times[2], 1.5 * times[0])

    def test_loss_rate_depends_on_load_and_conserve_extends_supply(self):
        c, h = self.rig()
        h.leak = 0.65
        h.step(c, 0.1, 20)
        self.assertAlmostEqual((1 - h.fluid) * h.capacity, h.rate * 0.1)
        normal = h.minutes
        h.select(1)
        h.step(c, 0.1, 20)
        self.assertGreater(h.minutes, normal * 1.5)
        h.brake_leak = (0.9, 0)
        h.pedal = 1
        h.step(c, 0.1, 20)
        self.assertLess(h.minutes, normal)
        self.assertAlmostEqual(h.minutes, h.brake_fluid[0] * 5 / h.brake_rate[0])

    def test_hot_and_starved_pump_wears_faster(self):
        c, h = self.rig()
        damaged = Hydraulics.build(1989, c.gear_setup)
        damaged.fluid, damaged.temperature = 0.045, 148
        for _ in range(30):
            for system in (h, damaged):
                system.step(c, 0.1, 20)
        self.assertGreater(damaged.wear, 20 * h.wear)
        self.assertGreater(damaged.contamination, h.contamination)
        self.assertGreater(damaged.leak, 0)
        self.assertLess(damaged.clutch_factor, h.clutch_factor)

    def test_top_up_does_not_seal_leak_or_replace_pump(self):
        c, h = self.rig()
        h.fluid, h.contamination, h.leak = 0.25, 0.38, 0.8
        h.brake_leak, h.wear = (0, 0.6), 0.86
        h.service(JOBS[:1])
        self.assertEqual((h.fluid, h.contamination, h.leak, h.wear), (1, 0, 0.8, 0.86))
        h.step(c, 0.1, 20)
        self.assertLess(h.fluid, 1)
        self.assertLess(h.brake_fluid[1], 1)
        h.select(2)
        h.service(JOBS[2:])
        self.assertEqual((h.mode, h.wear, h.leak), (0, 0, 0.8))
        h.service((JOBS[1],))
        self.assertEqual(h.config, STOCK)

    def test_failures_disabled_freeze_wear_and_protect_pressure(self):
        c, h = self.rig()
        h.select(2)
        h.leak = 0.7
        for _ in range(120):
            h.step(c, 0.1, 20, failures=False)
        self.assertEqual(h.fluid, 1)
        self.assertEqual(h.clutch_factor, 1)
        self.assertEqual((h.wear, h.accumulator, h.contamination, h.failure), (0, 0, 0, ""))

    def test_json_validation_and_deterministic_continuation(self):
        c, h = self.rig()
        h.pedal, h.leak, h.brake_leak = 0.62, 0.3, (0.1, 0.3)
        h.step(c, 0.1, 25)
        data = json.loads(json.dumps(h.to_dict(), allow_nan=False))
        self.assertEqual(data, h.to_dict())
        other = Hydraulics.from_dict(data)
        h.step(c, 0.1, 30)
        other.step(c, 0.1, 30)
        self.assertEqual(h, other)
        for key, value in (("mode", True), ("temperature", float("nan")), ("brake_fluid", [0.75]),
                           ("brake_factor", [False, 1]), ("flow", 12), ("reserve", -1), ("tick", 0.5)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Hydraulics.from_dict({**data, key: value})
        with self.assertRaises(ValueError):
            read_setup(((2, *STOCK[1:]), STOCK), 1967)
