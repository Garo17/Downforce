"""A repeatable tyre bench separates sunlit asphalt and air temperature."""

import unittest
from types import SimpleNamespace

from downforce.neural import DT
from downforce.pressure import Pressure
from downforce.stint import WET, Stint
from downforce.tread import Tread
from downforce.vehicle import Car
from downforce.wheel_data import Wheel
from tests.test_geometry_wear import DRIVER, STRAIGHT


def bench(
    air, surface, *, seconds=12, lane=False, water=0.0, pace=1, effort=0.9,
    pickup=(0.0,) * 4, wheels=None,
):
    car = Car(0, 0, 0)
    car.vx, car.rpm, car._lat_g = 35, 7350, effort
    car.wheels = wheels or (Wheel(speed=35),) * 4
    car.pickup = pickup
    roads = surface if isinstance(surface, tuple) else (surface,) * 4
    climate = None if air is None else SimpleNamespace(ambient=air, wheels=lambda _: roads)
    stint = Stint(WET if water else 1, 12)
    stint.set_water(water, car.vx)
    for _ in range(round(seconds / DT)):
        if lane:
            stint.in_lane(car, climate=climate)
        else:
            stint.step(car, STRAIGHT, DRIVER, pace, climate=climate)
    return stint


class SunTyres(unittest.TestCase):
    def test_sunlit_and_shaded_wheels_have_separate_heat_histories(self):
        stint = bench(20, (20, 45, 20, 45), seconds=30)
        for row in (stint.tread.temps[::3], stint.pressure.carcass, stint.pressure.air, stint.pressure.psi):
            self.assertGreater(row[1], row[0])
            self.assertGreater(row[3], row[2])
        gain = stint.tread.temps[3] - stint.tread.temps[0]
        self.assertGreater(gain, stint.pressure.carcass[1] - stint.pressure.carcass[0])
        self.assertGreater(stint._grips()[1], stint._grips()[0])
        self.assertEqual(Pressure.from_dict(stint.pressure.to_dict(), stint.setup), stint.pressure)
        self.assertEqual(Tread.from_dict(stint.tread.to_dict()), stint.tread)

    def test_air_changes_inflation_on_the_same_asphalt(self):
        cold, warm = bench(13, 30), bench(32, 30)
        self.assertGreater(warm.temp, cold.temp)
        self.assertGreater(warm.pressure.carcass[0], cold.pressure.carcass[0])
        self.assertGreater(warm.pressure.psi[0], cold.pressure.psi[0])
        for stint in (cold, warm):
            p = stint.pressure
            self.assertAlmostEqual((p.psi[0] + 14.7) / (p.cold[0] + 14.7), (p.air[0] + 273.15) / 293.15)
        self.assertEqual(warm.fuel, cold.fuel)

    def test_wear_follows_tread_temperature_during_a_push(self):
        cold = bench(13, 14, pace=2, effort=1.6, seconds=30)
        hot = bench(32, 50, pace=2, effort=1.6, seconds=30)
        self.assertLess(cold.temp, 95)
        self.assertGreater(hot.temp, 98)
        self.assertGreater(hot.wear, cold.wear)
        self.assertLess(hot.life, cold.life)

    def test_pickup_and_a_lifted_wheel_limit_asphalt_heat_transfer(self):
        pair = Wheel(speed=35), Wheel(speed=35, load=0)
        wheels = (pair[0], pair[0], pair[1], pair[1])
        stint = bench(20, (45, 45, 45, 20), pickup=(0.9, 0, 0, 0), wheels=wheels)
        self.assertLess(stint.tread.temps[0], stint.tread.temps[3])
        self.assertEqual(stint.tread.temps[6:9], stint.tread.temps[9:12])
        self.assertEqual(stint.pressure.psi[2], stint.pressure.psi[3])

    def test_pit_cooling_uses_both_temperatures_without_charging_mileage(self):
        cold = bench(13, 14, lane=True, seconds=30)
        sun = bench(13, 45, lane=True, seconds=30)
        hot = bench(30, 45, lane=True, seconds=30)
        self.assertLess(cold.temp, 20)
        self.assertLess(cold.temp, sun.temp)
        self.assertLess(sun.temp, hot.temp)
        self.assertLess(cold.pressure.psi[0], hot.pressure.psi[0])
        for stint in (cold, sun, hot):
            self.assertEqual((stint.age, stint.km, stint.wear, stint.fuel), (0, 0, 0, 12))

    def test_water_reduces_sensitivity_to_road_temperature(self):
        dry = bench(20, 45).temp - bench(20, 20).temp
        wet = bench(20, 45, water=0.8).temp - bench(20, 20, water=0.8).temp
        self.assertGreater(wet, 0)
        self.assertLess(wet, dry)

    def test_reference_temperatures_preserve_existing_running_calibration(self):
        for water in (0, 0.6):
            old = bench(None, None, water=water)
            sampled = bench(20 - 5 * water, 30 - 12 * water, water=water)
            self.assertEqual(vars(old), vars(sampled))
