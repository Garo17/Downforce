"""Contracts affect the normal practice, qualifying and GP entry points."""

import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pygame as pg

from downforce import timed_checkpoint
from downforce.grand_prix import GrandPrix
from downforce.paddock import billboards, rubber
from downforce.paddock.records import load
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import WET, Stint
from downforce.storm import Conditions
from downforce.timed_runs import TimedRun
from downforce.track import RUNOFF, Track
from tests.campaign_fixture import campaign


class TyreSupplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        path = Path(directory.name) / "Test Circuit.png"
        paint = pg.Surface((424, 290))
        paint.fill((82, 127, 62))
        pg.draw.ellipse(paint, "white", (33, 37, 358, 216), 29)
        pg.image.save(paint, path)
        cls.track = Track(path)
        cls.practice = Practice(cls.track)

    def test_contracts_and_deterministic_later_entry(self):
        c = campaign()
        b = SimpleNamespace(career=c)
        c.season.register.filed.owners[5] = 15  # a newcomer in a long entry book
        original = rubber.specification(c)
        self.assertEqual(original["tyre_billboards"], [rubber.SHITYEAR, rubber.SLICK_WILLIES])
        self.assertIsNotNone(rubber.action(b, "tyre-sign-slick_willies", "Tyre suppliers"))
        updated = rubber.specification(c)
        self.assertEqual(updated["tyre_suppliers"][:2], [rubber.SLICK_WILLIES] * 2)
        self.assertEqual(updated["tyre_suppliers"][2:], original["tyre_suppliers"][2:])
        self.assertEqual(load(rubber.Rubber, asdict(c.world.rubber)), c.world.rubber)
        with self.assertRaises(ValueError):
            load(rubber.Rubber, {"supplier": "Unknown"})
        with self.assertRaises(ValueError):
            rubber.action(b, "tyre-sign-rubber_johnny", "Tyre suppliers")
        c.season.checkpoint = {"phase": "timed"}
        with self.assertRaises(ValueError):
            rubber.action(b, "tyre-sign-shityear", "Tyre suppliers")

        opening = [rubber.active(seed, 1967) for seed in range(24)]
        later = [rubber.active(seed, 1995) for seed in range(24)]
        self.assertTrue(all(len(offers) == 2 for offers in opening))
        self.assertEqual({len(offers) for offers in later}, {2, 3})

    def test_dry_grip_trades_durability_and_wet_grooves_delay_lift(self):
        slow, fast, rain = (rubber.SUPPLIERS[key] for key in rubber.SUPPLIERS)
        long = Stint(0, 0, tyre_supplier=slow)
        sprint = Stint(0, 0, tyre_supplier=fast)
        self.assertGreater(sprint.pace_factor, long.pace_factor)
        self.assertLess(sprint.life, long.life)

        basic = Stint(WET, 0, tyre_supplier=slow)
        tread = Stint(WET, 0, tyre_supplier=rain)
        for tyre in (basic, tread):
            tyre.set_water(0.80, 50)
        self.assertTrue(basic.aquaplaning)
        self.assertFalse(tread.aquaplaning)
        self.assertGreater(tread.pace_factor, basic.pace_factor)
        self.assertGreater(tread.life, basic.life)
        tread.service(WET, 0, 1)
        self.assertIs(tread.tyre_supplier, rain)
        self.assertFalse(tread.aquaplaning)

    def test_timed_and_gp_physics_share_the_frozen_supply(self):
        c = campaign()
        c.world.rubber.supplier = rubber.SLICK_WILLIES
        c._bind()
        spec = c.season.grid_options["world_setup"]
        supplier = rubber.SUPPLIERS[rubber.SLICK_WILLIES]
        for qualifying in (False, True):
            opts = {"qualifying": qualifying, "world_setup": spec, "record": True}
            campaign_run = TimedRun(self.practice, 8, **opts)
            quick = TimedRun(self.practice, 8, qualifying=qualifying)
            self.assertTrue(all(s.tyre_supplier is supplier for s in campaign_run.stints[:2]))
            self.assertEqual(Conditions.sample(campaign_run, 0).billboards, tuple(spec["tyre_billboards"]))
            self.assertTrue(all(s.tyre_supplier is None for s in quick.stints))
            self.assertFalse(Conditions.sample(quick, 0).billboards)
            for _ in range(120):
                campaign_run.step()
            view = SimpleNamespace(focus=0, rate=1, overview=False)
            saved = json.loads(json.dumps(timed_checkpoint.snapshot(campaign_run, view)))
            resumed = TimedRun(self.practice, 8, **opts)
            timed_checkpoint.replay(resumed, saved)
            self.assertEqual(timed_checkpoint.snapshot(resumed, view), saved)
        gp = GrandPrix(self.practice, 3, 8, world_setup=spec)
        twin = GrandPrix(self.practice, 3, 8, world_setup=spec)
        self.assertTrue(all(s.tyre_supplier is supplier for s in gp.stints[:2]))
        gp.countdown = 0
        for _ in range(48):
            gp.step()
        restore(twin, json.loads(json.dumps(snapshot(gp))))
        for _ in range(48):
            twin.step()
            gp.step()
        self.assertEqual(snapshot(twin), snapshot(gp))

    def test_1995_prints_have_clear_trackside_sites(self):
        keys = (*rubber.SUPPLIERS, *rubber.ADS_1995)
        self.assertEqual(set(keys), billboards.PRINTS.keys())
        boards = billboards.placement(self.track, keys)
        self.assertEqual([b.key for b in boards], list(keys))
        for board in boards:
            self.assertEqual(self.track.surface_at(board.x, board.y), RUNOFF)
        johnny = billboards.PRINTS[rubber.RUBBER_JOHNNY]
        self.assertEqual(johnny.name, "Rubber Johnny")
        self.assertEqual(johnny.copy, "")
        self.assertEqual(billboards.artwork(rubber.RUBBER_JOHNNY).get_size(), billboards.SIZE)
