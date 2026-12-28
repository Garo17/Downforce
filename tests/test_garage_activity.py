"""Work on the apron stays independent of pit calls and replay order."""

import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce import garage_activity as activity
from downforce import garage_mesh
from downforce.car_1989_mesh import NAVY
from downforce.pit_background import background
from downforce.pit_boards import station
from downforce.staff_attention import StaffAttention


class GarageActivityTests(unittest.TestCase):
    def setUp(self):
        self.apron = tuple(activity._apron())
        self.box = activity._service(NAVY)

    def test_individual_schedules_change_pace_and_stops_without_resampling(self):
        self.assertEqual(self.apron, tuple(activity._apron()))
        periods = set()
        for duty in self.apron:
            w = duty.walker
            periods.add(w.ends[-1])
            self.assertGreater(len({round(l.speed, 2) for l in w.legs}), 3)
            self.assertGreater(len({round(l.rest, 1) for l in w.legs}), 3)
            self.assertGreater(len({round(l.x, 2) for l in w.legs}), 3)
        self.assertGreater(len(periods), len(self.apron) / 2)
        for t in (0.0, 15.3, 81.05, 506.75):
            steps = [activity._step(duty, t)[0] for duty in self.apron]
            self.assertTrue(any(s.motion for s in steps))
            self.assertTrue(any(not s.motion and not s.pivot for s in steps))

    def test_check_between_arrivals_and_departures_with_room_for_the_trolley(self):
        def arrival(duty, index):
            leg = duty.walker.legs[index]
            return leg.start + leg.duration - duty.walker.phase

        arrivals = set()
        for duties in (self.apron, self.box):
            for i, cart in enumerate(duties):
                if cart.walker.role != "tyres":
                    continue
                engineer = duties[i + 1]
                self.assertEqual(engineer.colour, cart.colour)
                self.assertEqual(engineer.walker.role, "engineer")
                self.assertNotEqual(engineer.walker.variant, cart.walker.variant)
                for k in range(0, len(cart.checks), 2):
                    arrivals.add(arrival(cart, k) < arrival(engineer, k))
                    for d in (cart, engineer):
                        start, end = d.checks[k]
                        self.assertGreater(end - start, 1.7)
                        for t in (start, (start + end) / 2, end):
                            now = t - d.walker.phase
                            a, b = (activity._step(q, now)[0] for q in (cart, engineer))
                            self.assertEqual(a.motion + b.motion, 0)
                            self.assertIsNone(b.pivot)
                            self.assertAlmostEqual(a.y, b.y)
                            self.assertAlmostEqual(math.cos(a.angle - b.angle), -1)
                            gap = (b.x - a.x) * -math.sin(a.angle)
                            self.assertTrue(2.19 < gap < 2.38)
                        self.assertAlmostEqual(
                            activity._step(d, (start + end) / 2 - d.walker.phase)[1], 1
                        )
        self.assertEqual(arrivals, {True, False})

    def test_turns_stops_and_loop_seams_are_continuous(self):
        for duty in self.apron + self.box:
            w = duty.walker
            for leg in w.legs:
                for at in (leg.start, leg.start + leg.duration):
                    before, after = [
                        activity._step(duty, at - w.phase + delta)[0]
                        for delta in (-1e-5, 1e-5)
                    ]
                    self.assertLess(
                        math.hypot(before.x - after.x, before.y - after.y), 1e-5
                    )
                    self.assertAlmostEqual(math.cos(after.angle - before.angle), 1)
                    self.assertLess(abs(before.motion - after.motion), 0.0001)
                    if w.role == "tyres":
                        self.assertEqual(before.angle, w.legs[0].heading)
                        self.assertAlmostEqual(after.distance, before.distance)

    def test_cached_cycles_keep_hands_and_casters_attached_after_a_stride(self):
        for duty in self.apron:
            w = duty.walker
            kit = w.variant, duty.colour, w.role
            for offset in (0.25, 0.9, 1.6, w.legs[0].duration + 2):
                step, check, _ = activity._step(duty, np.float64(offset - w.phase))
                cached = garage_mesh.sample(kit, step, 0.9, 0.2, -0.3, check)
                exact = garage_mesh.pose(
                    w.variant,
                    w.role,
                    step.distance,
                    step.motion,
                    0.9,
                    0.2,
                    -0.3,
                    pivot=step.pivot,
                    work=check,
                )
                for name in exact:
                    self.assertEqual(cached[name].dtype, np.float32)
                    if name.endswith("_wheel") or name == "trolley":
                        np.testing.assert_array_equal(cached[name], exact[name])
                    elif name.endswith("_hand") or name in ("head", "clipboard"):
                        np.testing.assert_allclose(
                            cached[name][:3, 3], exact[name][:3, 3], atol=0.002
                        )

    def test_apron_paths_keep_clear_of_working_boxes_drills_and_shutters(self):
        centres = np.array(
            [-(station(n, 26) + station(n + 1, 26)) / 2 for n in range(7, 33, 2)]
        )
        for duty in self.apron:
            legs = duty.walker.legs
            if legs[0].y < -30:
                self.assertTrue(all(30.8 < -leg.y < 33.8 for leg in legs))
                continue
            for leg in legs:
                # Car boxes finish at 17.4 m. The first columns start at 18.9 m.
                self.assertGreater(-leg.y - 0.48, 17.9)
                self.assertLess(-leg.y + 0.48, 18.9)
                self.assertGreater(abs(centres - leg.x).min(), 3.8)
                if duty.walker.role == "tyres":
                    nose = leg.x - math.sin(legs[0].heading) * 1.68
                    self.assertGreater(abs(centres - nose).min(), 3.8)
        for duty in self.box:
            # Behind the timing crew and press, in front of the roller doors.
            self.assertTrue(all(-7.5 < l.y < -6 for l in duty.walker.legs))

    def test_box_uses_race_time_across_stalled_service_clock_and_rewind(self):
        def frame(seconds, now):
            return {
                p.name: p.model
                for p in background(NAVY, seconds, StaffAttention(now, ()))
                if p.name.startswith("box/")
            }

        original = frame(1.0, 104.4)
        other = frame(1.0, 160.9)
        self.assertTrue(any(name.endswith("/trolley") for name in original))
        self.assertTrue(
            any(not np.array_equal(m, other[key]) for key, m in original.items())
        )
        replay = frame(-2.0, 104.4)
        for key, m in original.items():
            np.testing.assert_array_equal(m, replay[key])

    def test_both_passes_preserve_contact_on_a_slope_and_share_the_pose(self):
        road = np.array([[0.0, 0.0]])
        normal = np.array([[0.0, -1.0]])
        terrain = SimpleNamespace(sample=lambda x, y: x * 0.013 + y * 0.018)
        gpu = SimpleNamespace(_mesh=lambda data: (Mock(), Mock()))
        scene = activity.GarageActivity(gpu, road, normal, terrain)
        stamp = StaffAttention(1.37, ())
        camera = np.eye(4)
        camera[:3, 3] = -scene.centres[0, :3]
        planes = np.vstack((camera[3] + camera[:3], camera[3] - camera[:3]))

        def draw(layer):
            writes = []
            scene.draw(
                SimpleNamespace(write=writes.append), camera, planes, layer, stamp
            )
            return writes

        colour = draw(0)
        self.assertTrue(colour)
        self.assertTrue(all(len(b) == 64 for b in colour))
        self.assertEqual(colour, draw(1))
        self.assertLess(len(scene.transforms), len(scene.duties))
        parts = activity._parts(
            scene.duties[0], stamp.now, stamp, scene.origin, terrain
        )
        wheels = [part for part in parts if part.name.endswith("_wheel")]
        self.assertEqual(len(wheels), 4)
        for part in wheels:
            x, y, z = (
                part.vertices[:, :3] @ part.model[:3, :3].T + part.model[:3, 3]
            ).T
            self.assertLess(abs((z - terrain.sample(x, y)).min()), 0.001)
