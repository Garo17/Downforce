"""Fixed-input checks for each tyre's thermal and inflation history."""

import unittest

from downforce.neural import DT
from downforce.pressure import Pressure, cold_psi, setup_name, valid_setup, wear_factor
from downforce.stint import Stint
from downforce.tread import Tread
from downforce.vehicle import Car
from downforce.wheel_data import Wheel
from tests.test_geometry_wear import DRIVER, STRAIGHT


class InflationTests(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)
        self.car.vx, self.car.rpm = 35, 7350
        self.car._lat_g = 0.9
        self.car.wheels = (Wheel(speed=35),) * 4
        self.stint = Stint(1, 12)

    def run_for(self, seconds, **kwargs):
        for _ in range(round(seconds / DT)):
            self.stint.step(self.car, STRAIGHT, DRIVER, 1, **kwargs)
        return self.stint.pressure

    def test_cold_setups_and_validation(self):
        for index, front in enumerate((16, 18, 20)):
            pair = (front, front, front - 1, front - 1)
            self.assertEqual(cold_psi(index), pair)
            self.assertEqual(Pressure(pair), Pressure(index))
            self.assertFalse(any(Pressure(index).concern(i) for i in range(4)))
            self.assertAlmostEqual(wear_factor(pair), (1.065, 1, 0.945)[index])
        self.assertEqual(setup_name((13, 16, 17.5, 24)), "Custom")
        for bad in (
            True,
            3,
            -1,
            1.0,
            [18] * 4,
            (18,) * 3,
            (18, 17, 16, 13.25),
            (12.5,) * 4,
            (24.5,) * 4,
            (float("nan"),) * 4,
            (True,) * 4,
        ):
            with self.subTest(bad=bad):
                self.assertFalse(valid_setup(bad))
                self.assertRaises(ValueError, Stint, 1, 10, bad)

    def test_inertia_and_absolute_pressure(self):
        p = self.stint.pressure
        self.assertEqual(p.psi, list(p.cold))
        self.run_for(20)
        for k in range(4):
            self.assertGreater(self.stint.tread.temps[k * 3], p.carcass[k])
            self.assertGreater(p.carcass[k], p.air[k])
            self.assertGreater(p.psi[k], p.cold[k])
            self.assertAlmostEqual((p.psi[k] + 14.7) / (p.cold[k] + 14.7), (p.air[k] + 273.15) / 293.15)

    def test_brake_heat_and_flex_are_local_even_with_the_same_tread_heat(self):
        self.car.wheels = (
            Wheel(speed=35, brake=0.9),
            Wheel(speed=35),
            Wheel(speed=35, load=2200),
            Wheel(speed=35, load=900),
        )
        p = self.stint.pressure
        for _ in range(600):
            p.advance(self.stint.tread, self.car._contacts, 1, 0, self.stint.rubber.risk, True)
        for row in (p.carcass, p.air, p.psi):
            self.assertGreater(row[0], row[1])
            self.assertGreater(row[2], row[3])

    def test_water_cools_hot_layers_and_reduces_pressure(self):
        self.stint.pressure = Pressure(1, temp=90)
        self.stint.temp = 90
        dry = self.run_for(15)
        self.stint = Stint(1, 12)
        self.stint.pressure = Pressure(1, temp=90)
        self.stint.temp = 90
        self.stint.set_water(0.7, 35)
        wet = self.run_for(15)
        for row in ("carcass", "air", "psi"):
            self.assertLess(getattr(wet, row)[1], getattr(dry, row)[1])

    def test_custom_set_moves_the_contact_patch_and_changes_rolling_resistance(self):
        self.stint = Stint(1, 12, (16, 20, 17, 17))
        self.run_for(5)
        fl, fr, rl, rr = self.car.tyre_drag
        self.assertGreater(fl, rl)
        self.assertGreater(rr, fr)
        self.assertEqual(rl, rr)
        self.assertGreater(self.car.tread_grip[0], self.car.tread_grip[1])
        for row in (self.stint.tread.temps, self.stint.tread.wear):
            self.assertGreater(row[0], row[1])
            self.assertLess(row[3], row[4])
            self.assertEqual(row[6:9], row[9:12])
        speeds = []
        for setup in (0, 1, 2):
            car = Car(0, 0, 0)
            car.vx = 25
            Stint(1, 12, setup).apply(car)
            car.step(DT, 0, 0, 0, STRAIGHT)
            speeds.append(car.speed)
        self.assertLess(speeds[0], speeds[1])
        self.assertLess(speeds[1], speeds[2])

    def test_under_and_over_inflation_work_the_casing_only_under_load(self):
        setup = (13, 24, 17, 17)
        self.stint = Stint(1, 12, setup)
        self.stint.pressure = Pressure(setup, temp=82)
        p = self.run_for(1, failures=False)
        self.assertEqual([p.concern(i) for i in range(4)], ["low", "high", "", ""])
        self.assertFalse(any(self.stint.rubber.risk))
        self.car.wheels = (Wheel(load=0), Wheel(load=0), Wheel(), Wheel())
        self.run_for(1)
        self.assertFalse(any(self.stint.rubber.risk))
        self.car.wheels = (Wheel(speed=35),) * 4
        self.run_for(1)
        self.assertGreater(min(self.stint.rubber.risk[:2]), 0)
        self.assertFalse(any(self.stint.rubber.risk[2:]))

    def test_leak_deflates_only_the_damaged_corner_and_keeps_lost_gas_out(self):
        self.stint.rubber.risk[3] = 0.8
        self.stint.pressure = Pressure(1, temp=85)
        p = self.run_for(1, failures=False)
        self.assertFalse(any(p.leak))
        self.assertEqual(p.psi[2], p.psi[3])
        self.run_for(4)
        self.assertGreater(p.leak[3], 0)
        self.assertFalse(any(p.leak[:3]))
        self.assertLess(p.psi[3], p.psi[2] - 0.7)
        p.leak[3] = 2.0
        self.run_for(7)
        self.assertLess(self.car.tread_grip[3], self.car.tread_grip[2])
        self.assertEqual(self.stint.rubber.risk[3], 1)
        p.flat("RR")
        self.run_for(1)
        self.assertEqual((p.psi[3], p.leak[3]), (0, 0))

    def test_pit_clock_cools_and_leaks_without_tyre_wear_or_motion(self):
        self.stint.temp = 90
        self.stint.pressure = Pressure(1, temp=90)
        self.stint.rubber.risk[2] = 0.8
        self.stint.rubber.lock[2] = 0.3
        self.stint.set_water(1, 40)
        self.assertTrue(self.stint.aquaplaning)
        for _ in range(600):
            self.stint.in_lane(self.car)
        p = self.stint.pressure
        self.assertLess(p.psi[2], p.psi[3])
        self.assertLess(max(p.air), 90)
        self.assertLess(max(p.carcass), 90)
        self.assertLess(self.stint.temp, 90)
        self.assertFalse(self.stint.aquaplaning)
        self.assertFalse(any(self.stint.rubber.lock))
        self.assertEqual((self.stint.age, self.stint.wear, self.stint.fuel), (0, 0, 12))
        self.stint.service(None, 16, 0)
        self.assertIs(self.stint.pressure, p)
        self.stint.service(1, 16, 0)
        self.assertEqual(self.stint.pressure, Pressure(0))

    def test_old_sets_and_strict_round_trip(self):
        tread = Tread.uniform(80, 0.2)
        tread.temps[0] = 120
        self.assertEqual(Pressure.legacy(1, tread, 0), Pressure(1))
        old = Pressure.legacy(1, tread, 2)
        self.assertGreater(old.psi[0], old.psi[1])
        self.stint.rubber.risk[3] = 0.9
        p = self.run_for(1)
        p.flat(1)
        data = p.to_dict()
        twin = Pressure.from_dict(data, 1)
        self.assertEqual(p, twin)
        data["air"][0] = 0
        self.assertEqual(p, twin)
        for key, bad in (
            ("psi", [True] * 4),
            ("psi", [59] * 4),
            ("leak", [1] * 4),
            ("psi", [-1] * 4),
            ("carcass", [float("nan")] * 4),
            ("air", [251] * 4),
            ("leak", [0] * 3),
            ("extra", []),
        ):
            with self.subTest(key=key, bad=bad):
                self.assertRaises(ValueError, Pressure.from_dict, {**p.to_dict(), key: bad}, 1)
