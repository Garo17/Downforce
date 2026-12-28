"""Specialist resources share the medical call, classification and tow clock."""

import math
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pygame as pg

from downforce import extraction
from downforce.adelaide import CIRCUIT
from downforce.adelaide_recovery import Removal, tow_pose
from downforce.crew_motion import _point
from downforce.emergency import AIR, CENTRE, FIRE, dispatch
from downforce.heavy_recovery import parts
from downforce.intervention import Call, Dispatch
from downforce.medical import Medical
from downforce.medical_crew import _bed, _patient
from downforce.medical_vehicles import scene
from downforce.recovery import Recovery, location, schedule
from downforce.renderer3d import CircuitRenderer
from downforce.storm import Conditions
from downforce.terrain import Terrain
from downforce.track import Track
from tests.test_marshal_mesh import _check_mesh


class SpecialistTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        d = Dispatch(cls.track)
        cls.terrain = Terrain(cls.track)
        cls.route = d.road, d.normal, d.walls, cls.terrain
        cls.jobs = []
        for site, station, side, post in ((783, 768, 1, 846), (498, 490, -1, 498)):
            xy = d.road[station] + side * d.normal[station] * (
                d.walls[int(side > 0)][station] - 1.5
            )
            call = Call(1, post, station, *xy, 0, True, True)
            cls.jobs.append(Medical(call, site, 0))

    def test_dispatch_is_tied_to_the_actual_response(self):
        job = self.jobs[0]
        call = job.call
        for t, unit in (
            (0, None),
            (1, FIRE),
            (5.1, FIRE),
            (7, AIR),
            (14.8, AIR),
            (15, None),
            (call.arrival, None),
        ):
            conditions = Conditions(t, responses=(call,), medical=(job,))
            link = dispatch(1, conditions)
            self.assertEqual(link.unit if link else None, unit)
            self.assertIsNone(dispatch(2, conditions))
            if link:
                self.assertEqual(link.number, 8)
                self.assertEqual(link, dispatch(1, conditions))
        # A car that rejoins, or one waiting for an ordinary tow, has no patient.
        self.assertIsNone(
            dispatch(
                1, Conditions(2, responses=(replace(call, retired=False, fire=False),))
            )
        )
        short = self.jobs[1]
        self.assertIsNone(dispatch(1, Conditions(short.call.arrival, medical=(short,))))
        for medical in (True, False):
            tow = schedule(call, [], released=job.end, medical=medical)
            for age in (2, 6.95, 13.1, 15):
                view = dispatch(1, Conditions(tow.started + age, recoveries=(tow,)))
                self.assertEqual(
                    view.unit if view else None,
                    CENTRE if medical and 6.75 <= age < 14.75 else None,
                )

    def test_only_first_camera_load_per_unit_uses_the_startup_timeout(self):
        renderer = CircuitRenderer.__new__(CircuitRenderer)
        renderer.pipe = Mock()
        renderer.frames = {(8, 8): pg.Surface((8, 8))}
        renderer.timings = {"transfer": 0.0}
        renderer.first_timeout = 60
        renderer.loaded_units = set()
        renderer._receive = Mock(return_value={"transfer": 0.0})
        screen = pg.Surface((8, 8))
        for unit, seconds in ((FIRE, 60), (FIRE, 8), (AIR, 60), (CENTRE, 60), (AIR, 8)):
            view = SimpleNamespace(emergency=SimpleNamespace(unit=unit))
            renderer._submit(screen, view, (), 0, None)
            renderer._receive.assert_called_with(seconds)
        renderer._submit(screen, SimpleNamespace(), (), 0, None)
        renderer._receive.assert_called_with(8)

    def test_wall_side_rescuers_join_the_existing_lift_then_step_clear(self):
        for mesh in extraction.kit().values():
            _check_mesh(self, mesh)
        for job in self.jobs:
            frames = scene(job, *self.route)
            for t in (-11, -3, 0.1, 1.04, 1.91, 3.2, 8):
                bed = _bed(frames, job.side, t, self.terrain)
                jacket, legs = _patient(frames, bed, t)
                poses = list(
                    extraction.parts(frames, job.side, t, jacket, legs, self.terrain)
                )
                if t in (-11, 8):
                    self.assertFalse(poses)
                    continue
                self.assertEqual(len(poses), 28)
                self.assertTrue(np.isfinite([m for _, m in poses]).all())
                feet = [
                    _point(np.linalg.inv(frames.patient), m[:3, 3])
                    for k, m in poses
                    if k == "shoe"
                ]
                self.assertEqual(len(feet), 4)
                self.assertTrue(all(0.68 < p[1] * job.side < 1.49 for p in feet))
                if t == 1.04:
                    for i, anchor in enumerate(
                        (
                            _point(jacket, (0, job.side * 0.155, 0.443)),
                            _point(legs, (0.411, job.side * 0.112, 0.051)),
                        )
                    ):
                        hands = [
                            m[:3, 3]
                            for k, m in poses[14 * i : 14 * i + 14]
                            if k in ("left_hand", "right_hand")
                        ]
                        self.assertLess(
                            math.dist(np.mean(hands, axis=0), anchor), 0.135
                        )

    def test_winch_and_steering_hands_follow_the_controls(self):
        for side in (-1, 1):
            for t in (-3, -1.4, 0, 1):
                frame = list(parts(t, 6 + t, side))
                self.assertTrue(np.isfinite([m for _, _, m in frame]).all())
                levers = [m for k, _, m in frame if k == "lever"]
                helm = next(m for k, _, m in frame if k == "helm")
                hands = [
                    m[:3, 3] for k, _, m in frame if k in ("left_hand", "right_hand")
                ]
                goals = [_point(helm, (s * 0.19, 0, 0)) for s in (-1, 1)]
                goals.extend(_point(m, (0, 0, 0.248)) for m in levers)
                np.testing.assert_allclose(hands, goals, atol=0.00001)
                self.assertEqual(sum(k == "wheel" for k, _, _ in frame), 6)
        for k, mesh, _ in frame:
            if isinstance(k, tuple) and k[0] == "chassis":
                _check_mesh(self, mesh)

    def test_heavy_truck_tracks_both_verges_and_releases_for_the_crane(self):
        removal = Removal(
            SimpleNamespace(_mesh=lambda data: data), self.track, *self.route
        )
        for station, side, crane in (
            (638, 1, 805),
            (219, 1, 204),
            (2711, -1, 2722),
            (10, -1, 3430),
        ):
            job = Recovery(1, station, 0, 0, side, crane, 0, 5, medical=True)
            for t in np.linspace(job.depart, job.ready - 4.01, 5):
                car = location(job, t, *self.route)[0]
                (_, truck), *crew = removal._tow(job, t)
                cam = tow_pose(job, t, self.route[:3], self.terrain)
                np.testing.assert_allclose(cam[0], truck)
                self.assertAlmostEqual(
                    math.dist(car[:2], truck[:2, 3]), 5.62, delta=0.006
                )
                self.assertTrue(np.isfinite([m for _, m in crew]).all())
                bar = crew[-1][1]
                self.assertAlmostEqual(
                    math.dist(_point(bar, (1, 0, 0))[:2], car[:2]),
                    2.09 if job.route > 0 else 1.52,
                    delta=0.002,
                )
            self.assertEqual(list(removal._tow(job, job.ready)), [])
