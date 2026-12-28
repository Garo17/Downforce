"""Season rules and recovery. Minimal race data makes countback scenarios reproducible."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as State
from unittest.mock import patch

from downforce.championship import CALENDAR, Season
from downforce.grand_prix import POINTS


def race(season, order=(0, 1, 2, 3, 4, 5), retired=()):
    grid = [1, 0, 2, 3, 4, 5]
    track = State(path=Path(CALENDAR[len(season.records)] + ".png"))
    race = State(
        done=True,
        order=list(order),
        finish=[None if i in retired else 170 + order.index(i) for i in range(6)],
        timers=[State(laps=season.laps - (i in retired)) for i in range(6)],
    )
    weather = State(mode=season.weather, wet=False, forecast=State(events=[]))
    gp = State(
        seed=season.round_seed(),
        track=track,
        start=grid,
        laps=season.laps,
        race=race,
        weather=weather,
        reliability=State(mode=season.reliability),
        reasons=["Engine" if i in retired else "" for i in range(6)],
        fastest=(3, 31.2),
    )
    qual = State(
        qualifying=True,
        done=True,
        order=grid.copy(),
        seed=gp.seed,
        track=track,
        best=[32 + grid.index(i) * 0.1 for i in range(6)],
    )
    return gp, qual


class ChampionshipTests(unittest.TestCase):
    def setUp(self):
        self.season = Season(1967)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "support" / "season.json"

    def test_empty_tables_and_reproducible_seeds(self):
        self.assertEqual(len(CALENDAR), 12)
        self.assertEqual(len(set(CALENDAR)), 12)
        s = self.season
        for teams in (False, True):
            rows = s.standings(teams)
            self.assertEqual([r.index for r in rows], list(range(3 if teams else 6)))
            self.assertTrue(all(r.points == 0 and not r.dropped and not r.scores for r in rows))
        seeds = [Season(2**32 - 1).round_seed(k) for k in range(12)]
        self.assertEqual(len(set(seeds)), 12)
        self.assertTrue(all(0 <= seed < 2**32 for seed in seeds))
        self.assertEqual(s.seed, s.round_seed())
        with self.assertRaises(ValueError):
            s.standings(through=1)

    def test_finishing_points_and_statistics_are_independent(self):
        s = self.season
        gp, qual = race(s, retired=(4, 5))
        gp.weather.forecast.events = [(55, True)]
        result = s.record(gp, qual)
        self.assertEqual(result.weather, "MIXED")
        self.assertEqual(result.winner, 0)
        self.assertEqual(result.pole, 1)
        self.assertEqual(result.points, (9, 6, 4, 3, 0, 0))
        self.assertEqual(result.fastest, (3, 31.2))
        gp.race.order.clear()
        qual.best.clear()
        self.assertEqual(result.order, tuple(range(6)))
        self.assertEqual(result.qualifying[1], 32)
        self.assertEqual(result.reasons[4], "Engine")
        rows = s.standings()
        self.assertEqual([r.points for r in rows], list(result.points))
        self.assertEqual((rows[0].wins, rows[1].poles, rows[3].fastest), (1, 1, 1))
        teams = s.standings(True)
        self.assertEqual([r.points for r in teams], [15, 7, 0])
        self.assertEqual([r.podiums for r in teams], [2, 1, 0])
        self.assertEqual([r.retirements for r in teams], [0, 0, 2])
        self.assertEqual([r.fastest for r in teams], [0, 1, 0])
        self.assertEqual(teams[0].poles, 1)

    def test_all_retired_no_pole_and_no_fastest_lap(self):
        s = self.season
        gp, qual = race(s, retired=range(6))
        gp.fastest = None
        qual.best = [None] * 6
        result = s.record(gp, qual)
        self.assertIsNone(result.winner)
        self.assertIsNone(result.pole)
        self.assertEqual(sum(result.points), 0)
        self.assertEqual(sum(r.wins for r in s.standings()), 0)
        self.assertEqual(sum(r.retirements for r in s.standings()), 6)
        gp, _ = race(s)
        result = s.record(gp)
        self.assertIsNone(result.pole)
        self.assertEqual(result.points, POINTS)

    def test_driver_discards_only_apply_after_ten_and_never_to_constructor(self):
        s = self.season
        gp, _ = race(s, (1, 2, 3, 4, 5, 0), retired=(0,))
        s.record(gp)
        for _ in range(9):
            s.record(*race(s))
        self.assertFalse(s.standings()[0].dropped)
        gp, _ = race(s, (1, 2, 3, 4, 5, 0))
        s.record(gp)
        self.assertEqual(s.standings()[0].dropped, (0,))
        s.record(*race(s))
        self.assertTrue(s.complete)
        row = s.standings()[0]
        self.assertEqual((row.index, row.points, row.gross, row.dropped), (0, 90, 91, (0, 10)))
        self.assertEqual(row.scores, [0] + [9] * 9 + [1, 9])
        team = s.standings(True)[0]
        self.assertEqual(team.points, 9 + 15 * 10 + 10)
        self.assertEqual(team.gross, team.points)
        self.assertFalse(team.dropped)
        self.assertEqual(s.standings(through=10)[0].points, 81)
        self.assertFalse(s.standings(through=0)[0].scores)
        self.assertEqual(s.standings()[1].dropped, (9, 11))
        with self.assertRaises(ValueError):
            s.record(gp)
        s.save(self.path)
        loaded = Season.load(self.path)
        self.assertEqual(loaded.records, s.records)
        self.assertEqual(loaded.standings(), s.standings())
        self.assertEqual(loaded.standings(True), s.standings(True))

    def test_countback_uses_placings_then_recency(self):
        s = self.season
        s.record(*race(s))
        s.record(*race(s, (2, 3, 1, 4, 5, 0)))
        rows = s.standings()
        self.assertEqual([r.points for r in rows[:3]], [13, 10, 10])
        self.assertEqual([r.index for r in rows[:3]], [2, 0, 1])
        s = Season(1)
        s.record(*race(s))
        s.record(*race(s, (1, 0, 2, 3, 4, 5)))
        self.assertEqual([r.index for r in s.standings()[:2]], [1, 0])
        s = Season(1)
        s.record(*race(s, (2, 0, 1, 4, 5, 3)))
        self.assertEqual([r.index for r in s.standings(True)], [1, 0, 2])

    def test_wrong_incomplete_or_duplicate_weekends_leave_season_intact(self):
        s = self.season
        s.checkpoint = {"learned": [2] * 6}
        for key, value in (("seed", 123), ("laps", 20), ("track", State(path=Path("Jasmine.png")))):
            gp, _ = race(s)
            setattr(gp, key, value)
            with self.assertRaises(ValueError):
                s.record(gp)
        gp, qual = race(s)
        gp.race.done = False
        with self.assertRaises(ValueError):
            s.record(gp)
        gp.race.done = True
        qual.order.reverse()
        with self.assertRaises(ValueError):
            s.record(gp, qual)
        self.assertEqual(s.records, [])
        self.assertEqual(s.checkpoint["learned"], [2] * 6)
        s.record(gp)
        self.assertIsNone(s.checkpoint)
        with self.assertRaises(ValueError):
            s.record(gp)
        self.assertEqual(len(s.records), 1)

    def test_backup_recovers_good_data_even_after_failed_write(self):
        s = self.season
        path = self.path
        with self.assertRaises(FileNotFoundError):
            Season.load(path)
        s.record(*race(s))
        s.checkpoint = {"plans": [[{"lap": 3, "compound": 1}]]}
        s.save(path)
        first = Season.load(path)
        self.assertEqual(first.checkpoint, s.checkpoint)
        s.record(*race(s))
        s.save(path)
        self.assertEqual(len(Season.load(path).records), 2)
        path.write_bytes(b"not json")
        restored = Season.load(path)
        self.assertTrue(restored.recovered)
        self.assertEqual(restored.records, first.records)
        with (
            patch.object(Path, "replace", side_effect=OSError("disk error")),
            self.assertRaises(OSError),
        ):
            restored.save(path)
        self.assertEqual(Season.load(path).records, first.records)
        self.assertEqual(set(path.parent.iterdir()), {path, path.with_suffix(".bak")})
        restored.save(path)
        self.assertFalse(Season.load(path).recovered)
        path.unlink()
        self.assertTrue(Season.load(path).recovered)

    def test_save_schema_rejects_malformed_columns_version_and_duplicate_round(self):
        s, path = self.season, self.path
        s.record(*race(s))
        s.save(path)
        original = path.read_bytes()
        path.with_suffix(".bak").unlink()
        for key, value in (
            ("order", [1] * 6),
            ("order", [1, 0, 2, 3, 4, 5]),
            ("seed", 2),
            ("track", "Mizuki"),
            ("finish", [float("nan")] * 6),
            ("reasons", ["OK"]),
            ("grid", [False, 1, 2, 3, 4, 5]),
            ("fastest", [12, 1]),
        ):
            data = json.loads(original)
            data["records"][0][key] = value
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                Season.load(path)
        for key, value in (
            ("version", 20),
            ("records", json.loads(original)["records"] * 2),
            ("checkpoint", "bad"),
        ):
            data = json.loads(original)
            data[key] = value
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                Season.load(path)

    def test_new_season_recovery_does_not_restore_last_year(self):
        self.season.save(self.path)
        Season(123).save(self.path)
        self.path.write_bytes(b"truncated")
        saved = Season.load(self.path)
        self.assertTrue(saved.recovered)
        self.assertEqual(saved.seed, 123)

    def test_invalid_season_parameters(self):
        for args in [(-1,), (2**32,), (False,), (42, 6), (42, 1, "hail"), (42, 1, "dry", "trial")]:
            with self.assertRaises(ValueError):
                Season(*args)
