"""Research, homologation, race records and old saves across the first aero seasons."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from downforce.aerodynamics import Wing
from downforce.career import Career
from downforce.technology import BARE
from tests.test_career import finish
from tests.test_championship import race


def registered_1967(seed):
    c = Career(seed)
    c.sign(0, 0, 30, 0, 3)
    c.sign(1, 1, 24, 0, 3)
    c.register()
    return c


def winter_1968(seed=1967):
    c = registered_1967(seed)
    finish(c)
    c.advance()
    return c


def race_round(c):
    gp, qualifying = race(c.season)
    gp.wings = qualifying.wings = c.season.race_options().get("wings", BARE)
    c.record(gp, qualifying)


class TechnologyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "career.json"

    def reload(self, c):
        c.save(self.path)
        loaded = Career.load(self.path)
        self.assertFalse(loaded.recovered)
        self.assertEqual(loaded.to_dict(), c.to_dict())
        self.assertEqual(loaded.season.race_options(), c.season.race_options())
        return loaded

    def test_first_winter_unlocks_both_cars_and_maintains_contracts(self):
        c = registered_1967(1967)
        self.assertEqual(c.year, 1967)
        cash = c.funds
        with self.assertRaises(ValueError):
            c.aero.commission(c, "aero")
        self.assertEqual(c.funds, cash)
        finish(c)
        self.assertEqual(c.aero.rounds, [BARE] * 12)
        c.advance()
        self.assertTrue(c.winter)
        self.assertEqual(c.year, 1968)
        self.assertEqual([d.years for d in c.market.seats[:2]], [2, 2])
        self.assertEqual(c.history[0].fitments, (BARE,) * 12)
        self.assertEqual(c.aero.rounds, [])
        cash = c.funds
        c.aero.commission(c, "aero-rig")
        prototype = c.aero.wings[0]
        self.assertEqual((prototype.stage, prototype.front, prototype.rear), (1, 0, 2))
        self.assertGreaterEqual(prototype.quality, 101)
        self.assertEqual(c.aero.wings, (prototype, prototype) + BARE[2:])
        self.assertEqual(c.funds, cash - 66)
        c.aero.commission(c, "aero")
        self.assertEqual(c.funds, cash - 66 - 34)
        self.assertEqual(c.aero.stage, 2)
        self.assertGreater(c.aero.wings[0].front, 0)
        self.assertIsNone(c.pending)
        c = self.reload(c)
        c.register()
        self.assertEqual(c.season.race_options()["wings"], c.aero.wings)
        race_round(c)
        self.assertEqual(c.aero.first, (1968, 1, 0))

    def test_wages_reserved_and_refinements_keep_individual_angles(self):
        c = winter_1968()
        c.funds = c.reserved + 41
        for project in ("aero", "aero-rig", "turbo"):
            with self.assertRaises(ValueError):
                c.aero.commission(c, project)
        self.assertEqual(c.available, 41)
        c.funds += 1
        c.aero.commission(c, "aero")
        self.assertEqual(c.available, 0)
        c = winter_1968()
        c.aero.commission(c, "aero")
        c.aero.commission(c, "aero")
        w = c.aero.wings[0]
        pair = (replace(w, front=1), replace(w, rear=3))
        c.aero.apply(c, pair)
        cash = c.funds
        c.aero.commission(c, "aero-rig")
        self.assertEqual(c.funds, cash - 56)
        quality = c.aero.wings[0].quality
        self.assertGreater(quality, w.quality)
        self.assertEqual(c.aero.wings[:2], tuple(replace(x, quality=quality) for x in pair))
        for _ in range(4):
            if c.aero.wings[0].quality < 125:
                c.aero.commission(c, "aero-rig")
        self.assertEqual(c.aero.wings[0].quality, 125)
        with self.assertRaises(ValueError):
            c.aero.commission(c, "aero")

    def test_queued_research_survives_save_and_uses_the_shared_workshop(self):
        c = winter_1968()
        c.register()
        cash = c.funds
        c.aero.commission(c, "aero")
        self.assertEqual(c.pending, ("aero", 2))
        self.assertEqual(c.funds, cash - 42)
        with self.assertRaises(ValueError):
            c.develop("engine")
        with self.assertRaises(ValueError):
            c.aero.commission(c, "aero-rig")
        race_round(c)
        self.assertEqual(c.aero.stage, 0)
        loaded = self.reload(c)
        for career in (c, loaded):
            race_round(career)
            self.assertIsNone(career.pending)
            self.assertEqual(career.aero.stage, 1)
            self.assertEqual(career.funds, cash - 42)
            self.assertEqual([g[0].stage for g in career.aero.rounds], [0, 0])
            race_round(career)
            self.assertEqual(career.aero.rounds[2][0].stage, 1)
        self.assertEqual(loaded.to_dict(), c.to_dict())
        c.develop("chassis")
        with self.assertRaises(ValueError):
            c.aero.commission(c, "aero")
        while len(c.season.records) < 10:
            race_round(c)
        with self.assertRaises(ValueError):
            c.aero.commission(c, "aero")

    def test_weekend_lock_and_mismatched_qualifying_or_race(self):
        c = winter_1968()
        c.aero.commission(c, "aero")
        c.register()
        w = c.aero.wings[0]
        for fake in (Wing(), replace(w, stage=2), replace(w, quality=125)):
            with self.assertRaises(ValueError):
                c.aero.apply(c, (w, fake))
        c.season.checkpoint = {"learned": [1] * 6}
        with self.assertRaises(ValueError):
            c.aero.commission(c, "aero")
        parked = replace(w, rear=0)
        c.aero.apply(c, (parked, parked))
        c.season.checkpoint["grid"] = list(range(6))
        c = self.reload(c)
        with self.assertRaises(ValueError):
            c.aero.apply(c, (w, w))
        for mismatch in range(2):
            runs = race(c.season)
            runs[mismatch].wings = BARE
            with self.assertRaises(ValueError):
                c.record(*runs)
            self.assertFalse(c.season.records or c.aero.rounds)
        race_round(c)
        self.assertIsNone(c.aero.first)
        c.aero.apply(c, (parked, replace(w, rear=3)))
        self.assertEqual(c.aero.rounds[0][:2], (parked, parked))
        finish(c)
        with self.assertRaises(ValueError):
            c.aero.apply(c, (w, w))

    def test_rivals_invent_wings_or_accelerate_after_a_public_debut(self):
        for seed in (1, 2):
            independent, following = winter_1968(seed), winter_1968(seed)
            following.aero.commission(following, "aero")
            for c in (independent, following):
                c.register()
                finish(c)
                self.assertTrue(all(w.stage == 2 for w in c.aero.wings[2:]))
                self.assertEqual(c.aero.rounds[0][2:], BARE[2:])
            self.assertEqual(independent.aero.first[2], 1 + seed % 2)
            self.assertEqual(following.aero.first, (1968, 1, 0))
            self.assertTrue(any(w.stage == 0 for w in independent.aero.rounds[3][2:]))
            self.assertTrue(all(w.stage == 1 for w in following.aero.rounds[3][2:]))

    def test_free_low_mount_conversion_preserves_archived_grids(self):
        c = winter_1968()
        c.aero.commission(c, "aero")
        c.register()
        finish(c)
        high = c.aero.wings
        c.advance()
        self.assertEqual(c.year, 1969)
        self.assertEqual(c.history[1].fitments[-1], high)
        self.assertEqual(c.aero.wings, high)
        self.assertEqual(c.aero.first, (1968, 1, 0))
        c.register()
        cash = c.funds
        for _ in range(2):
            with self.assertRaises(ValueError):
                c.aero.commission(c, "aero")
            race_round(c)
            c = self.reload(c)
        low = tuple(replace(w, stage=3) for w in high)
        self.assertEqual(c.aero.rounds, [high, high])
        self.assertEqual(c.season.race_options()["wings"], low)
        self.assertEqual(c.funds, cash)
        finish(c)
        c.advance()
        c = self.reload(c)
        self.assertEqual(c.year, 1970)
        self.assertEqual(c.history[2].fitments, (high, high) + (low,) * 10)
        self.assertEqual(c.aero.wings, low)

    def test_late_adopter_builds_low_wings_directly(self):
        c = winter_1968()
        c.register()
        finish(c)
        c.advance()
        c.register()
        race_round(c)
        race_round(c)
        self.assertEqual(c.aero.wings[:2], BARE[:2])
        cash = c.funds
        c.aero.commission(c, "aero")
        self.assertEqual(c.funds, cash - 56)
        race_round(c)
        race_round(c)
        self.assertEqual(c.aero.stage, 3)

    def test_v09_migration_keeps_old_grid_archive_and_mechanical_project(self):
        c = winter_1968()
        c.register()
        c.develop("engine")
        race_round(c)
        c.season.checkpoint = {"grid": list(range(6))}
        legacy = c.to_dict()
        legacy["version"] = 1
        del legacy["aero"]
        del legacy["history"][0]["fitments"]
        self.path.write_text(json.dumps(legacy), encoding="utf8")
        original = self.path.read_bytes()
        loaded = Career.load(self.path)
        self.assertEqual(loaded.to_dict()["version"], 3)
        self.assertEqual(loaded.history[0].fitments, (BARE,) * 12)
        self.assertEqual(loaded.aero.rounds, [BARE])
        self.assertEqual(loaded.season.race_options()["wings"], BARE)
        self.assertEqual(loaded.pending, ("engine", 2))
        loaded = self.reload(loaded)
        race_round(loaded)
        self.assertEqual(loaded.designs[0].engine, c.designs[0].engine + 1)
        self.assertTrue(any(w.fitted for w in loaded.aero.wings[2:]))
        self.reload(loaded)
        (original_copy,) = (self.path.parent / "history").glob("career-v0.9-*.json")
        self.assertEqual(original_copy.read_bytes(), original)

    def test_bad_active_or_archived_specifications_recover_last_valid_save(self):
        c = winter_1968()
        c.aero.commission(c, "aero")
        c.register()
        race_round(c)
        c.save(self.path)
        for damage in ("premature", "missing", "unmatched", "banned", "debut"):
            bad = c.to_dict()
            if damage == "premature":
                bad["history"][0]["fitments"][0] = bad["aero"]["wings"]
            elif damage == "missing":
                bad["aero"]["rounds"].clear()
            elif damage == "unmatched":
                bad["aero"]["wings"][1]["quality"] = 125
            elif damage == "debut":
                bad["aero"]["first"] = (1968, 1, 2)
            else:
                for w in bad["aero"]["wings"][:2]:
                    w["stage"] = 3
            self.path.write_text(json.dumps(bad), encoding="utf8")
            with self.subTest(damage=damage):
                recovered = Career.load(self.path)
                self.assertTrue(recovered.recovered)
                self.assertEqual(recovered.to_dict(), c.to_dict())
