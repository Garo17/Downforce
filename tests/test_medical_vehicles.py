"""Vehicle handoff, emergency lighting and loading clearance at Adelaide."""

import math
import unittest
from types import SimpleNamespace

import numpy as np

from downforce import medical_mesh as mesh
from downforce.adelaide import CIRCUIT, cross_sections, wall_distances
from downforce.medical import SITES, Medical
from downforce.medical_vehicles import (
    MedicalVehicles,
    _door,
    _wheels,
    moving_vehicle,
    scene,
)
from downforce.terrain import Terrain
from downforce.track import Track


class MedicalVehiclesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Track(CIRCUIT)
        cls.road, cls.normal, _ = cross_sections(track)
        cls.terrain = Terrain(track)
        cls.walls = wall_distances(track)
        cls.path = cls.road, cls.normal, cls.walls, cls.terrain
        gpu = SimpleNamespace(_mesh=lambda data: (data, data))
        cls.fleet = MedicalVehicles(gpu, *cls.path)

    def job(self, site, station):
        side = SITES[site]
        lateral = self.walls[int(side > 0)][station] - 1.50
        x, y = self.road[station] + side * self.normal[station] * lateral
        call = SimpleNamespace(driver=0, station=station, x=x, y=y, leave=7)
        return Medical(call, site, 2)

    def test_depots_and_replay_of_incident_on_both_sides(self):
        empty = self.fleet.frame((), 0)
        self.assertEqual(len(empty), 5 * len(SITES))
        self.assertIs(empty, self.fleet.frame((), 0))
        waiting = self.fleet.frame((), 3)
        for i, part in enumerate(waiting):
            if i % 5 < 3:
                self.assertIs(empty[i], part)
            else:
                self.assertFalse(np.array_equal(empty[i][1], part[1]))
        for station, side in SITES.items():
            depot = self.fleet.depots[station]
            for _, model in depot:
                direction = self.normal[station] * side
                offset = (model[:2, 3] - self.road[station]) @ direction
                self.assertGreater(offset, self.walls[int(side > 0)][station] + 2)
            job = self.job(station, station)
            event = self.fleet.frame((job,), job.extract)
            self.assertIs(event, self.fleet.frame((job,), job.extract))
            self.assertFalse(any(part is depot[0] for part in event))
            self.assertEqual(sum(shadow is None for (_, shadow), _ in event), 4)
            parked = self.fleet.frame((), job.end)
            for (_, a), (_, b) in zip(parked, self.fleet.frame((job,), job.end), strict=True):
                np.testing.assert_array_equal(a, b)
            replay = self.fleet.frame((job,), job.extract)
            for ((m, _), a), ((n, _), b) in zip(event, replay, strict=True):
                self.assertIs(m, n)
                np.testing.assert_array_equal(a, b)

    def test_verge_parking_and_tyre_contact_on_curves_and_past_the_line(self):
        for site, station in ((159, 203), (783, 946), (498, 2), (3549, 3451), (2564, 2719)):
            job = self.job(site, station)
            parking = scene(job, *self.path)
            for van, distance in ((False, -6.15), (True, 7.9)):
                arrival = job.ambulance if van else job.arrival

                def run(t, van=van, job=job):
                    return list(self.fleet._run(job, t, van))

                stop = run(arrival)[0][1]
                np.testing.assert_array_equal(stop, parking.ambulance if van else parking.car)
                for now in (arrival - 3.9, arrival, job.depart + 1.5):
                    np.testing.assert_array_equal(
                        run(now)[0][1], moving_vehicle(job, now, van, *self.path)
                    )
                delta = stop[:2, 3] - parking.patient[:2, 3]
                self.assertAlmostEqual(math.hypot(*delta), abs(distance), delta=0.015)
                self.assertGreater((delta @ parking.patient[:2, 0]) * distance, 0)
                self.assertGreater(math.dist(run(arrival - 3)[0][1][:2, 3], stop[:2, 3]), 3)
                self.assertGreater(math.dist(run(job.depart + 3)[0][1][:2, 3], stop[:2, 3]), 3)
                for wheel in _wheels(stop, van, 0, self.terrain):
                    x, y, z = wheel[:3, 3]
                    ground = self.terrain.sample(x, y)
                    self.assertAlmostEqual(z - ground, mesh.RADIUS[van], places=4)

    def test_bearers_have_clear_access_and_doors_close_before_departure(self):
        for site in (783, 498):
            job = self.job(site, site)
            parking = scene(job, *self.path)
            parts = list(self.fleet._run(job, job.extract, True))
            doors = [
                (v, m) for (v, _), m in parts if any(v is mesh.rear_door(s) for s in (-1, 1))
            ]
            self.assertEqual(len(doors), 2)
            for v, m in doors:
                local = np.linalg.inv(parking.ambulance) @ m
                points = v[:, :3] @ local[:3, :3].T + local[:3, 3]
                self.assertGreater(abs(points[:, 1]).min(), 0.79)
            for s in (-1, 1):
                self.assertAlmostEqual(_door(job, True, s, job.ambulance), 0)
                self.assertAlmostEqual(_door(job, True, s, job.depart), 0)
                self.assertAlmostEqual(_door(job, False, s, job.depart), 0)
                self.assertEqual(_door(job, False, s, job.assessment) == 0, s == job.side)
            doctor = mesh.occupant(False, -job.side, True)
            for now, visible in (
                (job.arrival, True),
                (job.assessment, False),
                (job.depart, True),
            ):
                crew = self.fleet._run(job, now, False)
                self.assertEqual(any(v is doctor for (v, _), _ in crew), visible)

    def test_rear_door_sweeps_clear_of_curved_concrete_wall(self):
        # Both changes in width through Senna, plus Britannia and East Terrace.
        for site, station in ((159, 193), (498, 224), (2564, 2706), (783, 767)):
            job = self.job(site, station)
            van = scene(job, *self.path).ambulance
            for now in np.linspace(job.ambulance, job.ambulance + 1.8, 41):
                angle = _door(job, True, job.side, now)
                x = mesh.REAR + job.side * 0.94 * math.sin(angle)
                y = job.side * 0.94 * (1 - math.cos(angle))
                tip = (van @ (x, y, 1.15, 1))[:2]
                i = np.argmin(np.sum((self.road - tip) ** 2, axis=1))
                lateral = (tip - self.road[i]) @ self.normal[i] * job.side
                self.assertGreater(self.walls[int(job.side > 0)][i] - lateral, 0.07)

    def test_seated_crew_fit_under_roof_and_lamps_rotate_on_pause_safe_clock(self):
        job = self.job(783, 792)
        for van in (True, False):
            crew = mesh.occupant(van, 1)
            self.assertLess(crew[:, 2].max(), 1.938 if van else 1.42)

            def lights(t, van=van):
                return [m for (_, shadow), m in self.fleet._run(job, t, van) if shadow is None]

            first = lights(job.extract)
            second = lights(job.extract + 0.081)
            self.assertEqual(len(first), 2)
            for a, b in zip(first, second, strict=True):
                np.testing.assert_array_equal(a[:3, 3], b[:3, 3])
                self.assertFalse(np.allclose(a, b))
        self.assertLess(mesh.occupant(False, -1, True)[:, 2].max(), 1.42)
