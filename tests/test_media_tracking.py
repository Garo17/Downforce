"""A shared pass or crash shouldn't make a bank of lenses move as one."""

import math
import unittest
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_tv import Television
from downforce.goldstone import _Site
from downforce.photographer_mesh import EYE
from downforce.spectator_events import Moment
from downforce.staff_attention import incidents
from downforce.storm import Conditions


class MediaTrackingTests(unittest.TestCase):
    def setUp(self):
        gpu = SimpleNamespace(_mesh=lambda data: (object(), object()))
        road = np.column_stack((np.arange(3780), np.zeros(3780)))
        terrain = SimpleNamespace(sample=lambda x, y: 0.015 * x - 0.02 * y)
        tv = self.tv = Television(gpu, road, terrain, False)
        for x, y, deck in ((643, 22, None), (649, 21, 7), (982, 20, 6)):
            tv.install(
                _Site(None, (x, y), (0, -1)),
                x,
                0,
                deck=deck,
                foundation=terrain.sample(x, y),
            )
        tv.press.install(
            _Site(None, (650, 10), (0, -1)), 650, foundation=terrain.sample(650, 10)
        )
        self.nearby = (*tv.press.pairs[650], tv.posts[643], tv.posts[649])

    def car(self, x, number=7):
        return SimpleNamespace(
            elapsed=0, x=x, y=0, z=self.tv.terrain.sample(x, 0), speed=40, number=number
        )

    def assert_aim(self, camera, point):
        line = point - camera.eye
        axis = camera.lens[:3, 1]
        # World positions in the uploaded matrices have float32 precision.
        self.assertGreater(axis @ line, 0)
        self.assertLess(np.linalg.norm(np.cross(axis, line)), 0.0001)

    def test_operators_pick_up_at_different_times_and_split_a_close_pack(self):
        starts = {}
        for x in range(510, 631):
            self.tv.frame((self.car(x),), now=x / 40)
            for c in self.nearby:
                if c.number == 7:
                    starts.setdefault(c, x)
        self.assertEqual(len(starts), 4)
        self.assertGreater(max(starts.values()) - min(starts.values()), 40)
        self.assertGreater(starts[self.nearby[1]] - starts[self.nearby[0]], 10)

        pack = self.car(614), self.car(614, 11)
        pack[0].y = 2
        pack[1].y = -2
        original = self.tv.frame(pack, now=1)
        self.assertIs(original, self.tv.frame(pack[::-1], now=1))
        selected = [c.number for c in self.nearby]
        self.assertEqual(set(selected), {7, 11})
        for i in range(1, 37):
            pack[0].x, pack[1].x = 614 + i, 614 + i * 1.14
            self.tv.frame(pack[::-1], now=1 + i / 40)
            self.assertEqual([c.number for c in self.nearby], selected)

    def test_local_impact_interrupts_a_return_even_when_the_wreck_has_gone(self):
        self.tv.frame((self.car(638),), now=9.9)
        impact = Moment("crash", 10.0, 671, 0)
        conditions = Conditions(10, crowd_events=(impact,))
        start, stop = {}, {}
        for tick in range(9 * 60):
            now = 10 + tick / 60
            events = tuple(incidents(now, conditions))
            before = [(c.yaw, c.pitch) for c in self.nearby]
            scene = self.tv.frame((), now=now, incidents=events)
            self.assertIs(scene, self.tv.frame((), now=now, incidents=events))
            self.assertFalse(self.tv.press.pending)
            self.assertIsNone(self.tv.posts[982].incident)
            for c, (yaw, pitch) in zip(self.nearby, before, strict=True):
                if c.incident is None:
                    if c in start:
                        stop.setdefault(c, now)
                    continue
                start.setdefault(c, now)
                self.assertIsNone(c.number)
                self.assertIsNone(c.return_pan)
                travel = math.hypot(
                    math.remainder(c.yaw - yaw, math.tau), c.pitch - pitch
                )
                self.assertLessEqual(travel, c.reaction_rate / 60 + 1e-6)
            if tick == 120:
                for c in self.nearby:
                    point = (671, 0, self.tv.terrain.sample(671, 0) + 0.54)
                    self.assertEqual(c.incident, point)
                    self.assert_aim(c, point)
                for shooter in self.tv.press.pairs[650]:
                    for mesh in (shooter.torso, shooter.head):
                        matrix = next(m for part, m in scene if part is mesh)
                        np.testing.assert_allclose(
                            (matrix @ (*EYE, 1))[:3], shooter.eye, atol=1e-4
                        )
        self.assertEqual(len(start), 4)
        self.assertGreater(max(start.values()) - min(start.values()), 0.20)
        self.assertGreater(max(stop.values()) - min(stop.values()), 0.35)
        for c in self.nearby:
            self.assertIsNone(c.subject)
            np.testing.assert_allclose((c.yaw, c.pitch), c.standby)
        self.tv.frame((self.car(614),), now=19)
        self.assertTrue(all(c.number == 7 for c in self.nearby))

    def test_incident_preempts_pass_without_exposing_the_wrong_car(self):
        crash = Moment("crash", 4.0, 664, 1)
        conditions = Conditions(4, crowd_events=(crash, Moment("pass", 4, 649, 0)))
        for x in range(540, 666, 2):
            car = self.car(x)
            car.elapsed = now = 4 + (x - 550) / 40
            events = tuple(incidents(now, conditions))
            self.tv.frame((car,), now=now, incidents=events)
            self.assertFalse(self.tv.press.pending)
            if x == 614:
                self.assertTrue(all(c.incident is not None for c in self.nearby))
        self.tv.frame((car,), now=3)
        self.assertTrue(all(c.incident is None for c in self.nearby))
        self.assertTrue(all(c.attention == 0 for c in self.nearby))

    def test_restart_changes_incident_even_at_same_timestamp_and_skips_pit_cars(self):
        car, vacant = self.car(623), self.car(630, 8)
        vacant.vacant = True
        poses = car, vacant
        scene = self.tv.frame(poses, now=1, in_pits=(7,), incidents=((652, 40, 1, 1),))
        self.assertTrue(all(c.subject is None for c in self.nearby))
        fresh = self.tv.frame(poses, now=1, in_pits=(7,), incidents=((652, 0, 1, 1),))
        self.assertIsNot(scene, fresh)
        for c in self.nearby:
            self.assert_aim(c, (652, 0, self.tv.terrain.sample(652, 0) + 0.54))
        self.tv.frame(poses, now=1)
        self.assertTrue(all(c.number == 7 for c in self.nearby))

    def test_hazard_and_rescue_coverage_yield_to_a_nearby_crash(self):
        oil = SimpleNamespace(x=645, y=0, dropped=3.0)
        fire = SimpleNamespace(x=638, y=0, started=3.0, leave=12, fire=True)
        crash = Moment("crash", 3.0, 662, 0)
        for reports, target in (
            (Conditions(4, hazards=(oil,)), (645, 0, 0.12)),
            (Conditions(4, hazards=(oil,), responses=(fire,)), (638, 0, 0.54)),
            (
                Conditions(4, hazards=(oil,), responses=(fire,), crowd_events=(crash,)),
                (662, 0, 0.54),
            ),
        ):
            self.tv.frame((), now=4, incidents=tuple(incidents(4, reports)))
            x, y, height = target
            watching = [c for c in self.nearby if c.incident is not None]
            self.assertTrue(watching)
            for c in watching:
                self.assert_aim(c, (x, y, self.tv.terrain.sample(x, y) + height))

    def _cover(self, start, kind, driver=True, vacancy=False, seconds=4):
        """Run the actual press/scene handoff, including a second draw each tick."""
        press = self.tv.press
        x = 639
        for step in range(-1, round(30 * seconds)):
            now = start + step / 30
            car = self.car(x)
            car.elapsed, car.speed, car.vacant = now, 0.0, vacancy
            field = (car,) if driver else ()
            event = Moment("crash", start, x, 0)
            hazard = SimpleNamespace(x=x, y=0, dropped=start, kind=kind)
            call = SimpleNamespace(
                x=x, y=0, started=start, leave=start + 8, fire=kind == "fire"
            )
            conditions = Conditions(
                now,
                crowd_events=(event,) if kind in ("crash", "combined") else (),
                hazards=(hazard,) if kind in ("oil", "debris") else (),
                responses=(call,) if kind in ("rescue", "fire", "combined") else (),
            )
            reports = tuple(incidents(now, conditions))
            scene = self.tv.frame(field, now=now, incidents=reports)
            for shot in press.pending:
                self.assertIsNone(shot.info.number)
                self.assertEqual(shot.info.elapsed, now)
                person = press.pairs[650][int(not shot.info.long_lens)]
                self.assertIsNotNone(person.incident)
                self.assert_aim(person, person.incident)
                flash = press.gear[person.long_lens][1]
                self.assertTrue(any(part is flash for part, _ in scene))
                clip = shot.matrix @ (*person.incident, 1)
                self.assertGreater(clip[3], 0)
                np.testing.assert_allclose(clip[:2] / clip[3], 0, atol=0.0001)
            press.capture(field, 0, conditions, scene, SimpleNamespace())
            self.assertIs(scene, self.tv.frame(field, now=now, incidents=reports))
            self.assertFalse(press.pending)
        return [s for s in press.roll if s.info.elapsed >= start]

    def test_each_camera_has_a_separate_shutter_and_varies_across_incidents(self):
        order, gaps = set(), set()
        for i in range(8):
            start = 10 + 7 * i
            shots = self._cover(start, "crash", vacancy=i == 0, seconds=2.6)
            self.assertEqual({s.info.long_lens for s in shots}, {True, False})
            self.assertEqual(len(shots), 2)
            first, second = shots
            self.assertTrue(all(s.info.incident == "crash" for s in shots))
            self.assertTrue(all(s.conditions.elapsed == s.elapsed for s in shots))
            gap = second.elapsed - first.elapsed
            self.assertGreaterEqual(gap, 0.12)
            order.add(first.info.long_lens)
            gaps.add(round(gap, 2))
        self.assertEqual(order, {True, False})
        self.assertGreater(len(gaps), 2)

    def test_shutter_for_hazards_without_traffic_and_for_a_rescue(self):
        for j, kind in enumerate(("oil", "debris", "fire", "rescue")):
            shots = self._cover(10 + j * 8, kind, driver=kind == "rescue")
            self.assertTrue(shots, kind)
            for shot in shots:
                self.assertEqual(shot.info.incident, kind)
                self.assertEqual(bool(shot.poses), kind == "rescue")

    def test_double_report_does_not_expose_twice_and_a_seek_cannot_refire_it(self):
        shots = self._cover(10, "combined", seconds=5.1)
        self.assertEqual(len(shots), 2)
        times = [s.elapsed for s in shots]
        first = shots[0]
        saved = first.matrix.copy()
        self.assertFalse(self._cover(20, "crash", driver=False))
        np.testing.assert_array_equal(first.matrix, saved)
        self.assertEqual([s.elapsed for s in self._cover(10, "combined")], times)
        self.assertEqual(len(self.tv.press.roll), 2)
