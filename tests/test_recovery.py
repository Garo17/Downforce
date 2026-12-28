"""Adelaide handoff, classified-car isolation, traffic and checkpoint replay."""

import json
import math
import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import Aero1989
from downforce.adelaide_event import RaceControl, _warning_posts
from downforce.car_mesh import body_mesh
from downforce.damage import Hazard
from downforce.grand_prix import GrandPrix
from downforce.intervention import CROSS, RUN
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.recovery import clear_surface, location, schedule
from downforce.scene3d import transforms
from downforce.storm import Conditions
from downforce.terrain import Terrain
from downforce.track import Track


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.practice = Practice(cls.track)

    def setUp(self):
        self.gp = GrandPrix(self.practice, 3, 1967)
        self.gp.countdown = 0
        self.d = self.gp.rescue

    def _retire(self, station=767, side=1):
        gp = self.gp
        car = gp.cars[0]
        car.x, car.y = self.d.road[station] + side * self.d.normal[station] * 3
        gp.reasons[0] = "Engine failure"
        gp.race.retire(0)
        self.d.race_tick(gp, (0,), (0,))
        (call,) = self.d.calls.values()
        self.assertFalse(self.d.recoveries)
        gp.race.elapsed = math.ceil(call.leave * 120) / 120
        self.d.race_tick(gp, (), ())
        self.d.race_tick(gp, (), ())
        (job,) = self.d.recoveries
        return call, job

    def test_handoff_tow_lift_and_release_do_not_mutate_classification(self):
        call, job = self._retire()
        self.assertEqual(job.crane, 805)
        # The brigade may still be walking past the crane towards its bay.
        # Both responders must already be on the far side of the tow path.
        for backup in (False, True):
            travel = call.travel(job.depart - 5, backup)
            station = call.post - RUN * max(0, travel - CROSS)
            self.assertGreater(station, job.crane + 10)
        gp = self.gp
        original = gp.cars[0].x, gp.cars[0].y
        (parked,) = self.d.parked(gp, self.terrain, job.started)
        self.assertTrue(parked.vacant)
        self.assertEqual((parked.x, parked.y), (call.x, call.y))
        (loaded,) = self.d.parked(gp, self.terrain, job.lift + 7)
        self.assertFalse(loaded.contacts)
        for wheel in list(transforms(loaded))[1:]:
            self.assertGreater(wheel[2, 3], self.terrain.sample(*wheel[:2, 3]) + 4)
        (landed,) = self.d.parked(gp, self.terrain, job.landed)
        self.assertAlmostEqual(landed.z, self.terrain.sample(landed.x, landed.y))
        for t in (job.landed, job.end):
            gp.race.elapsed = math.ceil(t * 120) / 120
            self.d.race_tick(gp, (), ())
        self.assertFalse(self.d.recoveries)
        self.assertEqual((gp.cars[0].x, gp.cars[0].y), original)
        self.assertIn(0, gp.race.retired)
        self.assertEqual(sum("Car recovered" in line for _, line, _ in gp.board), 1)

    def test_shared_crane_and_wraparound(self):
        call, job = self._retire(10, -1)
        self.assertEqual(job.crane, 3430)
        self.assertEqual(job.route, -360)
        self.assertAlmostEqual(job.along(job.ready) % 3780, job.crane)
        waiting = schedule(replace(call, driver=1), [job])
        self.assertGreater(waiting.depart, job.end)
        self.assertEqual(waiting.along(job.end), call.station)
        path = self.d.road, self.d.normal, self.d.walls, self.terrain
        a, b = (location(job, job.ready - 4 + t, *path)[0] for t in (-0.001, 0.001))
        self.assertLess(math.dist(a, b), 0.001)

    def test_mid_lift_resume_and_bad_crane_rejected_atomically(self):
        _, job = self._retire(804)
        gp = self.gp
        gp.race.elapsed = job.lift + 5.5
        self.d.race_tick(gp, (), ())
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        other = GrandPrix(self.practice, 3, 1967)
        restore(other, data)
        self.assertEqual(Conditions.sample(other, 1).recoveries, (job,))
        self.assertEqual(snapshot(other), data)
        for t in (job.lift + 5.5, job.landed, job.end):
            self.assertEqual(
                list(self.d.parked(gp, self.terrain, t)),
                list(other.rescue.parked(other, self.terrain, t)),
            )
        bad = snapshot(other)
        bad["rescue"]["recoveries"][0]["crane"] = 1809
        with self.assertRaises(ValueError):
            restore(other, bad)
        self.assertEqual(snapshot(other), data)

    def test_traffic_recall_and_resumed_cleanup(self):
        gp = self.gp
        x, y = self.d.road[1900]
        oil = Hazard("oil", float(x), float(y), 2, 35, 0, 0)
        gp.hazards.append(oil)
        clear_surface(gp, 9, self.d)
        self.assertFalse(self.d.clearances)
        clear_surface(gp, 10, self.d)
        (job,) = self.d.clearances
        car = gp.cars[0]
        car.x, car.y = x + 7, y
        clear_surface(gp, 11, self.d)
        self.assertEqual(self.d.clearances[0].recall, 11)
        self.assertIn(oil, gp.hazards)
        car.x, car.y = self.d.road[18]
        clear_surface(gp, 14, self.d)
        (second,) = self.d.clearances
        self.assertGreater(second.started, job.started)
        gp.race.elapsed = 15
        other = GrandPrix(self.practice, 3, 1967)
        restore(other, json.loads(json.dumps(snapshot(gp))))
        self.assertEqual(Conditions.sample(other, 1).clearances, (second,))
        for run in (gp, other):
            clear_surface(run, second.finished, run.rescue)
            self.assertFalse(run.hazards)
            self.assertTrue(run.rescue.clearances)
            clear_surface(run, second.end, run.rescue)
            self.assertFalse(run.rescue.clearances)

    def test_moving_warning_tracks_car_and_workers_leave_before_yellow_ends(self):
        _, job = self._retire(540, 1)
        gpu = SimpleNamespace(_mesh=lambda vertices: (None, None))
        control = RaceControl(gpu, self.track, self.terrain)
        for t in (job.depart + 2, job.ready + 3.4, job.lift + 2, job.landed):
            poses = tuple(self.d.parked(self.gp, self.terrain, t))
            conditions = Conditions(t, recoveries=(job,))
            frame = control.frame(None, conditions, poses=poses)
            posts = (
                _warning_posts(self.d.road, False, poses) if t < job.landed else set()
            )
            self.assertEqual(set(frame.flags), posts)
            self.assertTrue(frame.recovery)
            self.assertTrue(np.isfinite([m for _, m in frame.recovery]).all())
            self.assertIs(
                control.frame(None, conditions, poses=poses).recovery, frame.recovery
            )

    def test_legacy_checkpoint_and_vacant_cockpits(self):
        old = snapshot(self.gp)
        for key in ("recoveries", "clearances"):
            del old["rescue"][key]
        restore(self.gp, old)
        self.assertEqual(self.d.recoveries, [])
        for wing in (Aero1989(3, 3, 3), self.gp.cars[0].wing):
            full = body_mesh(8, 0, wing)
            empty = body_mesh(8, 0, wing, vacant=True)
            self.assertLess(len(empty), len(full))
            self.assertTrue(np.isfinite(empty).all())

    def test_tractor_spacing_on_inside_and_outside_of_tight_corners(self):
        from downforce.adelaide_recovery import Removal
        from downforce.recovery import Recovery

        gpu = SimpleNamespace(_mesh=lambda vertices: (None, None))
        path = self.d.road, self.d.normal, self.d.walls, self.terrain
        removal = Removal(gpu, self.track, *path)
        for s, side, crane in (
            (638, 1, 805),
            (795, 1, 805),
            (2711, -1, 2722),
            (219, 1, 204),
        ):
            job = Recovery(1, s, 0, 0, side, crane, 0, 5)
            for t in np.linspace(job.depart, job.ready - 4.01, 12):
                car = location(job, t, *path)[0]
                (_, tractor), *parts = removal._tow(job, t)
                self.assertAlmostEqual(
                    math.dist(car[:2], tractor[:2, 3]), 3.95, delta=0.004
                )
                self.assertEqual(len(parts), 6)
                self.assertTrue(np.isfinite(parts[-1][1]).all())

    def test_collected_debris_recalls_workers_without_removing_nearby_spill(self):
        gp = self.gp
        x, y = self.d.road[1900]
        shard = Hazard("debris", x, y, 1.15, 65, 0, 0)
        oil = Hazard("oil", x + 2, y, 2, 35, 0, 0)
        gp.hazards.extend((shard, oil))
        clear_surface(gp, 12, self.d)
        (job,) = self.d.clearances
        self.assertEqual(job.kind, "debris")
        gp.hazards.remove(shard)
        clear_surface(gp, 13, self.d)
        (recalled,) = self.d.clearances
        self.assertEqual(recalled.recall, 13)
        self.assertEqual(gp.hazards, [oil])
        clear_surface(gp, recalled.end, self.d)
        self.assertEqual([c.kind for c in self.d.clearances], ["oil"])
