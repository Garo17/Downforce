"""Pit crew snapshots driven by the GP's shared stall clock, without OpenGL."""

import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.crew_mesh import SOCKET
from downforce.damage import REPAIR_TIME
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.pit3d import PitBox, PitView, WheelChange, Work
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import WET
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car


class PitViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )

    def setUp(self):
        self.gp = GrandPrix(self.practice, 5, 1967, weather="dry")

    def arrive(self, i, stop, when=0):
        gp = self.gp
        gp.pits.schedule(i, [stop])
        gp.race.elapsed = when
        gp.race.timers[i].laps = 1
        gp.pits.crossing(i)
        return gp.pits.visits[i]

    def tick(self, age):
        self.gp.race.elapsed = ENTRY + age
        self.gp.pits.tick()

    def test_shared_stall_handover_from_both_cars(self):
        first = self.arrive(0, Stop(1, WET, 0))
        second = self.arrive(1, Stop(1, WET, 0), 0.5)
        self.assertGreater(second.wait, 0)
        # From the last queued tick through the first 0.75 s of the next service.
        previous = None
        for tick in range(-1, round(0.75 / DT) + 1):
            self.tick(first.service + tick * DT)
            a, b = (PitView(self.gp, i, 2, (914, 434)) for i in (0, 1))
            self.assertEqual(second.phase, "queue" if tick < 0 else "service")
            self.assertEqual(a.locations, b.locations[::-1])
            self.assertGreater(a.locations[0] - a.locations[1], 4.5)
            if previous is None:
                self.assertEqual(b.box.car.number, 7)
            else:
                for x, old in zip(a.locations, previous, strict=True):
                    self.assertLess(abs(x - old), 0.5, "Car jumped during crew handover")
            previous = a.locations
        self.tick(first.service + 1)
        view = PitView(self.gp, 0, 2, (914, 434))
        self.assertEqual(view.box.car.number, 8)
        self.assertAlmostEqual(view.locations[1], 0)

    def test_compact_departure_keeps_rolling_after_the_next_car_parks(self):
        first = self.arrive(0, Stop(1, WET, 0))
        self.arrive(1, Stop(1, WET, 0), 0.5)
        previous = 0
        for t in (0.45, 0.75, 1.0, 1.5, 2.5, 3.5):
            self.tick(first.service + t)
            view = PitView(self.gp, 1, 2, (914, 434))
            self.assertGreater(view.locations[1], previous)
            self.assertLess(view.locations[1], 9)
            self.assertGreater(view.work[1].compact_motion(view.box)[1], 0)
            self.assertLess(abs(view.origin[0] - view.locations[0]), 3.1)
            previous = view.locations[1]

    def test_repairs_then_wet_tyres_then_fuel(self):
        gp = self.gp
        gp.health[0].damage.update(Front=0.6, Brakes=0.7)
        gp.health[0].puncture = "FL"
        visit = self.arrive(0, Stop(1, WET, 20, repairs=("Front", "Brakes")))
        for part, age in (("Front", 1), ("Brakes", REPAIR_TIME["Front"] + 1)):
            self.tick(age)
            job = Work.sample(gp, 0)
            self.assertEqual((job.repair, job.tyre, job.fuel), (part, 0, 0))
        self.tick(visit.repair_seconds + 3)
        before = snapshot(gp)
        wheels = PitView(gp, 0, 2, (914, 434)).box
        self.assertEqual(wheels, Work.sample(gp, 0))
        self.assertEqual(snapshot(gp), before)
        self.assertIsNone(wheels.repair)
        self.assertTrue(0 < wheels.tyre < 1 and wheels.fuel == 0)
        self.assertFalse(wheels.car.wet)
        self.assertTrue(wheels.wet)
        self.tick(visit.service - 1)
        fill = Work.sample(gp, 0)
        self.assertTrue(fill.tyre == 1 and 0 < fill.fuel < 1)
        self.tick(visit.service + DT)
        leaving = Work.sample(gp, 0)
        self.assertEqual((leaving.phase, leaving.tyre, leaving.fuel), ("out", 1, 1))
        self.assertTrue(leaving.car.wet)
        self.assertIsNone(leaving.car.puncture)
        self.assertEqual(wheels.car.puncture, "FL")
        self.assertEqual(leaving.old_puncture, "FL")

    def test_discarded_flat_stays_on_the_apron_after_fitting_and_resume(self):
        for year in (1967, 1989):
            with self.subTest(year=year):
                gp = self.gp = GrandPrix(self.practice, 5, 1967, era=EraGrid(year, False))
                gp.health[0].puncture = "RR"
                visit = self.arrive(0, Stop(1, WET, 0))
                gpu = Mock(bodies={}, wheels=(object(), object()))
                gpu._mesh.side_effect = lambda data, dynamic=False: (
                    (object(), object(), Mock()) if dynamic else object()
                )
                box = PitBox(gpu)
                for time in (visit.service - DT, visit.service + DT):
                    self.tick(time)
                    view = PitView(gp, 0, 0, (914, 434))
                    parts = list(box.parts(view, 0))
                    kind = "spare" if view.crew89 else "compact tyre"
                    collapsed = {
                        mesh for key, mesh in box.models.items()
                        if isinstance(key, tuple) and key[0] == kind and key[3]
                    }
                    heights = [m[2, 3] for mesh, m in parts if mesh in collapsed]
                    np.testing.assert_allclose(heights, [0.344 * 0.67], atol=1e-6)
                self.assertIsNone(gp.health[0].puncture)
                state = snapshot(gp)
                resumed = GrandPrix(self.practice, 5, 1967, era=EraGrid(year, False))
                restore(resumed, state)
                self.assertEqual(Work.sample(resumed, 0).old_puncture, "RR")
                del state["pits"]["visits"][0]["old_puncture"]
                restore(resumed, state)
                self.assertIsNone(Work.sample(resumed, 0).old_puncture)

    def test_1989_wheel_exchange_leaves_both_sets_stationary_at_halfway(self):
        for front in (True, False):
            before = WheelChange(0.49999).positions(front)
            after = WheelChange(0.50001).positions(front)
            self.assertEqual(before[:2], after[1::-1])
            np.testing.assert_allclose(before[2], after[2], atol=0.001)
            for phase in (0.28, 0.35, 0.4, 0.6, 0.65, 0.72):
                wheel, spare, hands = WheelChange(phase).positions(front)
                self.assertEqual(wheel, hands)
                self.assertGreater(abs(wheel[0] - spare[0]), 0.68)

    def test_1989_crew_uses_car_dimensions_and_reuses_meshes(self):
        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = lambda data, dynamic=False: (
            (object(), object(), Mock()) if dynamic else object()
        )
        box = PitBox(gpu)
        self.gp = GrandPrix(self.practice, 5, 1967, era=EraGrid(1989, False))
        first = self.arrive(0, Stop(1, WET, 0))
        self.arrive(1, Stop(1, WET, 0), 0.5)
        self.tick(first.service * 0.13)
        self.assertTrue(PitView(self.gp, 0, 0, (914, 434)).crew89)
        self.gp.cars[0].wing = Car1989.wing
        view = PitView(self.gp, 0, 0, (914, 434))
        parts = list(box.parts(view, 0))
        for front, x, width, z in ((True, Car.FRONT, 0.15, 0.361), (False, -Car.REAR, 0.2, 0.399)):
            wrench = box.models[("equipment", "gun", front)]
            tips = [m @ (0, SOCKET[1], z, 1) for mesh, m in parts if mesh is wrench]
            self.assertEqual(len(tips), 2)
            for tip, sign in zip(tips, (-1, 1), strict=True):
                np.testing.assert_allclose(
                    tip[:3], (x, sign * (Car.HALF_TRACK + 0.91 * width), z), atol=1e-6
                )
        count = gpu._mesh.call_count
        list(box.parts(view, 0))
        self.assertEqual(gpu._mesh.call_count, count)

        # The second car is still rolling forward. Its wheels must stay on it.
        self.tick(first.service + 0.23)
        view = PitView(self.gp, 1, 0, (914, 434))
        self.assertLess(view.locations[0], -2)
        parts = list(box.parts(view, 0))
        self.assertAlmostEqual(parts[2][1][0, 3], view.locations[0] + Car.FRONT, places=5)
