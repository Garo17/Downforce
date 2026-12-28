"""Annual UBV congress and provisional race classifications."""

import json
import tempfile
import unittest
from pathlib import Path

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.paddock.desk import GROUPS
from tests.campaign_fixture import ASSETS, campaign, result
from tests.test_campaign_safety import cases


def reload(c):
    return Career._decode(json.dumps(c.to_dict(), allow_nan=False))


class FederationTests(unittest.TestCase):
    def test_one_ballot_per_registered_entrant(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = CareerBook(Path(tmp), ASSETS)
            c = b.career = campaign()
            b.show("paddock")
            b.action("world:tab-1")
            b.action("world:lic-1")
            result(c)
            b.action("world:lic-2")
            self.assertEqual(len(c.season.register.teams), 4)
            result(c)
            f = c.world.federation
            p = f.active(c)[0]
            self.assertEqual(len(f.votes(c, p)), len(c.season.register.teams))
            b.action("world:group-"+str(next(i for i, pair in enumerate(GROUPS) if pair[0] == "Federation")))
            b.action("world:tab-1")
            b.action("world:vote-2")
            b.action("world:seek")
            self.assertEqual(p.vote, 1)
            self.assertEqual(p.canvassed, [c.teams[1]])
            for _ in range(10):
                result(c)
            entrants = c.season.register.teams.copy()
            c.advance()
            self.assertEqual(p.electorate, entrants)
            self.assertEqual(len(p.voices), len(set(entrants)))
            self.assertEqual(p.electorate.count("Palmer Sport"), 1)
            self.assertEqual(p.electorate.count(c.teams[0]), 1)
            self.assertTrue(p.closed)
            self.assertEqual(reload(c).world.federation, f)

    def test_refuelling_changes_at_the_winter_boundary(self):
        c = campaign()
        f = c.world.federation
        p = f.table(c, "Ban fuel stops", "Marshals request a review.", 0)
        f.cast(c, p, 1)
        self.assertTrue(c.era.rules.refuelling)
        for _ in range(12):
            result(c)
        for team in range(1, len(c.season.register.teams)):
            f.lobby(c, p, team)
        self.assertTrue(c.era.rules.refuelling)
        c.advance()
        self.assertTrue(p.carried)
        self.assertFalse(c.era.rules.refuelling)
        self.assertFalse(reload(c).era.rules.refuelling)

    def test_clubs_incidents_and_speed_trigger_independent_reviews(self):
        c = campaign()
        f = c.world.federation
        candidates = [d for d in f.clubs if d.nation not in f.allies]
        other = max(candidates, key=lambda d: d.interest).nation
        f.persuade(c, other)
        self.assertIn(other, f.allies)
        with self.assertRaises(ValueError):
            f.persuade(c, other)
        cases(c, {1: 2})
        self.assertTrue(any("Safety inquiry" in p.cause for p in f.motions))
        result(c, prepare=lambda gp: setattr(gp.track, "length", 2500))
        self.assertEqual({p.rule for p in f.motions}, {"Limit engine power", "Crash protection"})
        self.assertGreater(f.maximum, 200)
        c = campaign()
        for _ in range(3):
            result(c, order=(1, 0, 2, 3, 4, 5))
        self.assertTrue(any("successive victories" in p.cause for p in c.world.federation.motions))

    def test_amended_finish_confirmed_or_restored_on_appeal(self):
        for seed, restored in ((121, False), (139, True)):
            c = campaign(seed=seed)
            court = c.world.tribunal
            court.lodge(c, 2, "Engine output")
            self.assertTrue(court.pending(c.year, 1))
            with self.assertRaises(ValueError):
                court.hear(c, court.cases[0])
            raw = result(c)
            self.assertEqual(raw.winner, 5)
            court.hear(c, court.cases[0])
            self.assertIsNone(c.season.records[0].finish[5])
            self.assertEqual(c.season.records[0].winner, 3)
            self.assertEqual(next(x for x in c.season.standings(True) if x.index == 2).points, 0)
            c = reload(c)
            court = c.world.tribunal
            court.appeal(c, court.cases[0])
            self.assertFalse(court.pending(c.year, 1))
            self.assertEqual(c.season.records[0] == raw, restored)
            self.assertEqual(c.season.records[0].winner, 5 if restored else 3)
            self.assertEqual(court.sheets[0].times, list(raw.finish))
            with self.assertRaises(ValueError):
                court.appeal(c, court.cases[0])
            for _ in range(11):
                result(c)
            c.advance()
            self.assertEqual(c.history[0].season.records, reload(c).history[0].season.records)

    def test_exclusion_of_constructor_leaves_driver_points(self):
        c = campaign()
        court = c.world.tribunal
        raw = result(c, order=(0, 1, 2, 3, 4, 5))
        q = court.investigate(c, 0, 95, "Sealed drawings in the workshop.")
        court.hear(c, q)
        self.assertEqual(q.ruling, "Title exclusion")
        self.assertEqual(q.amount, 60)
        self.assertEqual(c.season.standings(True)[-1].index, 0)
        self.assertEqual(c.season.standings(True)[-1].points, 0)
        self.assertEqual(c.season.standings()[0].points, 9)
        self.assertEqual(c.season.records[0], raw)
        self.assertEqual(reload(c).season.register.excluded, [0])

    def test_tampered_original_timing_sheet_rejected(self):
        c = campaign(seed=121)
        court = c.world.tribunal
        result(c)
        court.lodge(c, 2, "Engine output", previous=True)
        court.hear(c, court.cases[0])
        raw = c.to_dict()
        raw["campaign"]["tribunal"]["sheets"][0]["times"][3] = 1
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(raw))
