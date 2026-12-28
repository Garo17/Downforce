"""Adelaide incident handovers, from a heavy hit to the return of the tow crew."""

import json
import math
import os
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide import CIRCUIT
from downforce.adelaide_event import RaceControl, _warning_posts
from downforce.adelaide_gp import AdelaideGP
from downforce.adelaide_grid import GridRace
from downforce.draw import H, W, font
from downforce.grand_prix import GrandPrix
from downforce.incidents import HARD_CRASH_SPEED
from downforce.intervention import Dispatch
from downforce.medical import DRILL_DRIVER, SITES, schedule
from downforce.neural import DT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.recovery import clear_surface
from downforce.storm import Conditions
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.vehicle import Impact


class MedicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.practice = Practice(cls.track)

    def crash(self):
        gp = GrandPrix(self.practice, 3, 1967)
        gp.countdown = 0
        d = gp.rescue
        car = gp.cars[0]
        car.x, car.y = d.road[524] + d.normal[524] * 3
        car.impact = Impact(25, "front", "left")
        gp.reliability.advance((0,))
        d.race_tick(gp, (0,), (0,))
        self.assertEqual(gp.reasons[0], "Front suspension")
        (job,) = d.medical
        return gp, job

    def test_medical_hold_and_uninterrupted_driver_transfer(self):
        gp, job = self.crash()
        d = gp.rescue
        self.assertEqual(gp.cars[0].rpm, 0)
        original = gp.cars[0].x, gp.cars[0].y
        self.assertGreaterEqual(job.arrival, job.call.leave + 6)
        self.assertLess(job.assessment, job.ambulance)
        self.assertLess(job.ambulance, job.extract)
        self.assertLess(job.loaded, job.depart)
        for now in (
            0,
            job.call.leave,
            job.extract,
            job.lift - DT,
            job.lift,
            job.loaded,
            job.end - DT,
        ):
            gp.race.elapsed = now
            d.race_tick(gp, (), ())
            (p,) = d.parked(gp, self.terrain, now)
            self.assertEqual((p.number, p.x, p.y), (7, job.x, job.y))
            self.assertEqual(p.vacant, now >= job.lift)
            self.assertFalse(d.recoveries)
        self.assertFalse(d.calls)
        gp.race.elapsed = math.ceil(job.end * 120) / 120
        for _ in range(2):
            d.race_tick(gp, (), ())
        self.assertFalse(d.medical)
        (tow,) = d.recoveries
        self.assertEqual(tow.started, job.end)
        (p,) = d.parked(gp, self.terrain, job.end)
        self.assertTrue(p.vacant)
        self.assertEqual(original, (gp.cars[0].x, gp.cars[0].y))

    def test_hard_side_impact_stops_a_car_with_no_failed_parts(self):
        gp = GrandPrix(self.practice, 3, 1967)
        gp.countdown = 0
        d, car = gp.rescue, gp.cars[0]
        car.x, car.y = d.road[524] + d.normal[524] * 3
        pack_step = gp.pack.step

        def side_impact(*args, **kwargs):
            collisions = pack_step(*args, **kwargs)
            car.vx = 12.0
            car.record_impact(HARD_CRASH_SPEED, 0, 1)
            return collisions

        with patch.object(gp.pack, "step", side_effect=side_impact):
            gp.step()
        self.assertEqual(gp.reasons[0], "Accident")
        self.assertNotIn(0, gp.race.active)
        self.assertEqual((car.rpm, car.speed), (0, 0))
        (job,) = d.medical
        gp.step()
        self.assertEqual(d.medical, [job])
        (parked,) = d.parked(gp, self.terrain, gp.race.elapsed)
        self.assertFalse(parked.vacant)

    def test_checkpoint_before_and_after_brigade_returns(self):
        gp, job = self.crash()
        for now in (job.call.arrival, job.lift + 1.5):
            gp.race.elapsed = now
            gp.rescue.race_tick(gp, (), ())
            data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
            other = GrandPrix(self.practice, 3, 1967)
            restore(other, data)
            self.assertEqual(snapshot(other), data)
            self.assertEqual(Conditions.sample(other, 1).medical, (job,))
            for change in ("site", "duplicate", "position", "driver"):
                bad = snapshot(other)
                rows = bad["rescue"]["medical"]
                if change == "site":
                    rows[0]["site"] = 498  # wrong side of the track
                elif change == "duplicate":
                    rows.append(rows[0])
                elif change == "position":
                    rows[0]["call"]["station"] = 3780
                else:
                    rows[0]["call"]["driver"] = 2
                with self.assertRaises(ValueError):
                    restore(other, bad)
                self.assertEqual(snapshot(other), data)
            other.race.elapsed = job.end + DT
            other.rescue.race_tick(other, (), ())
            self.assertEqual(other.rescue.recoveries[0].started, job.end)
            self.assertTrue(other.rescue.recoveries[0].medical)
            recovery = json.loads(json.dumps(snapshot(other), allow_nan=False))
            restore(other, recovery)
            self.assertTrue(other.rescue.recoveries[0].medical)
            del recovery["rescue"]["recoveries"][0]["medical"]
            restore(other, recovery)
            self.assertFalse(other.rescue.recoveries[0].medical)
        old = snapshot(GrandPrix(self.practice, 3, 1967))
        del old["rescue"]["medical"]
        restore(other, old)
        self.assertFalse(other.rescue.medical)

    def test_shared_sites_and_yellows_after_rescue(self):
        gp, job = self.crash()
        jobs = [job]
        for i in range(1, 5):
            other = schedule(replace(job.call, driver=i), jobs)
            self.assertEqual(SITES[other.site], job.side)
            for earlier in jobs:
                if earlier.site == other.site:
                    self.assertGreaterEqual(other.started, earlier.end)
            jobs.append(other)
        self.assertEqual(len({m.site for m in jobs}), 4)
        now = gp.race.elapsed = job.lift
        d = gp.rescue
        d.race_tick(gp, (), ())
        clear_surface(gp, now, d)
        self.assertFalse(d.clearances or d.calls)
        self.assertTrue(gp.hazards)
        gpu = SimpleNamespace(_mesh=lambda v: (None, None))
        control = RaceControl(gpu, self.track, self.terrain)
        conditions = Conditions(now, medical=(job,))
        poses = tuple(d.parked(gp, self.terrain, now))
        frame = control.frame(None, conditions, poses=poses)
        self.assertEqual(set(frame.flags), _warning_posts(d.road, False, (job,)))
        self.assertGreater(len(frame.medical), len(control.frame(None, None).medical))
        self.assertTrue(np.isfinite([m for _, m in frame.medical]).all())

    def test_two_car_contact_dispatches_two_teams_once(self):
        race = GridRace(self.track)
        first, second = race.order[:2]
        a, b = race.cars[first], race.cars[second]
        dx, dy = math.cos(a.heading), math.sin(a.heading)
        b.x, b.y = a.x - 4 * dx, a.y - 4 * dy
        b.heading = a.heading
        b.vx, b.vy = 24 * dx, 24 * dy
        d = Dispatch(self.track)
        run = SimpleNamespace(
            race=race, cars=race.cars, hazards=[], post=lambda *_: None
        )
        for _ in range(3):
            race.step()
            d.grid_tick(run)
        self.assertEqual(race.retired, {first, second})
        self.assertEqual(len(d.medical), 2)
        self.assertEqual(sum(j.call.fire for j in d.medical), 1)
        self.assertEqual(len(run.hazards), 2)
        p, q = d.parked(run, self.terrain, race.elapsed)
        self.assertGreater(math.hypot(p.x - q.x, p.y - q.y), 20)
        self.assertEqual(len(race.active), 24)

    def test_stranded_without_a_hit_gets_rescue_and_tow_only(self):
        race, d = GridRace(self.track), Dispatch(self.track)
        run = SimpleNamespace(
            race=race, cars=race.cars, hazards=[], post=lambda *_: None
        )
        prior = d._send(7, race.cars[7], 4)
        race.elapsed = 10
        race.retire(7, "Stranded")
        d.grid_tick(run)
        self.assertFalse(d.medical or run.hazards)
        (call,) = d.calls.values()
        self.assertEqual(call.post, prior.post)
        self.assertLess(call.started, race.elapsed)
        race.elapsed = call.leave
        d.grid_tick(run)
        self.assertEqual(d.recoveries[0].driver, 7)
        self.assertEqual(
            Conditions.sample(SimpleNamespace(elapsed=4, race=None), 0).elapsed, 4
        )


class IncidentViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(
            patch.dict(
                os.environ,
                SDL_VIDEODRIVER="dummy",
                SDL_AUDIODRIVER="dummy",
                DOWNFORCE_SOFTWARE="0",
            )
        )
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.screen = pg.display.set_mode((W, H))
        cls.session = AdelaideGP(Track(CIRCUIT))
        cls.addClassCleanup(cls.session.close)

    def setUp(self):
        # Fix the live grid variation for the drill and its later recovery shots.
        with patch("downforce.adelaide_gp.randbits", return_value=1989):
            self.session.reset()
        self.session.follow(0)

    def test_drill_is_opt_in_and_can_be_cancelled(self):
        s = self.session
        self.assertFalse(s.drill)
        s.key(pg.K_F7)
        self.assertTrue(s.drill)
        s.key(pg.K_F7)
        s.key(pg.K_SPACE)
        s.countdown = 0
        s.key(pg.K_F7)
        self.assertFalse(s.drill)
        s.key(pg.K_F6)
        self.assertIsNone(s.cam.incident)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Requires graphics device"
    )
    def test_real_full_grid_drill_and_return_to_cockpit(self):
        s = self.session
        s.key(pg.K_F7)
        s.key(pg.K_SPACE)
        # The drill is triggered by chainage, not a fixed lap time.
        while s.elapsed < 60 and s.drill and not s.finished:
            s.tick(0.25, 0, 0, 0)
        self.assertEqual(s.cam.incident, DRILL_DRIVER)
        self.assertEqual(len(s.race.active), 25)
        (job,) = s.rescue.medical
        for now, label in (
            (job.call.started + 2, "FIRE ENGINE"),
            (job.call.started + 6, "INCIDENT COMMAND"),
            (job.call.started + 9, "AIR RESCUE"),
            (job.call.started + 13.5, "AIR RESCUE"),
            (job.call.arrival, "FIRE RESPONSE"),
            (job.arrival, "MEDICAL CAR"),
            (job.ambulance, "MEDICAL RESPONSE"),
            (job.extract - 1, "ASSESSMENT"),
            (job.extract + 1, "EXTRACTION TEAM"),
            (job.lift, "EXTRICATION"),
            (job.lift + 4, "TRANSFER"),
            (job.depart + 1.5, "DEPARTURE"),
            (job.end + 1, "RECOVERY"),
            (job.end + 2, "WINCH OPERATOR"),
            (job.end + 4, "RECOVERY DRIVER"),
            (job.end + 6, "HEAVY RECOVERY"),
            (job.end + 8, "MEDICAL CENTRE"),
            (job.end + 13, "MEDICAL CENTRE"),
        ):
            s.tick(now - s.elapsed + DT, 0, 0, 0)
            s.draw(self.screen, False)
            self.assertFalse(s.view_error, s.view_error)
            self.assertEqual(s.view.stage, label)
            self.assertEqual(Listener.from_view(s).mode, "trackside")
            self.assertEqual(Listener.from_view(s).alongside, label == "AIR RESCUE")
            self.assertEqual(s.focus, 0)
        s.key(pg.K_F6)
        s.draw(self.screen, False)
        self.assertEqual(s.view.mode, 3)
        self.assertEqual(Listener.from_view(s).mode, "cockpit")
        s.key(pg.K_F6)
        self.assertEqual(s.cam.incident, DRILL_DRIVER)
        s.key(pg.K_RIGHT)
        self.assertIsNone(s.cam.incident)
        selected = s.focus
        s.key(pg.K_F6)
        (tow,) = s.rescue.recoveries
        s.tick(tow.lift + 3 - s.elapsed, 0, 0, 0)
        s.draw(self.screen, False)
        self.assertEqual(s.view.stage, "CRANE LIFT")
        s.tick(tow.end + 1 - s.elapsed, 0, 0, 0)
        s.draw(self.screen, False)
        self.assertFalse(s.view_error, s.view_error)
        self.assertIsNone(s.cam.incident)
        self.assertEqual((s.focus, s.view.mode), (selected, 3))
