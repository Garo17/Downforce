"""A save or quit during an unattended event preserves the session in progress."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font
from downforce.paddock import handover
from downforce.race_save import snapshot
from downforce.timed_checkpoint import fingerprint
from tests import WAIT_SCALE
from tests.campaign_fixture import ASSETS, campaign, result


class HandoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.path = self.home / "career.json"

    def open(self):
        book = CareerBook(self.home, ASSETS)
        book.open()
        self.assertFalse(book.career.recovered)
        return book

    def drive(self, book):
        book.update()
        self.assertTrue(book.job.practice.done.wait(60 * WAIT_SCALE))
        while book.job.replaying or not book.job.qualifying:
            book.update()
        return book.job

    def test_quit_replay_and_ironman_recovery(self):
        campaign(self.home, ironman=True).save(self.path)
        app = App(self.window, self.home)
        app.key(pg.K_k)
        app.action("delegate")
        app.action("all")
        job = self.drive(app.book)
        for _ in range(260):
            job.qualifying.step()
        app.event(pg.event.Event(pg.KEYDOWN, key=pg.K_s, mod=pg.KMOD_CTRL))
        self.assertEqual(app.notice, "Career saved.")
        expected = fingerprint(job.qualifying)
        for _ in range(120):
            job.qualifying.step()
        app.action("quit")
        self.assertFalse(app.running)
        b = self.open()
        self.assertTrue(b.suspended and b.multi)
        self.assertNotIn("reset-session", [item[0] for item in b.buttons()])
        with self.assertRaisesRegex(ValueError, "Ironman"):
            b.action("discard-session")
        b.action(b.key(pg.K_RETURN))
        replay = self.drive(b)
        self.assertEqual(fingerprint(replay.qualifying), fingerprint(job.qualifying))
        b.action("stop")
        b.action("end-after-round")
        self.assertFalse(self.open().multi)

        # Overwriting only the rolling file must not erase the last good state.
        data = json.loads(self.path.read_bytes())
        data["campaign"]["interruption"]["state"]["ticks"] += 20
        self.path.write_text(json.dumps(data), encoding="utf8")
        stored = Career.load(self.path)
        self.assertTrue(stored.recovered)
        self.assertTrue(stored.world.interruption["multiple"])
        self.assertNotEqual(stored.world.interruption["fingerprint"], expected)
        self.assertEqual(stored.world.interruption["fingerprint"], fingerprint(job.qualifying))

    def test_delegated_race_resumes_from_saved_grid_and_finishes_once(self):
        c = campaign(self.home)
        c.season.weather = "rain"
        c.save(self.path)
        b = self.open()
        b.action("one")
        job = self.drive(b)
        while not job.gp or job.gp.steps < 370:
            job.run_slice(.1)
        self.assertTrue(job.gp.weather.enabled)
        b.manual_save(copy=True)
        saved = snapshot(job.gp)
        # Even a well-formed envelope cannot contain an impossible office clock.
        payload = json.loads(self.path.read_bytes())
        state = payload["campaign"]["interruption"]["state"]
        for clock in (None, True, -1, 1_000_000):
            state["race"]["race"]["elapsed"] = clock
            payload["campaign"]["interruption"] = handover.wrap(state)
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(payload))
        job.gp.step()
        b.action("stop")
        b.action("files")
        b.action("world:read-0")
        b.action("world:load-slot")
        self.assertTrue(b.suspended)
        b.draw(self.window, (-1, -1))
        b.action("resume-session")
        twin = self.drive(b)
        self.assertEqual(snapshot(twin.gp), saved)
        twin.gp.step()
        for _ in range(120):
            job.gp.step()
            twin.gp.step()
        self.assertEqual(snapshot(twin.gp), snapshot(job.gp))
        self.assertEqual(twin.qualifying.times, job.qualifying.times)
        self.assertEqual(twin.qualifying.order, job.qualifying.order)
        while b.page == "simulation":
            b.update()
        self.assertEqual(b.page, "record")
        after = self.open().career
        self.assertIsNone(after.world.interruption)
        self.assertEqual(len(after.season.records), 1)
        self.assertEqual(after.season.records[0].finish, tuple(twin.gp.race.finish))

    def test_cancel_needs_confirmation_and_keeps_completed_results(self):
        c = campaign(self.home)
        c.save(self.path)
        b = self.open()
        b.action("all")
        self.drive(b)
        b.action(b.key(pg.K_ESCAPE))
        b.action("reset-session")
        b.action(b.key(pg.K_ESCAPE))
        self.assertTrue(self.open().suspended)
        b.action("reset-session")
        b.action(b.key(pg.K_RETURN))
        self.assertEqual(b.page, "office")
        self.assertIsNone(self.open().career.world.interruption)
        self.assertEqual(b.career.world.past.races, c.world.past.races)

    def test_heat_keeps_progress_learning_and_delegation(self):
        c = campaign(self.home)
        result(c)
        c.save(self.path)
        b = self.open()
        b.action("all")
        b.update()
        b.update()
        job = b.support
        self.addCleanup(job.cancel.set)
        until = time.monotonic() + 60 * WAIT_SCALE
        while not job.done.wait(.02) and job.progress < 10:
            self.assertLess(time.monotonic(), until)
        self.assertFalse(job.done.is_set(), job.error)
        b.manual_save()
        other = self.open()
        self.assertEqual(other.page, "wire")
        self.assertTrue(other.multi and other.after_wire == "simulation")
        self.assertGreater(other.career.world.interruption["race"]["ticks"], 0)
        other.update()
        twin = other.support
        self.addCleanup(twin.cancel.set)
        self.assertTrue(job.done.wait(90 * WAIT_SCALE), "Original heat did not finish")
        self.assertTrue(twin.done.wait(90 * WAIT_SCALE), "Restored heat did not finish")
        self.assertIsNotNone(job.entry, job.error)
        self.assertEqual(twin.entry, job.entry, twin.error)
        self.assertEqual(twin.updates, job.updates)
        other.manual_save()
        other.update()
        self.assertEqual(other.page, "simulation")
        self.assertEqual(len(other.career.world.academy.races), 1)
        self.assertIsNone(self.open().career.world.interruption)
