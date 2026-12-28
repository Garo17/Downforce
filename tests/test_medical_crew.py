"""Headless checks of both sides of the Adelaide medical handover."""

import unittest
from types import SimpleNamespace

import numpy as np

from downforce.adelaide import CIRCUIT, cross_sections, wall_distances
from downforce.intervention import Call
from downforce.medical import Medical
from downforce.medical_crew import (
    MedicalCrew,
    _bed,
    _belts,
    _driver,
    _kit,
    _point,
    _stretcher,
    medic,
)
from downforce.medical_mesh import REAR
from downforce.medical_vehicles import _door, scene
from downforce.terrain import Terrain
from downforce.track import Track
from tests.test_marshal_mesh import _check_mesh


class MedicalCrewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Track(CIRCUIT)
        road, normal, _ = cross_sections(track)
        walls = wall_distances(track)
        cls.terrain = Terrain(track)
        cls.route = road, normal, walls, cls.terrain
        cls.jobs = []
        for i, site, station, side in ((1, 783, 766, 1), (2, 498, 490, -1)):
            xy = road[station] + side * normal[station] * (walls[int(side > 0)][station] - 1.5)
            call = Call(i, site, station, *xy, 0, True, False)
            cls.jobs.append(Medical(call, site, 0))

    def setUp(self):
        self.crew = MedicalCrew(SimpleNamespace(_mesh=lambda vertices: vertices), *self.route)

    def test_mesh_quality_and_team_colours(self):
        for m in (*_kit().values(), _stretcher(), _belts(), *_driver(8)):
            _check_mesh(self, m)
        for i in range(4):
            self.assertIs(medic(i), medic(i))
            _check_mesh(self, medic(i))
        self.assertFalse(np.array_equal(_driver(8)[0], _driver(9)[0]))

    def test_doctor_and_radio_arrive_before_the_bearers(self):
        for job in self.jobs:

            def has_mesh(key, time, j=job):
                return any(mesh is _kit()[key] for mesh, _ in self.crew.frame([j], time))

            self.assertFalse(self.crew.frame([job], job.arrival))
            self.assertTrue(has_mesh(("head", 0), job.assessment))
            self.assertFalse(has_mesh("radio", job.ambulance))
            self.assertTrue(has_mesh("radio", job.ambulance + 1))
            self.assertTrue(has_mesh(("head", 2), job.extract))
            self.assertTrue(has_mesh(("head", 3), job.extract))
            self.assertFalse(self.crew.frame([job], job.depart))

    def test_helmet_matches_seat_then_driver_and_belts_follow_the_stretcher(self):
        for job in self.jobs:
            bases = scene(job, *self.route)
            jacket, legs = _driver(job.driver + 7)
            before = self.crew.frame([job], job.lift - 1 / 120)
            self.assertFalse(any(m is jacket for m, _ in before))
            for t in (0, 1.2, 2.64, 3.8, 5.4, 6.6, 7):
                frame = self.crew.frame([job], job.lift + t)
                pose = {id(mesh): matrix for mesh, matrix in frame}
                if t == 0:
                    helmet = _point(pose[id(jacket)], 0, 0, 0.694)
                    np.testing.assert_allclose(
                        helmet, _point(bases.patient, 0.03, 0, 0.78), atol=0.016
                    )
                elif t >= 2.64:
                    deck = pose[id(_stretcher())]
                    np.testing.assert_array_equal(deck, pose[id(_belts())])
                    np.testing.assert_allclose(
                        pose[id(legs)][:3, 3], _point(deck, -0.018, 0, 0.203), atol=0.0003
                    )
                    np.testing.assert_allclose(pose[id(jacket)][:3, 2], -deck[:3, 0], atol=0.00001)

    def test_end_grips_and_input_to_the_ambulance_rails(self):
        for job in self.jobs:
            bases = scene(job, *self.route)
            for t in (-2.0, 0, 1, 2, 3, 3.45, 4.05):
                frame = self.crew.frame([job], job.lift + t)
                palms = [
                    m[:3, 3]
                    for data, m in frame
                    if data is _kit()["left_hand"] or data is _kit()["right_hand"]
                ]
                bed = _bed(bases, job.side, t, self.terrain)
                targets = [
                    _point(bed, end * 1.017, end * s * 0.204) for end in (-1, 1) for s in (-1, 1)
                ]
                np.testing.assert_allclose(palms[-4:], targets, atol=0.002)
            for t in (5.55, 6.5, 7):
                bed = _bed(bases, job.side, t, self.terrain)
                latch = np.linalg.inv(bases.ambulance) @ bed
                np.testing.assert_allclose(latch[:3, :3], np.eye(3), atol=1e-5)
                np.testing.assert_allclose(latch[1:3, 3], (0, 0.88), atol=0.0004)
                self.assertAlmostEqual(
                    float(_stretcher()[:, 2].min() + latch[2, 3]), 0.69, delta=0.001
                )
            self.assertAlmostEqual(float(latch[0, 3]), -1.26, delta=0.0004)

    def test_mirror_and_replay_have_the_same_grounded_pose(self):
        job = self.jobs[0]
        now = job.lift + 1.94
        frame = self.crew.frame((job,), now)
        self.assertIs(frame, self.crew.frame((job,), now))
        for age in np.linspace(-12.9, 8.65, 80):
            actors = []
            for mesh, model in self.crew.frame((job,), job.lift + age):
                self.assertTrue(np.isfinite(model).all())
                if mesh is _kit()["shin"] or mesh is _kit()["thigh"]:
                    self.assertAlmostEqual(np.linalg.norm(model[:3, 1]), 1, delta=0.002)
                if any(mesh is _kit()["torso", i] for i in range(4)):
                    for other in actors:
                        self.assertGreater(np.linalg.norm(model[:3, 3] - other), 0.55)
                    actors.append(model[:3, 3])
        for (m, pose), (other, replay) in zip(frame, self.crew.frame((job,), now), strict=True):
            self.assertIs(m, other)
            np.testing.assert_array_equal(pose, replay)

    def test_paramedic_walks_outside_the_swinging_rear_door(self):
        for job in self.jobs:
            van = np.linalg.inv(scene(job, *self.route).ambulance)
            side = -job.side
            hinge = np.array((REAR, 0.94 * side))
            for start in (job.ambulance + 0.5, job.loaded):
                for t in np.linspace(start, start + 1.5, 16):
                    a = _door(job, True, side, t)
                    direction = side * np.array((np.sin(a), -np.cos(a)))
                    frame = self.crew.frame((job,), t)
                    torso = next(m for data, m in frame if data is _kit()["torso", 1])
                    offset = (van @ torso)[:2, 3] - hinge
                    nearest = direction * np.clip(offset @ direction, 0, 0.94)
                    self.assertGreater(np.linalg.norm(offset - nearest), 0.4)
