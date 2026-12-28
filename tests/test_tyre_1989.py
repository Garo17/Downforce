"""The 1989 tyre finish follows each fitted set and stays out of the solver."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce.adelaide_1989 import Car1989
from downforce.damage import Health
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.pit3d import Work
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.renderer3d import _tyre_uniform
from downforce.scene3d import Pose
from downforce.stint import WET, Stint
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.tyre_1989 import FRESH, Scrub, Tyre, contact_flex
from downforce.vehicle import Car


def patch(speed=38, load=1670, side=0, drive=0, brake=0, grass=False, flat=False):
    return speed, load, side, drive, brake, 0, grass, flat, 0


class TyreAppearanceTests(unittest.TestCase):
    def test_sprints_follow_the_driven_distance_and_service(self):
        track = SimpleNamespace(surface_at=lambda x, y: 1)
        legacy = Car(0, 0, 0)
        legacy.vx = 29
        legacy.step(DT, 0.7, 0, 0, track)
        self.assertIsNone(legacy.tyre_scrub)
        self.assertFalse(Pose.sample(0, legacy).tyre_flex)
        car = Car1989(0, 0, 0)
        car.step(DT, 0, 0, 0, track)
        self.assertEqual(Pose.sample(0, car).tyres, FRESH)
        car.vx = 38
        car.step(DT, 0.7, 0, 0.25, track)
        first = Pose.sample(0, car)
        for _ in range(110):
            car.step(DT, 0.7, 0, 0.25, track)
        last = Pose.sample(0, car)
        for a, b in zip(first.tyres, last.tyres, strict=True):
            self.assertTrue(all(0 < x < y < 1 for x, y in zip(a.wear, b.wear, strict=True)))
        self.assertNotEqual(last.tyres[0], last.tyres[1])
        self.assertNotEqual(last.tyres[0], last.tyres[2])
        Health().service(car, (), False, 1)
        self.assertEqual(Pose.sample(0, car).tyres, last.tyres)
        Health().service(car, (), True, 1)
        self.assertEqual(Pose.sample(0, car).tyres, FRESH)

    def test_mirrored_strip_order_and_combined_contact(self):
        scrub = Scrub()
        scrub.advance([patch(side=1)] * 2 + [patch(load=0), patch(flat=True)], 1300, DT)
        fl, fr, rl, rr = scrub.sample((0,) * 4)
        self.assertGreater(fl.wear[2], fl.wear[0])
        self.assertLess(fr.wear[2], fr.wear[0])
        self.assertEqual((rl, rr), FRESH[2:])
        lateral, drive = contact_flex([patch(side=-3, drive=4)])[0]
        self.assertAlmostEqual(lateral, -0.6)
        self.assertAlmostEqual(drive, 0.8)
        self.assertEqual(contact_flex([patch(speed=0, drive=-2)]), ((0, 0),))

    def test_only_a_sustained_lock_leaves_a_spot(self):
        scrub = Scrub()
        rows = [
            patch(drive=-2, brake=1),
            patch(drive=-1.1, brake=1),
            patch(drive=2),
            patch(drive=-2, brake=1, grass=True),
        ]
        for _ in range(29):
            scrub.advance(rows, 38 * DT, DT)
        self.assertFalse(any(scrub.spots))
        scrub.advance([patch()] * 4, 38 * DT, DT)
        for _ in range(55):
            scrub.advance(rows, 38 * DT, DT)
        self.assertGreater(scrub.spots[0], 0)
        self.assertEqual(scrub.spots[1:], [0] * 3)
        scrub.advance(rows, 1e6, DT)
        self.assertEqual(scrub.spots[0], 1)
        self.assertEqual(scrub.wear, [1] * 12)

    def test_pose_freezes_real_strips_and_accounts_for_pressure(self):
        car = Car1989(0, 0, 0)
        car.pickup = (0, 0, 0.08, 0)
        stint = Stint(1, 25, (16, 20, 17, 17))
        stint.tread.wear[6:9] = [0.4, 0.5, 0.9]
        stint.rubber.grain[6] = 0.3
        stint.rubber.blister[7] = 0.4
        stint.rubber.spots[2] = 0.6
        pose = Pose.sample(0, car, stint=stint)
        self.assertGreater(pose.deflection[0], pose.deflection[1])
        self.assertEqual(pose.tyres[2], Tyre((0.4, 0.5, 0.9), (0.3, 0, 0), (0, 0.4, 0), 0.6, 0.08))
        self.assertEqual(pose.tyres[3], Tyre())
        self.assertLess(_tyre_uniform(pose, 2)[13], 0)
        self.assertGreater(_tyre_uniform(pose, 3)[13], 0)
        stint.wear = 0
        stint.rubber.grain[6] = 0
        self.assertEqual(pose.tyres[2].wear[2], 0.9)
        self.assertEqual(pose.tyres[2].grain[0], 0.3)
        self.assertEqual(Pose.sample(0, Car(0, 0, 0), stint=stint).tyres, FRESH)


class GrandPrixTyresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )

    def race(self):
        return GrandPrix(self.practice, 3, 89, weather="rain", era=EraGrid(1989, False))

    def test_pit_crew_swaps_to_the_selected_used_set_before_release(self):
        gp = self.race()
        gp.stints[0].wear = 0.84
        gp.pits.schedule(0, [Stop(1, WET, 20)])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        selected = gp.allocation.sets[0][visit.stop.set_id]
        selected.tread.wear[0] = 0.22
        selected.rubber.blister[1] = 0.1
        for age, wear in ((0.1, 0.84), (visit.service - 0.1, 0.22), (visit.service + DT, 0.22)):
            gp.race.elapsed = ENTRY + age
            gp.pits.tick()
            pose = Work.sample(gp, 0).car
            self.assertEqual(pose.tyres[0].wear[0], wear)
            self.assertEqual(pose.tyres[0].blister[1], 0.1 if wear == 0.22 else 0)

    def test_saved_stints_restore_the_same_visual_condition(self):
        gp = self.race()
        gp.countdown = 0
        for _ in range(30):
            gp.step()
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        twin = self.race()
        restore(twin, saved)
        for i, car in enumerate(gp.cars):
            before = Pose.sample(i, car, stint=gp.stints[i])
            after = Pose.sample(i, twin.cars[i], stint=twin.stints[i])
            self.assertIsNone(car.tyre_scrub)
            self.assertNotEqual(before.tyres, FRESH)
            self.assertEqual(before.tyres, after.tyres)
