"""Exercise the same clutch and dog box used by the driving and GP sessions."""

import json
import unittest
from copy import deepcopy

from downforce.clutch import FADE, Clutch
from downforce.gear_setup import GearSetup
from downforce.neural import DT
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack


def rolling(*, speed=26, gear=1, **settings):
    car = Car(30, 50, 0)
    car.fit_gears(GearSetup(**settings))
    car.gear, car.vx = gear, speed
    car.rpm = car.REDLINE_RPM * speed / car.REDLINE_SPEED[gear]
    car._drive(DT, speed, 1)
    return car


def missed():
    car = rolling(mode=2)
    car.clutch.skill, car.clutch.seed = 0.1, 1972
    car.shift(1)
    return car


class ClutchPhysics(unittest.TestCase):
    def test_bite_changes_take_up_and_slip_then_locks_on_the_road(self):
        track = FlatTrack()
        soft, firm = (Car(30, 50, 0) for _ in range(2))
        for car, bite in ((soft, 30), (firm, 70)):
            car.fit_gears(GearSetup(bite=bite))
            for _ in range(12):
                car.step(DT, 1, 0, 0, track)
            self.assertGreater(car.clutch.slip, 0)
            self.assertLess(car.clutch.engagement, 1)
        self.assertGreater(firm.clutch.engagement, soft.clutch.engagement)
        self.assertGreater(firm.speed, soft.speed)
        self.assertLess(firm.rpm, soft.rpm)
        for car in (soft, firm):
            for _ in range(180):
                car.step(DT, 1, 0, 0, track)
            self.assertEqual(car.clutch.engagement, 1)
            self.assertEqual(car.clutch.slip, 0)
        self.assertGreater(soft.clutch.wear, firm.clutch.wear)
        self.assertGreater(soft.clutch.temperature, firm.clutch.temperature)

    def test_hold_at_zero_speed_heats_fades_and_cools_in_neutral(self):
        car = Car(30, 50, 0)
        clutch = car.clutch
        for _ in range(120):
            cold = car._drive(DT, 0, 1)
        for _ in range(1500):
            hot = car._drive(DT, 0, 1)
        self.assertGreater(clutch.temperature, FADE)
        self.assertEqual(clutch.event, "CLUTCH HOT")
        self.assertLess(hot, cold)
        self.assertGreater(car.rpm, 3000)
        temp, wear = clutch.temperature, clutch.wear
        car.shift(-1)
        still = deepcopy(clutch)
        for _ in range(120):
            self.assertEqual(car._drive(DT, 55, 1), 0)
            still.cool(DT)
        self.assertEqual(clutch.slip, 0)
        self.assertEqual(clutch.wear, wear)
        self.assertLess(clutch.temperature, still.temperature)
        self.assertLess(still.temperature, temp)

    def test_tall_gear_stall_and_restart(self):
        car = Car(30, 50, 0)
        car.gear = 4
        for _ in range(60):
            car._drive(DT, 0, 1)
        self.assertTrue(car.clutch.stalled)
        self.assertEqual(car.rpm, 0)
        self.assertEqual(car._drive(DT, 0, 1), 0)
        for _ in range(3):
            car.shift(-1)
        for _ in range(190):
            car._drive(DT, 0, 0)
        self.assertFalse(car.clutch.stalled)
        self.assertEqual(car.rpm, car.IDLE_RPM)
        self.assertGreater(car._drive(DT, 0, 1), 0)

    def test_driver_timing_and_revmatching(self):
        def shift(skill, mode=1, paddle=False):
            car = rolling(speed=25, gear=2, mode=mode, paddles=paddle)
            car.clutch.skill = skill
            car.shift(-1)
            return car

        slow, stock, fast = (shift(s) for s in (0.1, 0.75, 1))
        self.assertGreater(slow._shift_time, stock._shift_time)
        self.assertGreater(stock._shift_time, fast._shift_time)
        self.assertEqual(stock._shift_time, stock.SHIFT_TIME)
        self.assertGreater(shift(1, 0)._shift_time, shift(1, 2)._shift_time)
        self.assertGreater(slow.clutch.sync, fast.clutch.sync)
        self.assertGreater(fast._shift_time, shift(1, paddle=True)._shift_time)
        before = fast.rpm
        self.assertEqual(fast._drive(DT, 25, 0), 0)
        self.assertGreater(fast.rpm, before)

    def test_risk_uses_driver_technique_and_paddles(self):
        def count(mode, skill, paddle=False):
            total = 0
            car = rolling(mode=mode, paddles=paddle)
            for seed in range(0, 5000, 5):
                sample = deepcopy(car)
                sample.clutch.skill, sample.clutch.seed = skill, seed
                sample.shift(1)
                total += sample.clutch.misses
            return total

        self.assertEqual(count(1, 0.1), 0)
        novice, expert, paddles = count(2, 0.1), count(2, 1), count(2, 0.1, True)
        self.assertGreater(novice, expert)
        self.assertGreater(novice, paddles)
        self.assertGreater(paddles, 0)

    def test_seeded_miss_free_revs_grinds_and_retries_identically_after_reload(self):
        car = missed()
        self.assertEqual(car.gear, 0)
        self.assertEqual(car.clutch.retry, 2)
        self.assertEqual(car.clutch.misses, 1)
        self.assertEqual(car.clutch.event, "FALSE NEUTRAL")
        self.assertGreater(car.gear_wear, 0)
        car.shift(1)
        car.shift(-1)
        self.assertEqual(car.gear, 0)
        before = car.rpm
        self.assertEqual(car._drive(DT, 26, 1), 0)
        self.assertGreater(car.rpm, before)
        twin = deepcopy(car)
        twin.clutch = Clutch.from_dict(json.loads(json.dumps(car.clutch.to_dict())), twin)
        for _ in range(84):
            force = car._drive(DT, 26, 1)
            self.assertEqual(force, twin._drive(DT, 26, 1))
            self.assertEqual(car.clutch, twin.clutch)
        self.assertEqual(car.gear, 2)
        self.assertGreater(force, 0)
        self.assertEqual(car.clutch.event, "GRINDING")
        self.assertGreater(car.clutch.grind, 0)

    def test_retry_rechecks_road_speed_and_leaves_safe_neutral(self):
        car = missed()
        for _ in range(100):
            car._drive(DT, 1.11 * car.REDLINE_SPEED[2], 1)
        self.assertEqual(car.gear, 0)
        self.assertEqual(car.clutch.retry, 0)

    def test_stripped_gear_skipped_in_both_directions_and_repaired_separately(self):
        car = rolling(speed=1.04 * 41, gear=3)
        car.gear_wear = 0.74
        car.shift(-1)
        self.assertEqual(car.clutch.lost, 2)
        for _ in range(80):
            car._drive(DT, car.speed, 0)
        self.assertEqual(car.gear, 3)
        car.shift(-1)  # too fast for first
        self.assertEqual(car.gear, 3)
        car.vx = 24
        car.shift(-1)
        self.assertEqual(car.gear, 1)
        car._shift_time = 0
        car.shift(1)
        self.assertEqual(car.gear, 3)
        car.clutch.service(("Clutch",), 35)
        self.assertEqual(car.clutch.temperature, 35)
        self.assertEqual(car.clutch.lost, 2)
        car.clutch.service(("Gearbox",), 35)
        self.assertEqual(car.clutch.lost, 0)

    def test_terminal_damage_breaks_drive_and_only_matching_service_repairs_it(self):
        for attr, part in (
            ("wear", "Clutch"), ("gear_wear", "Gearbox"),
            ("shaft", "Driveshaft"), ("differential", "Differential"),
        ):
            with self.subTest(part=part):
                car = rolling()
                clutch = car.clutch
                setattr(car if part == "Gearbox" else clutch, attr, 1.0)
                self.assertEqual(car._drive(DT, car.speed, 1), 0)
                clutch.service(("Engine",), 20)
                self.assertEqual(clutch.failure, f"{part} failure")
                clutch.service((part,), 20)
                if part == "Gearbox":
                    car.gear_wear = 0
                self.assertEqual(clutch.failure, "")
                self.assertGreater(car._drive(DT, car.speed, 1), 0)

    def test_failures_off_keeps_take_up_but_prevents_damage_stalls_and_misses(self):
        car = Car(30, 50, 0)
        car.fit_gears(GearSetup(mode=2))
        car.gear_failures, car.gear = False, 3
        clutch = car.clutch
        clutch.seed = 1972
        for _ in range(240):
            car._drive(DT, 0, 1)
        self.assertGreater(clutch.temperature, 20)
        self.assertFalse(clutch.stalled)
        car.vx = 1.07 * car.REDLINE_SPEED[2]
        car.shift(-1)
        self.assertEqual(car.gear, 2)
        self.assertEqual(clutch.seed, 1972)
        self.assertEqual((car.gear_wear, clutch.wear, clutch.shaft, clutch.differential), (0, 0, 0, 0))

    def test_rejects_nonfinite_out_of_range_and_impossible_states(self):
        car = rolling()
        good = car.clutch.to_dict()
        for changes in (
            {"unexpected": 0}, {"temperature": float("nan")}, {"slip": -1},
            {"event": "unknown"}, {"failure": "tyre"}, {"stalled": 1}, {"wear": True},
            {"lost": 6}, {"retry": 1, "lost": 1}, {"bite": 44}, {"mode": 3},
            {"stalled": True}, {"skill": 1.5}, {"seed": 2**32}, {"shaft": 1.1},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                Clutch.from_dict({**good, **changes}, car)
