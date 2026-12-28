"""Career checkpoints include the actual roster, decisions and learned policies."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font
from downforce.paddock import storage
from downforce.timed_checkpoint import snapshot
from tests.campaign_fixture import ASSETS, campaign


class StorageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.b = CareerBook(self.home, ASSETS)

    def test_slot_restore_preserves_replaced_career(self):
        b = self.b
        c = b.career = campaign(self.home)
        b.show("office")
        b.manual_save(copy=True)
        c.world.treasury.bank(c, "borrow")
        b.save()
        self.assertEqual(c.world.treasury.debt, 40)
        b.action("files")
        b.action("world:read-0")
        b.action("world:load-slot")
        self.assertEqual(b.page, "office")
        self.assertEqual(b.career.world.treasury.debt, 0)
        self.assertEqual(Career.load(b.path).world.treasury.debt, 0)
        storage.refresh(b)
        self.assertEqual(len(b.slots), 2)
        self.assertEqual(Career.load(b.slots[0]).world.treasury.debt, 40)

    def test_ironman_one_rolling_save_and_backup_recovery(self):
        b = self.b
        c = b.career = campaign(self.home, ironman=True)
        b.show("office")
        b.manual_save()
        with self.assertRaises(ValueError):
            b.manual_save(copy=True)
        storage.refresh(b)
        self.assertFalse(b.slots)
        with self.assertRaises(ValueError):
            b.action("restart-round")
        c.world.treasury.bank(c, "borrow")
        b.manual_save()
        self.assertEqual(Career.load(b.path).world.treasury.debt, 40)
        b.path.write_bytes(b'{"corrupt":')
        other = CareerBook(self.home, ASSETS)
        other.open()
        self.assertTrue(other.career.recovered)
        self.assertTrue(other.career.world.ironman)
        self.assertEqual(other.career.world.treasury.debt, 0)
        other.save()
        self.assertFalse(Career.load(b.path).recovered)
        self.assertTrue(Career.load(b.path.with_suffix(".bak")).world.ironman)

    def test_pre_qualifying_only_and_mid_session_copy(self):
        b = self.b
        c = b.career = campaign(self.home)
        b.show("paddock")
        b.action("world:tab-1")
        b.action("world:lic-1")
        b.show("calendar")
        with b.context():
            d = b.enter()
        d.action("practice")
        d.weekend.start()
        for _ in range(120):
            d.weekend.run.step()
        b.save_weekend(d)
        b.show("paddock")
        b.action("world:omit-0")
        self.assertFalse(c.season.register.filed.nominated[0])
        with self.assertRaises(ValueError):
            b.action("world:guest+")
        with b.context():
            d = b.enter()
        self.assertAlmostEqual(d.weekend.run.elapsed, 1.0)
        self.assertEqual(d.weekend.run.cars[0].engine_spec, d.weekend.run.cars[5].engine_spec)
        d.action("end-practice")
        b.save_weekend(d)
        b.action("world:omit-1")
        b.show("calendar")
        with b.context():
            d = b.enter()
        d.action("qualify")
        d.weekend.start()
        run = d.weekend.run
        for _ in range(300):
            run.step()
        d.action("pace-0-2")
        b.manual_save(d, copy=True)
        b.show("paddock")
        with self.assertRaisesRegex(ValueError, "qualifying"):
            b.action("world:omit-5")
        b.action("files")
        b.action("world:read-0")
        b.action("world:load-slot")
        with b.context():
            twin = b.enter()
        self.assertTrue(twin.paused)
        self.assertEqual(twin.phase, "timed")
        self.assertEqual(twin.weekend.run.pace, run.pace)
        self.assertEqual(b.season.register.filed.nominated, [True, False, True, True, True, True])
        for _ in range(120):
            run.step()
            twin.weekend.run.step()
        self.assertEqual(snapshot(run, d)["state"], snapshot(twin.weekend.run, twin)["state"])
