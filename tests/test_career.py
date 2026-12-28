"""Career finances and winter transitions using full twelve-round classifications."""

import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from downforce.career import Career
from downforce.engineering import Design
from tests.test_championship import race


def register(c):
    c.sign(0, 0, 30, 2, 3)
    c.sign(1, 1, 20, 1, 1)
    c.register()


def finish(c, order=(0, 1, 2, 3, 4, 5)):
    while not c.season.complete:
        c.record(*race(c.season, order))


class CareerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "local" / "career.json"

    def reload(self, c):
        c.save(self.path)
        loaded = Career.load(self.path)
        self.assertFalse(loaded.recovered)
        self.assertEqual(loaded.to_dict(), c.to_dict())
        self.assertEqual(loaded.season.race_options(), c.season.race_options())
        return loaded

    def test_founder_sets_resources_and_grid_is_seeded(self):
        origins = [(345, Design()), (290, Design(chassis=2)), (280, Design(engine=2, reliability=1))]
        for origin, (cash, design) in enumerate(origins):
            c = Career(1967, "  Apex GP  ", 3, origin)
            self.assertEqual(c.teams[0], "Apex GP")
            self.assertEqual(len(set(c.teams)), 3)
            self.assertEqual(c.paint, 3)
            self.assertEqual((c.funds, c.reserved, c.available), (cash, 40, cash - 40))
            self.assertEqual(c.designs[0], design)
            self.assertEqual(c.to_dict(), Career(1967, "Apex GP", 3, origin).to_dict())
            self.assertTrue(c.winter)
            self.assertFalse(c.can_simulate)
        for args in (
            (-1,),
            (1, "Bad/name"),
            (1, "X"),
            (1, "Longer than fourteen"),
            (1, "Apex", 4),
            (1, "Apex", 0, -1),
            (1, "Apex", 0, 0, 2),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                Career(*args)

    def test_registration_rejects_vacancies_and_only_counts_qualified_races_once(self):
        c = Career(1967)
        with self.assertRaises(ValueError):
            c.register()
        with self.assertRaises(ValueError):
            c.record(*race(c.season))
        c.sign(0, 0, 20, 0, 1)
        with self.assertRaises(ValueError):
            c.register()
        c = self.reload(c)
        c.sign(1, 1, 20, 0, 1)
        c.register()
        self.assertTrue(c.can_simulate)
        self.assertEqual(
            c.season.race_options(),
            {"field": c.market.entries, "teams": c.teams, "designs": tuple(c.designs), "era": c.era},
        )
        with self.assertRaises(ValueError):
            c.register()
        with self.assertRaises(ValueError):
            c.sign(0, 3, 60, 0, 1)
        gp, grid = race(c.season)
        with self.assertRaises(ValueError):
            c.record(gp, None)
        c.record(gp, grid)
        with self.assertRaises(ValueError):
            c.record(gp, grid)
        with self.assertRaises(ValueError):
            c.advance()
        self.assertEqual((len(c.season.records), len(c.history), c.year), (1, 0, 1967))

    def test_both_empty_seats_remain_affordable_after_last_legal_purchase(self):
        c = Career(191, origin=2)
        for part in ("chassis", "chassis", "chassis", "reliability", "reliability"):
            c.develop(part)
        self.assertEqual((c.funds, c.reserved, c.available), (40, 40, 0))
        self.assertEqual(c.designs[0], Design(2, 3, 3))
        before = json.dumps(c.to_dict())
        with self.assertRaises(ValueError):
            c.develop("engine")
        with self.assertRaises(ValueError):
            c.sign(0, 0, 21, 0, 1)
        with self.assertRaises(ValueError):
            c.sign(0, 0, 20, 1, 1)
        self.assertEqual(json.dumps(c.to_dict()), before)
        for seat in range(2):
            rookie = next(d for d in c.market.active if c.market.seat(d.id) is None and d.ask == 20)
            c.sign(seat, rookie.id, 20, 0, 1)
            self.assertEqual(c.available, 0)
        c.register()
        finish(c, (2, 3, 4, 5, 0, 1))
        self.assertEqual(c.review().balance, 0)
        c.advance()
        self.assertEqual((c.funds, c.available), (270, 230))
        self.assertEqual(c.market.seats[:2], [None, None])

    def test_fees_deduct_once_and_payroll_is_reserved_before_registration(self):
        c = Career(5)
        c.sign(0, 0, 30, 0, 2)
        rival = c.market.seats[2]
        terms = (0, rival.driver, 70, 2, 2)
        q = c.market.quote(*terms)
        expected = c.balance_after(0, q)
        self.assertEqual(c.funds, 345)
        self.assertEqual(q.fee, q.buyout + 30)
        self.assertEqual(c.sign(*terms), q)
        self.assertEqual((c.funds, c.reserved, c.available), (345 - q.fee, 114, expected))
        self.assertIsNone(c.market.seats[2])
        c = self.reload(c)
        c.sign(1, 1, 20, 0, 1)
        c.register()
        self.assertEqual(c.funds, 345 - q.fee)
        self.assertEqual(c.due, 90)
        self.assertEqual(c.season.race_options()["field"][0], c.market.drivers[rival.driver].entry)
        self.assertEqual(len(set(c.market.entries)), 6)

    def test_engine_limit_across_two_winters(self):
        c = Career(202)
        for _ in range(5):
            c.develop("engine")
        self.assertEqual((c.funds, c.available), (45, 5))
        for seat in (0, 1):
            c.sign(seat, seat, 20, 0, 1)
        c.register()
        finish(c)
        c.advance()
        self.assertEqual(c.funds, 335)
        for _ in range(3):
            c.develop("engine")
        self.assertEqual(c.designs[0].engine, 8)
        self.assertEqual(c.funds, 83)
        with self.assertRaises(ValueError):
            c.develop("engine")
        self.assertEqual((c.funds, c.designs[0].engine), (83, 8))

    def test_development_timing_and_rival_programmes_survive_reload(self):
        c = Career(6)
        self.assertEqual(c.price("engine"), 48)
        c.develop("engine")
        self.assertEqual((c.funds, c.designs[0].hp, c.price("engine")), (297, 448, 54))
        self.assertIsNone(c.pending)
        register(c)
        rivals = c.designs[1:]
        c.season.checkpoint = {"round": 1}
        self.assertFalse(c.can_simulate)
        with self.assertRaises(ValueError):
            c.develop("chassis")
        c.season.checkpoint = None
        c.develop("chassis")
        self.assertEqual(c.pending, ("chassis", 2))
        with self.assertRaises(ValueError):
            c.develop("reliability")
        c.record(*race(c.season))
        c = self.reload(c)
        self.assertEqual(c.funds, 253)
        self.assertEqual(c.season.race_options()["designs"][0].kg, 600)
        c.record(*race(c.season))
        self.assertIsNone(c.pending)
        self.assertEqual(c.season.race_options()["designs"][0].kg, 596)
        for n in range(3, 10):
            c.record(*race(c.season))
            for old, new in zip(rivals, c.designs[1:]):
                self.assertEqual(sum(asdict(new).values()) - sum(asdict(old).values()), n // 4)
        c.develop("reliability")
        self.assertEqual(c.pending, ("reliability", 11))
        c.record(*race(c.season))
        self.assertEqual(c.designs[0].reliability, 0)
        c.record(*race(c.season))
        self.assertEqual(c.designs[0].reliability, 1)
        with self.assertRaises(ValueError):
            c.develop("engine")
        finish(c)
        with self.assertRaises(ValueError):
            c.develop("engine")
        self.assertFalse(c.can_simulate)

    def test_win_bonuses_prize_money_and_capped_carryover(self):
        for pos, prize in enumerate((90, 55, 30), 1):
            c = Career(73)
            register(c)
            self.assertEqual((c.reserved, c.due), (86, 50))
            ahead = [2, 3, 4, 5][: 2 * (pos - 1)]
            rest = [i for i in range(2, 6) if i not in ahead]
            finish(c, (*ahead, 0, 1, *rest))
            bonus = 24 if pos == 1 else 0
            self.assertEqual(c.due, 50 + bonus)
            self.assertEqual(c.position, pos)
            report = c.review()
            self.assertEqual(report.constructor, 0 if pos == 1 else 1)
            self.assertEqual((report.prize, report.balance), (prize, 345 - 50 - bonus))
            c.advance()
            self.assertEqual(c.funds, 240 + prize + 100)
            self.assertEqual(c.market.seats[0].years, 2)
            self.assertIsNone(c.market.seats[1])
            self.assertEqual((c.reserved, c.due), (74, 30))
            self.assertEqual(c.history[0], report)
            self.assertEqual(c.season.records, [])

    def test_archive_keeps_original_champion_and_car_after_transfer(self):
        c = Career(1967)
        c.sign(0, 5, 70, 0, 1)
        c.sign(1, 0, 24, 0, 3)
        c.register()
        finish(c)
        names = tuple(entry.name for entry in c.market.entries)
        report = c.review()
        c.advance()
        self.assertIn(c.market.seat(5), range(2, 6))
        c.develop("engine")
        free = next(d for d in c.market.active if d.ask == 20 and c.market.seat(d.id) is None)
        c.sign(0, free.id, 20, 0, 1)
        c.register()
        c = self.reload(c)
        (old,) = c.history
        self.assertEqual(old.names, names)
        self.assertEqual(old.champion, names[0])
        self.assertEqual(old.contracts[0]["driver"], 5)
        self.assertEqual(old.to_dict(), report.to_dict())
        self.assertNotEqual(old.champion, c.market.entries[0].name)
        self.assertEqual(c.market.entries[c.market.seat(5)].name, old.champion)
        self.assertEqual((old.designs[0].hp, c.designs[0].hp), (440, 448))

    def test_all_33_years_with_retooling_and_final_review(self):
        c = Career(2**32 - 1, "Beacon", 1, 1, 1, "rain", "off")
        seed_history = set()
        for year in range(1967, 2000):
            self.assertEqual(c.year, year)
            self.assertTrue(c.winter)
            self.assertEqual(
                (c.season.laps, c.season.weather, c.season.reliability), (1, "rain", "off")
            )
            self.assertEqual(c.designs[0].chassis, 2 if year < 1970 else 0)
            seed_history.add(c.season.seed)
            for seat in (0, 1):
                c.sign(seat, seat, 84, 3, 3)
            c.register()
            self.assertEqual(c.reserved, 240)
            finish(c)
            if year < 1999:
                c.advance()
            if year in (1969, 1985, 1999):
                c = self.reload(c)
        self.assertEqual(len(seed_history), 33)
        reports = [*c.history, c.review()]
        self.assertEqual(len(reports), 33)
        self.assertEqual(sum(len(y.season.records) for y in reports), 396)
        self.assertTrue(c.market.finished)
        self.assertEqual(c.roster()[0].starts, 396)
        self.assertEqual(c.roster()[0].titles, 33)
        self.assertTrue(all(y.champion == c.market.drivers[0].name for y in reports))
        self.assertFalse(c.can_simulate)
        with self.assertRaises(ValueError):
            c.advance()
        self.assertEqual(c.year, 1999)

    def test_backup_recovery_failed_write_and_new_career_reset(self):
        c = Career(21)
        c.save(self.path, fresh=True)
        first = json.dumps(c.to_dict())
        c.develop("engine")
        c.save(self.path)
        backup = self.path.with_suffix(".bak")
        recovered_bytes = backup.read_bytes()
        self.path.write_bytes(b"truncated")
        restored = Career.load(self.path)
        self.assertTrue(restored.recovered)
        self.assertEqual(json.dumps(restored.to_dict()), first)
        with (
            patch.object(Path, "replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            restored.save(self.path)
        self.assertEqual(backup.read_bytes(), recovered_bytes)
        self.assertTrue(restored.recovered)
        self.assertEqual(set(self.path.parent.iterdir()), {self.path, backup})
        restored.develop("chassis")
        restored.save(self.path)
        self.assertFalse(restored.recovered)
        self.assertEqual(backup.read_bytes(), recovered_bytes)
        self.assertEqual(Career.load(self.path).designs, restored.designs)
        Career(22).save(self.path, fresh=True)
        self.path.write_bytes(b"{")
        self.assertEqual(Career.load(self.path).seed, 22)
        backup.write_bytes(b"{")
        with self.assertRaises(ValueError):
            Career.load(self.path)

    def test_reject_corruption_in_active_and_archived_seasons(self):
        c = Career(14)
        register(c)
        finish(c)
        c.advance()
        payload = json.dumps(c.to_dict())
        edits = (
            lambda x: x.update(version=99),
            lambda x: x.update(paint=9),
            lambda x: x.update(funds=0),
            lambda x: x.update(pending=["engine", 4]),
            lambda x: x["designs"][0].update(chassis=9),
            lambda x: x["teams"].pop(),
            lambda x: x["market"].update(seed=15),
            lambda x: x["market"]["seats"][0].update(driver=999),
            lambda x: x["season"].update(seed=42),
            lambda x: x["history"].clear(),
            lambda x: x["history"][0]["season"]["records"].pop(),
            lambda x: x["history"][0]["season"]["records"][0].update(track="Unknown"),
            lambda x: x["history"][0]["contracts"][0].update(years=-2),
            lambda x: x["history"][0]["contracts"][0].update(driver=1),
            lambda x: x["history"][0]["contracts"][1].update(driver=999),
            lambda x: x["history"][0]["names"].__setitem__(0, "Wrong Champion"),
            lambda x: x["history"][0]["names"].pop(),
        )
        for index, edit in enumerate(edits):
            raw = json.loads(payload)
            edit(raw)
            with self.subTest(case=index), self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))
