"""Surveyed footing, telescope and load clearances without a graphics context."""

import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce.adelaide import CIRCUIT, cross_sections, wall_distances
from downforce.adelaide_cranes import MOUNTS, recovery_crane
from downforce.goldstone import _Mesh, _Site
from downforce.recovery import Recovery, location, verge
from downforce.recovery_cranes import HOOK_HEIGHT, SITES, Cranes, _parts
from downforce.terrain import Terrain
from downforce.track import Track


class CraneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Track(CIRCUIT)
        cls.road, cls.normal, _ = cross_sections(track)
        cls.walls = wall_distances(track)
        cls.terrain = Terrain(track)
        gpu = SimpleNamespace(_mesh=lambda mesh: (Mock(), Mock()))
        cls.cranes = Cranes(gpu, track, cls.terrain)

    def test_live_carrier_matches_parked_model_without_duplicating_the_jib(self):
        self.assertEqual(set(SITES), {204, 805, 1809, 2722, 3430})
        for s, (side, setback, slew, reach, height) in MOUNTS.items():
            mount = self.cranes.mounts[s]
            front = -side * self.normal[s]
            origin = self.road[s] - front * (self.walls[int(side > 0)][s] + setback)
            site = _Site(_Mesh(), origin, front)
            recovery_crane(site, slew, reach, height, live=True)
            site.mesh.foundation(0, *origin)
            carrier = site.mesh.vertices(self.terrain)
            self.assertAlmostEqual(float(carrier[:, 2].max()), mount.pivot[2] + 3.36, places=4)
            site.mesh = _Mesh()
            recovery_crane(site, slew, reach, height)
            site.mesh.foundation(0, *origin)
            parked = site.mesh.vertices(self.terrain)
            np.testing.assert_array_equal(parked[: len(carrier)], carrier)
            # The parked block has the same saddle position in both scenes.
            self.assertLess(np.linalg.norm(parked[:, :3] - mount.rest, axis=1).min(), 0.18)
            self.assertAlmostEqual(float(parked[:, 2].max()), mount.height + 0.64, places=4)

    def test_load_stays_on_hook_and_above_fence_at_all_five_sites(self):
        for s, side in SITES.items():
            job = Recovery(0, s - 27, 0, 0, side, s, 1, 6)
            mount = self.cranes.mounts[s]
            pickup, heading = verge(self.road, self.normal, self.walls, side, s)
            np.testing.assert_allclose(mount.pickup[:2], pickup)
            self.assertAlmostEqual(mount.heading, heading)
            for now in np.linspace(job.ready + 3, job.landed + 2, 51):
                car, _, hook = location(
                    job, now, self.road, self.normal, self.walls, self.terrain
                )
                np.testing.assert_allclose(hook - car, (0, 0, HOOK_HEIGHT))
                lateral = side * self.normal[s] @ (car[:2] - self.road[s])
                offset = lateral - self.walls[int(side > 0)][s]
                if -1.45 < offset < 8.95:
                    self.assertGreater(car[2] - self.terrain.sample(*car[:2]), 4.5)
                if now >= job.landed:
                    self.assertAlmostEqual(offset, 9)
                    self.assertAlmostEqual(car[2], self.terrain.sample(*car[:2]))
                parts = dict(_parts(mount, hook))
                np.testing.assert_allclose(parts["hook"][:3, 3], hook, rtol=0, atol=0.0001)
                upper = parts["tip"] @ (0, 0.29, 0, 1)
                np.testing.assert_allclose(upper, parts["falls"] @ (0, 0, 1, 1), atol=0.00015)
                np.testing.assert_allclose(parts[3][:3, 3], parts["tip"][:3, 3], atol=0.00015)
                self.assertGreater(parts["falls"][2, 2], 1)
                for i in range(3):
                    distance = math.dist(parts[i][:3, 3], parts[i + 1][:3, 3])
                    self.assertTrue(0.5 < distance < 7.5)

    def test_seek_mirror_and_shadow_reuse_rig_without_moving_unassigned_cranes(self):
        jobs = [Recovery(i, s, 0, 0, SITES[s], s, 0, 6) for i, s in enumerate((204, 1809))]
        parked = self.cranes.frame((), 0)
        now = jobs[0].lift + 5
        raised = self.cranes.frame(jobs, now)
        self.assertIs(raised, self.cranes.frame(jobs, now))
        count = len(self.cranes.meshes)
        for i, s in enumerate(SITES):
            a = i * count
            self.assertEqual(parked[a] is raised[a], s not in (204, 1809))
        settled = self.cranes.frame(jobs, jobs[0].end)
        for i, (old, new) in enumerate(zip(parked, settled, strict=True)):
            if i % count == 1:
                self.assertIs(old[0], new[0])
                np.testing.assert_array_equal(old[1][:, 3], new[1][:, 3])
                self.assertFalse(np.array_equal(old[1], new[1]))
            else:
                self.assertIs(old, new)
        again = self.cranes.frame(jobs, now)
        for (a, x), (b, y) in zip(raised, again, strict=True):
            self.assertIs(a, b)
            np.testing.assert_array_equal(x, y)

        # A narrow crop of the block excludes the carrier but keeps the full rig.
        x, y, _ = raised[count - 1][1][:3, 3]
        planes = np.array(
            ((1, 0, 0, 1 - x), (-1, 0, 0, 1 + x), (0, 1, 0, 1 - y), (0, -1, 0, 1 + y))
        )
        for layer in (0, 1):
            matrix = Mock()
            self.cranes.draw(matrix, planes, raised, layer)
            self.assertEqual(matrix.write.call_count, count)
            self.cranes.meshes["hook"][layer].render.assert_called_once()
