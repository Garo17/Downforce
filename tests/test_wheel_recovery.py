"""Recover a stationary wheel and retain the caution through the return leg."""

import unittest
from math import atan2, ceil
from pathlib import Path

from downforce.adelaide_grid import GridRace
from downforce.grand_prix import GrandPrix
from downforce.intervention import Dispatch
from downforce.neural import DT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.storm import Conditions
from downforce.track import BARRIER, RUNOFF, Track
from downforce.vehicle import Car
from downforce.wheel_loss import LIFETIME, WheelLoss, active
from downforce.wheel_recovery import update, warnings

CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"


def stationary_wheel(track, station):
    x, y = track.route[station]
    return WheelLoss("FR", 0, x, y, track.height_at(x, y), 0, 0, 0, 0, 0, False)


class MarshalPickupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.goldstone = Track(CIRCUITS / "Goldstone.png")
        cls.adelaide = Track(CIRCUITS / "Adelaide_1995.json")
        cls.practice = Practice(cls.goldstone)

    def grand_prix(self):
        return GrandPrix(self.practice, 3, 271, human=1)

    def test_race_caution_stays_out_during_carry_and_survives_reload(self):
        gp = self.grand_prix()
        gp.countdown = 0
        gp.race.elapsed = 8 - DT
        for i in (0, 2, 3, 4, 5):
            gp.reasons[i] = "Loose wheel" if i == 0 else "Accident"
            gp.race.retire(i)
        driver = gp.cars[1]
        far = len(gp.track.route) // 2
        driver.x, driver.y = gp.track.route[far]
        driver.heading = atan2(*gp.track._direction(far)[::-1])
        wheel = gp.cars[0].wheel_loss = stationary_wheel(gp.track, 1)
        gp.step()
        job, = gp.wheel_pickups
        home, crest = job.path[:2]
        self.assertEqual(gp.track.surface_at(*home[:2]), RUNOFF)
        self.assertEqual(gp.track.surface_at(*crest[:2]), BARRIER)
        self.assertTrue(gp.wheel_obstructions)
        self.assertTrue(active(wheel, gp.race.elapsed))
        self.assertEqual(Conditions.sample(gp, 1).wheel_pickups, (job,))

        gp.race.elapsed = job.retreat + 0.1
        gp.step()
        self.assertFalse(active(gp.cars[0].wheel_loss, gp.race.elapsed))
        self.assertTrue(job.carrying(gp.race.elapsed))
        self.assertTrue(gp.wheel_obstructions)
        self.assertEqual(gp.instructions[1], "hold")
        frame = Conditions.sample(gp, 1)
        self.assertEqual(frame.loose_wheels, ())
        self.assertEqual(frame.wheel_pickups, (job,))
        restored = self.grand_prix()
        restore(restored, snapshot(gp))
        self.assertEqual(restored.wheel_pickups, (job,))
        self.assertEqual(restored.wheel_obstructions, gp.wheel_obstructions)
        self.assertEqual(restored.cars[0].wheel_loss, gp.cars[0].wheel_loss)

        restored.race.elapsed = job.end - 0.5 * DT
        restored.step()
        self.assertFalse(restored.wheel_pickups)
        self.assertFalse(restored.wheel_obstructions)
        self.assertIn("Green flag. Loose wheel clear.", [message for _, message, _ in restored.board])

    def test_unsafe_approach_recalls_crew_and_keeps_wheel_until_a_safe_gap(self):
        track = self.goldstone
        wheel = stationary_wheel(track, 1)
        source, approaching = Car(wheel.x, wheel.y, 0), Car(0, 0, 0)
        source.wheel_loss = wheel
        cars = (source, approaching)
        sent = update(track, cars, (1,), 8)
        job, = sent
        approaching.x, approaching.y = wheel.x - 9, wheel.y
        approaching.vx = 20
        recall_at = ceil(job.arrival * 10) / 10
        jobs = update(track, cars, (1,), recall_at, sent)
        recalled, = jobs
        self.assertEqual(recalled.recall, recall_at)
        self.assertFalse(recalled.carrying(recall_at + 1))
        now = LIFETIME + 1
        self.assertFalse(update(track, cars, (1,), now, jobs))
        self.assertTrue(active(source.wheel_loss, now))
        self.assertTrue(warnings(track, cars, now, ()))
        self.assertTrue(update(track, cars, (), now + 1))

    def test_adelaide_marshal_sector_stays_double_yellow_until_the_crew_returns(self):
        race = GridRace(self.adelaide, variation_seed=123)
        dispatch = Dispatch(self.adelaide)
        race.cars[0].wheel_loss = stationary_wheel(self.adelaide, 506)
        race.elapsed, race.ticks = 8, 960
        race.wheel_pickups = update(race.track, race.cars, (), race.elapsed)
        job, = race.wheel_pickups
        race.director.report(race, dispatch, ())
        self.assertEqual(race.director.phase, "double")
        self.assertEqual(race.director.warnings[313], "double")
        race.elapsed = job.retreat + 0.1
        race.ticks = round(race.elapsed / DT)
        race.wheel_pickups = update(race.track, race.cars, (), race.elapsed, race.wheel_pickups)
        race.director.report(race, dispatch, ())
        self.assertTrue(job.carrying(race.elapsed))
        self.assertEqual(race.director.phase, "double")
        race.elapsed = job.end + 0.11
        race.ticks = round(race.elapsed / DT)
        race.wheel_pickups = update(race.track, race.cars, (), race.elapsed, race.wheel_pickups)
        race.director.report(race, dispatch, ())
        self.assertEqual(race.director.phase, "green")
