"""Workload, thermal load, drinking, recovery and neural controls."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from downforce.neural import Driver
from downforce.physiology import FRESH, STINT_TEST, DriverCondition, read_setup
from downforce.vehicle import Car
from tools.benchmark_physiology import exercise


def driver(row=FRESH):
    return DriverCondition("Kit Arden", 1986, *row)


def rig():
    return SimpleNamespace(rack=SimpleNamespace(effort=2.0), hydraulics=SimpleNamespace(pedal=0.0),
                           thermal=SimpleNamespace(coolant=95), speed=40, _lat_g=0, _long_g=0, turbo=None)


def run(f, car, seconds, **options):
    settings = {"ambient": 29, "sun": 0.6, "rain": 0, "pace": 1}
    for _ in range(seconds * 10):
        f.advance(car, 0.1, **(settings | options))


class Physiology(unittest.TestCase):
    def test_profile_belongs_to_driver_and_does_not_consume_race_randomness(self):
        ref = driver().profile
        self.assertEqual(ref, driver().profile)
        self.assertNotEqual(ref, DriverCondition("Luca Bellini", 1986).profile)
        self.assertGreater(DriverCondition("Kit Arden", 1994).profile.endurance, ref.endurance)

    def test_lateral_load_steering_and_pedals_are_independent(self):
        car = rig()
        car.rack.effort = 12
        arms = driver()
        run(arms, car, 60)
        self.assertGreater(arms.arms, 0.1)
        self.assertEqual((arms.legs, arms.neck), (0, 0))
        car.rack.effort, car._lat_g = 0, -2.6
        neck = driver()
        run(neck, car, 60)
        self.assertGreater(neck.neck, 0.1)
        self.assertEqual((neck.arms, neck.legs), (0, 0))
        car._lat_g, car.hydraulics.pedal, car._long_g = 0, 0.85, -1.7
        legs = driver()
        run(legs, car, 60)
        self.assertGreater(legs.legs, legs.arms)
        self.assertGreater(legs.braking, 1)
        self.assertGreater(legs.heart, 100)

    def test_cockpit_heat_and_sweat_respond_to_weather_airflow_and_engine(self):
        car = rig()
        cool, hot = driver(), driver()
        run(cool, car, 120, ambient=17, rain=1, sun=0)
        car.thermal.coolant, car.speed, car.turbo = 111, 10, object()
        run(hot, car, 120, ambient=33)
        self.assertGreater(hot.cockpit, cool.cockpit)
        self.assertGreater(hot.core, cool.core)
        self.assertGreater(hot.sweat, cool.sweat)

    def test_automatic_drinking_and_assistance_on_same_load_cycle(self):
        dry = exercise(auto=False)
        push = exercise()
        assisted = exercise(assisted=True)
        save = exercise(pace=0)
        self.assertGreater(dry.deficit, push.deficit)
        self.assertEqual(dry.capacity, dry.bottle)
        self.assertLess(push.bottle, push.capacity)
        self.assertLess(assisted.arms, push.arms)
        self.assertLess(save.fatigue, push.fatigue)
        self.assertLess(save.impairment, push.impairment)
        self.assertGreater(dry.impairment, save.impairment)

    def test_sip_debits_immediately_absorbs_later_and_cannot_overdraw(self):
        f = driver(STINT_TEST[0])
        car = rig()
        f.deficit = 1.1  # Enough deficit for the whole bottle to be absorbed.
        before = f.deficit
        for _ in range(8):
            self.assertAlmostEqual(f.drink(), 0.1)
            self.assertEqual(f.drink(), 0)
            run(f, car, 35)
        self.assertLess(f.deficit, before)
        self.assertAlmostEqual(f.bottle, 0)
        self.assertFalse(f.can_drink)
        self.assertEqual(f.drink(), 0)
        self.assertAlmostEqual(f.deficit, before + f.sweat - f.swallowed + f.absorbing)

    def test_pit_rest_and_session_recovery_do_not_erase_all_load(self):
        f = driver(STINT_TEST[0])
        car = rig()
        car._lat_g, car._long_g, car.rack.effort = 3, -2, 18
        run(f, car, 20, in_pit=True)
        self.assertEqual((f.lateral, f.braking, f.strain), (0, 0, 0))
        self.assertLess(f.fatigue, STINT_TEST[0][5])
        after = driver(f.recovered())
        self.assertLess(after.fatigue, f.fatigue)
        self.assertGreater(after.fatigue, 0)
        self.assertLess(after.deficit, f.deficit)
        self.assertGreater(after.core, 37)
        self.assertFalse(after.auto)
        self.assertEqual(after.bottle, after.capacity)

    def test_neural_driver_reacts_more_slowly_to_identical_commands(self):
        car = Car(0, 0, 0)
        car.vx = 20
        commands = []
        for row in (FRESH, STINT_TEST[0]):
            car.physio = driver(row)
            ai = Driver(None)
            ai.command = (0.8, 0.65, 0.6)
            ai.ticks = 1
            commands.append(ai.controls(car))
        for normal, tired in zip(*commands, strict=True):
            self.assertGreater(normal, tired)
        self.assertNotEqual(car.physio.response(0, 0, 0.5, 0), car.physio.response(60, 0, 0.5, 0))

    def test_fatigue_delays_manual_shift_and_can_cause_false_neutral(self):
        def change(row, draw):
            car = Car(0, 0, 0)
            car.gear, car.vx, car.rpm = 1, 18, 7000
            car.physio = driver(row)
            with patch.object(type(car.clutch), "_draw", return_value=draw):
                car.shift(1)
            return car

        fresh = change(FRESH, 0)
        self.assertEqual(fresh.gear, 2)
        self.assertGreater(change(STINT_TEST[0], 1)._shift_time, fresh._shift_time)
        self.assertEqual(change(STINT_TEST[0], 0).clutch.event, "FALSE NEUTRAL")

    def test_records_reject_wrong_shape_non_finite_load_and_oversized_bottle(self):
        for pair in ((FRESH,) * 5, ((True, *FRESH[1:]),) * 6, ((1, 1, *FRESH[2:]),) * 6):
            with self.assertRaises(ValueError):
                read_setup(pair)
        f = driver()
        for key, bad in (("core", float("nan")), ("profile", {}), ("heart", -90), ("swallowed", 1),
                         ("absorbing", 0.2), ("pace", True), ("warning", []), ("year", 1987)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                DriverCondition.from_dict({**f.to_dict(), key: bad}, f)
        self.assertEqual(DriverCondition.from_dict(f.to_dict(), f), f)
