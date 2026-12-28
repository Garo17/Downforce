"""Collide with live marshals at physics frequency and continue the incident after save."""

import unittest
from dataclasses import replace
from math import ceil
from pathlib import Path

from downforce.adelaide_grid import GridRace
from downforce.grand_prix import GrandPrix
from downforce.intervention import Dispatch
from downforce.marshal_medical import MarshalAid, schedule
from downforce.npc_contact import DT, NpcBody, NpcHit, pickup_key, resolve
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.recovery import Clearance, cleanup_bodies, recall_cleanup
from downforce.track import BARRIER, ROAD, Track
from downforce.vehicle import Car
from downforce.wheel_loss import WheelLoss, active
from downforce.wheel_recovery import update, warnings


class FlatRoad:
    def __init__(self, barrier=False):
        self.barrier = barrier

    def surface_at(self, x, y, z):
        return BARRIER if self.barrier and 3.8 < x < 4.3 else ROAD

    def driving_height(self, x, y, z):
        return 0.0


def worker(x=5, y=0, z=0):
    p = x, y, z
    return NpcBody("worker", 0, p, p, 0, (p, (x, y + 3, z)), True)


class NpcContactTests(unittest.TestCase):
    def test_swept_car_hits_once_and_a_barrier_blocks_the_same_contact(self):
        actor = worker()
        car = Car(2.42, 0, 0)
        car.vx = 23
        previous = ((2.23, 0),)
        self.assertEqual(resolve(FlatRoad(True), (car,), (0,), 1.0, (actor,), old=previous), ((), ()))
        hits, fresh = resolve(FlatRoad(), (car,), (0,), 1.0, (actor,), old=previous)
        self.assertEqual(fresh, hits)
        hit, = hits
        self.assertEqual(hit.cause, "car")
        self.assertGreater(hit.pose(1.42).fallen, 0.9)
        self.assertLess(car.vx, 23)
        again, fresh = resolve(FlatRoad(), (car,), (0,), 1.0 + DT, (actor,), hits, old=previous)
        self.assertEqual(again, hits)
        self.assertEqual(fresh, ())

    def test_airborne_wheel_deflects_on_contact_and_passes_overhead_when_high(self):
        actor = worker()
        car = Car(0, 0, 0)
        car.wheel_loss = WheelLoss("FR", 0, 2, 0, 0, 9, 0, 4.0, 0, 0, False)
        _, fresh = resolve(FlatRoad(), (car,), (), 0.27, (actor,))
        hit, = fresh
        self.assertEqual(hit.cause, "wheel")
        self.assertEqual(car.wheel_loss.redirected, 0.27)
        self.assertLess(car.wheel_loss.vx, 0)
        car.wheel_loss = WheelLoss("FR", 0, -0.98, 0, 0, 9, 0, 5.9, 0, 0, False)
        self.assertEqual(resolve(FlatRoad(), (car,), (), 0.60, (actor,)), ((), ()))
        car.wheel_loss = WheelLoss("FR", 0, 5, 0, 0, 0, 0, 0, 0, 0, False)
        self.assertEqual(resolve(FlatRoad(), (car,), (), 9.0, (actor,)), ((), ()))

    def test_race_contact_drops_carried_wheel_and_restores_the_marshal(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        practice = Practice(track)
        gp = GrandPrix(practice, 3, 564, human=1)
        gp.countdown = 0
        for i in (0, 2, 3, 4, 5):
            gp.reasons[i] = "Accident"
            gp.race.retire(i)
        x, y = track.route[1]
        source = gp.cars[0]
        source.wheel_loss = WheelLoss("FL", 0, x, y, 0, 0, 0, 0, 0, 0, False)
        gp.wheel_pickups = update(track, gp.cars, (), 8)
        job, = gp.wheel_pickups
        gp.race.elapsed = job.picked + 0.1
        gp.wheel_pickups = update(track, gp.cars, (), gp.race.elapsed, gp.wheel_pickups)
        self.assertFalse(active(source.wheel_loss, gp.race.elapsed))
        actor = job.pose(gp.race.elapsed + DT)
        car = gp.cars[1]
        car.x, car.y, car.heading, car.vx = actor.x - 2.78, actor.y, 0, 24
        gp.step((0.25, 0, 0))
        hit, = gp.npc_hits
        self.assertEqual(hit.key, pickup_key(job))
        self.assertEqual(hit.cause, "car")
        self.assertTrue(hit.treatment)
        self.assertEqual(gp.wheel_pickups[0].recall, gp.race.elapsed)
        self.assertTrue(active(source.wheel_loss, gp.race.elapsed))
        self.assertTrue(any(point.source == -1 for point in gp.wheel_obstructions))
        saved = snapshot(gp)
        restored = GrandPrix(practice, 3, 564, human=1)
        restore(restored, saved)
        self.assertEqual(restored.npc_hits, gp.npc_hits)
        self.assertEqual(restored.wheel_obstructions, gp.wheel_obstructions)
        self.assertEqual(restored.cars[0].wheel_loss, source.wheel_loss)
        legacy_hit, = saved["incident_state"]["npc_hits"]
        for field in ("treatment", "medical_started", "medical_recall"):
            del legacy_hit[field]
        legacy = GrandPrix(practice, 3, 564, human=1)
        restore(legacy, saved)
        self.assertFalse(legacy.npc_hits[0].treatment)

        # Get the traffic clear and move the GP clock to the next dispatch check.
        driver = restored.cars[1]
        driver.x, driver.y = track.route[len(track.route) // 2]
        driver.vx = driver.vy = 0
        restored.race.elapsed = ceil((hit.elapsed + 1.2) * 10) / 10 - DT
        restored.step((0, 1, 0))
        treated, = restored.npc_hits
        aid = MarshalAid(treated)
        self.assertIsNotNone(aid.started)
        restored.race.elapsed = aid.withdraw - DT
        restored.step((0, 1, 0))
        self.assertTrue(aid.pose(restored.race.elapsed).carrying)
        self.assertTrue(any(point.source == -1 for point in restored.wheel_obstructions))
        resumed = GrandPrix(practice, 3, 564, human=1)
        restore(resumed, snapshot(restored))
        self.assertEqual(resumed.npc_hits, (treated,))
        self.assertEqual(resumed.wheel_obstructions, restored.wheel_obstructions)

    def test_medics_wait_for_a_gap_and_recall_if_traffic_returns(self):
        hit = NpcHit("worker", 0, "wheel", 8, 0, (0.4, 0), ((0, 0, 0), (0, 8, 0)), True, treatment=True)
        car = Car(-8, 0, 0)
        car.vx = 25
        pending, = schedule((hit,), (car,), 12)
        self.assertIsNone(pending.medical_started)
        self.assertEqual(pending.pose(12).fallen, 1)
        self.assertTrue(warnings(FlatRoad(), (), 12, (), (pending,)))

        started, = schedule((pending,), (), 13)
        aid = MarshalAid(started)
        recall_at = ceil(aid.arrival * 10) / 10
        recalled, = schedule((started,), (car,), recall_at)
        returning = MarshalAid(recalled)
        self.assertEqual(recalled.medical_recall, recall_at)
        self.assertFalse(returning.pose(recall_at + 0.1).carrying)
        after_recall = ceil(returning.end * 10) / 10
        waiting, = schedule((recalled,), (car,), after_recall)
        self.assertIsNone(waiting.medical_started)
        self.assertTrue(warnings(FlatRoad(), (), after_recall, (), (waiting,)))
        restarted, = schedule((waiting,), (), after_recall + 0.1)
        self.assertEqual(restarted.medical_started, after_recall + 0.1)

    def test_adelaide_holds_double_yellow_until_the_last_medic_is_clear(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Adelaide_1995.json")
        race = GridRace(track, variation_seed=123)
        dispatch = Dispatch(track)
        x, y = track.route[506]
        race.cars[0].wheel_loss = WheelLoss("FL", 0, x, y, track.height_at(x, y), 0, 0, 0, 0, 0, False)
        job, = update(track, race.cars, (), 8)
        race.cars[0].wheel_loss = None
        hit = NpcHit("worker", 0, "car", 8, 0, (0, 0), job.path[::-1], True, treatment=True)
        treated = replace(hit, medical_started=9.2)
        aid = MarshalAid(treated)
        for moment, record in ((8.1, hit), (aid.arrival, treated), (aid.end - 0.05, treated)):
            race.npc_hits = (record,)
            race.elapsed, race.ticks = moment, round(moment / DT)
            race.director.report(race, dispatch, ())
            self.assertEqual(race.director.phase, "double")
        self.assertTrue(aid.pose(race.elapsed).carrying)
        second = replace(treated, key="lookout", medical_started=treated.medical_started + 1)
        other_aid = MarshalAid(second)
        race.npc_hits = (treated, second)
        race.elapsed, race.ticks = aid.end + 0.11, round((aid.end + 0.11) / DT)
        race.director.report(race, dispatch, ())
        self.assertEqual(race.director.phase, "double")
        race.elapsed, race.ticks = other_aid.end + 0.11, round((other_aid.end + 0.11) / DT)
        race.director.report(race, dispatch, ())
        self.assertEqual(race.director.phase, "green")

    def test_airborne_contact_interrupts_a_cleanup_assignment(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Adelaide_1995.json")
        dispatch = Dispatch(track)
        x, y = track.route[506]
        dispatch.clearances = [Clearance("oil", 0, 0, x, y, 7)]
        moment = 9.7
        bodies = cleanup_bodies(track, dispatch, moment)
        helper = bodies[1]
        x, y, z = helper.position
        source = Car(x - 3, y, 0)
        source.wheel_loss = WheelLoss("FR", moment - 0.27, x - 3, y, z, 9, 0, 4, 0, 0, False)
        _, strikes = resolve(track, (source,), (), moment, (helper,))
        hit, = strikes
        self.assertEqual(hit.key, helper.key)
        recall_cleanup(dispatch, strikes, moment)
        self.assertEqual(dispatch.clearances[0].recall, moment)
