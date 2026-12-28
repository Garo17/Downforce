"""Finite weekend stock, heat cycles and persistent per-set history."""

import json
import unittest
from copy import deepcopy

from downforce.allocation import Allocation
from downforce.neural import DT
from downforce.pressure import Pressure
from downforce.stint import WET, Stint
from downforce.vehicle import Car
from downforce.wheel_data import Wheel
from tests.test_geometry_wear import DRIVER, STRAIGHT


class Tyres(unittest.TestCase):
    def setUp(self):
        self.stock = Allocation()
        self.stint = Stint(1, 12)

    def test_new_weekend_has_six_independent_allocations(self):
        rows = self.stock.sets
        self.assertEqual(len(rows), 6)
        for row in rows:
            self.assertEqual(len(row), 13)
            counts = [
                sum(item.compound == c for item in row.values()) for c in range(4)
            ]
            self.assertEqual(counts, [3, 4, 3, 3])
            self.assertTrue(all(item.status == "New" for item in row.values()))
        rows[0]["W01"].tread.wear[3] = 0.95
        self.assertEqual(rows[1]["W01"].life, 1)
        self.assertEqual(rows[0]["W02"].life, 1)
        clone = self.stock.copy()
        clone.sets[0]["W01"].rubber.spots[2] = 1
        self.assertFalse(any(rows[0]["W01"].rubber.spots))

    def test_reservations_require_the_right_session(self):
        row = self.stock.sets[0]
        row["SS01"].reserve = "qualifying"
        row["SS02"].reserve = "race"
        self.assertEqual(self.stock.choose(0, 2, "practice").code, "SS03")
        self.assertIsNone(self.stock.choose(0, 2, "practice", exclude={"SS03"}))
        self.assertIsNone(self.stock.choose(0, 2, "practice", code="SS01"))
        self.assertIsNone(self.stock.choose(0, 2, "qualifying", code="SS02"))
        self.assertEqual(self.stock.choose(0, 2, "qualifying").code, "SS01")
        self.assertEqual(self.stock.choose(0, 2, "race").code, "SS02")
        self.assertEqual(self.stock.choose(0, 2, "race", code="SS01").code, "SS01")
        self.assertIsNone(self.stock.choose(0, 1, "race", code="SS03"))
        self.assertEqual(row["SS02"].history, [])

    def test_practice_auto_reuses_good_sets_but_preserves_race_choices(self):
        self.stock.fit(0, self.stint, "S01", "practice")
        self.stint.age = 5
        self.stint.wear = 0.34
        self.stock.store(0, self.stint, "practice")
        self.assertEqual(self.stock.choose(0, 1, "practice", laps=4).code, "S01")
        self.assertEqual(self.stock.choose(0, 1, "practice", laps=17).code, "S02")
        self.assertEqual(self.stock.choose(0, 1, "qualifying").code, "S02")
        self.assertEqual(self.stock.choose(0, 1, "race").code, "S02")

    def test_no_travel_means_no_new_practice_history_even_on_a_used_set(self):
        for n in range(2):
            before = self.stock.to_dict()
            s = Stint(1, 12, 2)
            self.stock.fit(0, s, "S01", "practice")
            self.stock.store(0, s, "practice")
            self.assertEqual(self.stock.to_dict(), before)
            if not n:
                self.stock.fit(0, self.stint, "S01", "practice")
                self.stint.age = 1
                self.stint.rubber.lock[1] = 0.1
                self.stint.pressure.carcass[0] = 95
                self.stock.store(0, self.stint, "practice")

    def test_damage_exhausts_stock_without_generating_another_set(self):
        row = self.stock.sets[0]
        row["S01"].tread.wear[8] = 1
        row["S02"].pressure.flat("RL")
        row["S03"].pressure.leak[1] = 0.1
        row["S04"].rubber.risk[1] = 1
        before = self.stock.to_dict()
        self.assertIsNone(self.stock.choose(0, 1, "race"))
        for code in ("S01", "S02", "S03", "S04"):
            self.assertFalse(row[code].usable)
            self.assertRaises(ValueError, self.stock.fit, 0, self.stint, code, "race")
        self.assertEqual(self.stock.to_dict(), before)

    def test_return_refit_and_report_preserve_readings_without_aliasing(self):
        s = self.stint
        self.stock.fit(0, s, "S02", "practice")
        self.assertIsNone(self.stock.choose(0, 1, "practice", code="S02"))
        self.assertRaises(ValueError, self.stock.fit, 0, Stint(1, 9), "S03", "practice")
        car = Car(0, 0, 0)
        car.vx, car.rpm, car._lat_g = 35, 7350, 0.9
        car.wheels = (Wheel(speed=35),) * 4
        for _ in range(round(60 / DT)):
            s.step(car, STRAIGHT, DRIVER, 1)
        self.assertTrue(s.heated)
        s.rubber.blister[2] = 0.27
        s.rubber.grain[5] = 0.18
        s.rubber.spots[1] = 0.2
        s.rubber.risk[1] = 0.36
        s.rubber.lock[2] = 0.2
        saved = self.stock.store(0, s, "practice")
        self.assertAlmostEqual(saved.km, 2.1)
        self.assertAlmostEqual(saved.age, 2.1)
        self.assertEqual(saved.status, "Scrubbed")
        self.assertEqual(saved.cycles, 1)
        self.assertFalse(saved.heated)
        self.assertEqual(saved.tread, s.tread)
        replay = Stint(2, 7)
        self.stock.load_report(0, replay, "S02")
        self.assertEqual(replay.pressure, s.pressure)
        next_run = Stint(1, 8, (18.5, 18, 16.5, 17))
        self.stock.fit(0, next_run, "S02", "qualifying")
        self.assertEqual(next_run.tread.temps, [58] * 12)
        self.assertEqual(next_run.pressure.psi, [18.5, 18, 16.5, 17])
        self.assertEqual(next_run.tread.wear, s.tread.wear)
        for label in ("grain", "blister", "spots", "risk"):
            self.assertEqual(getattr(next_run.rubber, label), getattr(s.rubber, label))
        self.assertFalse(any(next_run.rubber.lock))
        self.assertEqual(next_run.cycles, 1)
        self.assertEqual(
            self.stock.current(0, next_run).history, ["practice", "qualifying"]
        )
        next_run.service(None, 15, 1)
        self.assertEqual(next_run.set_id, "S02")
        self.assertEqual(next_run.age, saved.age)
        self.assertEqual(next_run.km, saved.km)
        next_run.wear = 0.94
        self.assertEqual(s.tread, saved.tread)

    def test_heat_cycle_needs_a_warm_casing_and_a_real_cooldown(self):
        for compound, hot, cold in ((1, 65, 45), (WET, 50, 35)):
            s = Stint(compound, 12)
            s.temp = 135
            for temp, count in (
                (hot - 1, 0),
                (cold, 0),
                (hot, 0),
                (hot - 3, 0),
                (hot + 10, 0),
                (cold, 1),
                (cold - 2, 1),
                (hot, 1),
                (cold - 2, 2),
            ):
                s.pressure.carcass[:] = [temp] * 4
                s.sample_cycle()
                self.assertEqual(s.cycles, count)
            s.service(compound, 10, 1)
            self.assertEqual(s.cycles, 0)
            self.assertFalse(s.heated)

    def test_scrubbing_eases_warmup_but_repeated_cycles_reduce_peak_grip(self):
        s = self.stint
        s.age = 2
        cold = s._grip()
        s.cycles = 1
        self.assertGreater(s._grip(), cold)
        s.temp = 90
        values = []
        for cycles in (0, 1, 2, 20, 50):
            s.cycles = cycles
            values.append(s._grip())
        self.assertGreater(values[0], values[1])
        self.assertGreater(values[1], values[2])
        self.assertGreater(values[2], values[3])
        self.assertEqual(values[3], values[4])

    def test_round_trip_retains_partial_heating_and_legacy_flat(self):
        s = self.stint
        s.age = 2
        s.pressure = Pressure(1, temp=84)
        s.pressure.flat(3)
        self.stock.adopt(0, s, length=3000)
        self.assertEqual(s.km, 6)
        raw = json.loads(json.dumps(self.stock.to_dict(), allow_nan=False))
        restored = Allocation.from_dict(raw)
        replica = deepcopy(s)
        restored.restore(0, replica)
        self.assertTrue(replica.heated)
        self.assertEqual(restored.current(0, replica).status, "Puncture")
        self.assertEqual(restored.to_dict(), raw)
        replica.pressure.carcass[:] = [40.0] * 4
        replica.sample_cycle()
        self.assertEqual(replica.cycles, 1)
        self.assertFalse(restored.store(0, replica, "race").usable)
        self.assertEqual(self.stock.to_dict(), raw)

    def test_damaged_inventory_records_are_rejected(self):
        for edit in (
            lambda obj: obj["sets"].pop(),
            lambda obj: obj["sets"][0].pop("W03"),
            lambda obj: obj["fitted"].__setitem__(0, "H01"),
            lambda obj: obj["sets"][0]["S03"].update(reserve="practice"),
            lambda obj: obj["sets"][0]["S03"].update(cycles=True),
            lambda obj: obj["sets"][0]["S03"].update(heated=True),
            lambda obj: obj["sets"][0]["S03"].update(age=-1),
            lambda obj: obj["sets"][0]["S03"].update(km=float("nan")),
            lambda obj: obj["sets"][0]["S03"].update(history=["race", "other"]),
            lambda obj: obj["sets"][0]["S03"].update(setup=[18, 19, 20]),
        ):
            raw = self.stock.to_dict()
            edit(raw)
            self.assertRaises(ValueError, Allocation.from_dict, raw)
