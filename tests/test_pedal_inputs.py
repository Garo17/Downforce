"""Driver pedal commands reach both DF-89 views at the simulation tick rate."""

import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import Car1989
from downforce.adelaide_grid import GridRace
from downforce.classification import DT
from downforce.cockpit import Cockpit
from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.scene3d import Pose
from downforce.strategy import Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car

REST = (0.0, 0.0, 0.0)


class PedalInputsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")

    def drive(self, car, ticks, throttle, brake):
        for _ in range(ticks):
            car.step(DT, throttle, brake, 0, self.track)
        return Pose.sample(0, car)

    def test_contact_travel_follows_commands_before_mechanical_factors(self):
        car = Car1989(*self.track.spawn)
        car.gear = 2
        car.drive_factor = 0
        car.brake_factor = 0
        car.vx = 16
        early = self.drive(car, 2, 0.72, 0.47)
        self.assertTrue(0 < early.pedals[1] < 0.47)
        self.assertTrue(0 < early.pedals[2] < 0.72)
        self.assertTrue(0 < early.brake_reach < 1)
        both = self.drive(car, 12, 0.72, 0.47)
        self.assertEqual(both.pedals, (0.0, 0.47, 0.72))
        self.assertEqual(both.brake_reach, 1.0)
        self.assertEqual(Pose.sample(0, car, elapsed=100).pedals, both.pedals)
        cam = SimpleNamespace()
        view = Cockpit(cam, [both], 0, (640, 360))
        self.assertEqual((view.pedals, view.brake_reach), (both.pedals, both.brake_reach))
        self.assertIs(view.pedals, both.pedals)
        self.assertEqual(early.pedals[1], early.pedals[2])
        stop = self.drive(car, 20, -1.0, 2.0)
        self.assertEqual(stop.pedals, (0.0, 1.0, 0.0))

    def test_brake_foot_transfer_is_independent_of_pressure(self):
        light = Car1989(*self.track.spawn)
        hard = Car1989(*self.track.spawn)
        a = self.drive(light, 4, 0.0, 0.16)
        b = self.drive(hard, 4, 0.0, 1.0)
        self.assertLess(a.pedals[1], b.pedals[1])
        self.assertEqual(a.brake_reach, b.brake_reach)
        self.assertTrue(0 < a.brake_reach < 1)
        self.assertEqual(self.drive(hard, 12, 0.0, 1.0).brake_reach, 1.0)
        returning = self.drive(hard, 8, 0.65, 0.0)
        self.assertEqual(returning.pedals[1], 0.0)
        self.assertTrue(0 < returning.brake_reach < 1)
        self.assertEqual(self.drive(hard, 8, 0.65, 0.0).brake_reach, 0.0)

    def test_clutchless_manual_animates_launch_and_accepted_shifts(self):
        car = Car1989(*self.track.spawn)
        self.assertIsNone(car.clutch)
        self.assertEqual(Pose.sample(0, car).pedals, REST)
        self.assertEqual(self.drive(car, 8, 0.75, 0.0).pedals[0], 1.0)
        self.assertEqual(self.drive(car, 45, 0.75, 0.0).pedals[0], 0.0)
        car.shift(1)
        early = self.drive(car, 2, 0.41, 0.0)
        self.assertTrue(0 < early.pedals[0] < 1)
        self.assertEqual(self.drive(car, 6, 0.41, 0.0).pedals[0], 1.0)
        self.assertEqual(self.drive(car, 30, 0.41, 0.0).pedals[0], 0.0)
        car.gear = max(car.REDLINE_SPEED)
        car.shift(1)
        self.assertEqual(self.drive(car, 10, 0.41, 0.0).pedals[0], 0.0)

    def test_gearbox_refits_and_engine_year_reset_the_pedal_layout(self):
        car = Car1989(*self.track.spawn, number=9)
        car.shift(1)
        paddle = self.drive(car, 15, 0.31, 0.42)
        self.assertTrue(paddle.paddles)
        self.assertEqual(paddle.pedals, (0.0, 0.42, 0.31))
        self.assertEqual(paddle.brake_reach, 0.0)
        car.fit_gears(GearSetup())
        car.shift(1)
        manual = self.drive(car, 10, 0.31, 0.42)
        self.assertEqual(manual.pedals, (1.0, 0.42, 0.31))
        self.assertGreater(manual.brake_reach, 0.9)
        car.fit_gears(None)
        self.assertEqual(Pose.sample(0, car).pedals, REST)
        self.assertEqual(self.drive(car, 10, 0.31, 0.42).brake_reach, 0.0)

        gp = Car(*self.track.spawn)
        EraGrid(1989, False).apply(gp, 0)
        self.assertGreater(self.drive(gp, 12, 0.5, 0.5).brake_reach, 0.9)
        EraGrid(1990, False).apply(gp, 0)
        self.assertEqual(self.drive(gp, 12, 0.5, 0.5).pedals, REST)
        self.assertEqual(Pose.sample(0, gp).brake_reach, 0.0)

    def test_actual_clutch_take_up_is_visible(self):
        car = Car(*self.track.spawn)
        EraGrid(1989, False).apply(car, 0)
        held = self.drive(car, 36, 0.20, 1.0)
        self.assertGreater(car.clutch.engagement, 0)
        self.assertLess(car.clutch.engagement, 1)
        self.assertAlmostEqual(held.pedals[0], 1 - car.clutch.engagement)

    def test_gp_launch_hold_and_pit_entry_feed_simulated_motion(self):
        gp = GrandPrix(
            Practice(self.track), 3, 1967, era=EraGrid(1989, False),
            gear_setup=(GearSetup(), GearSetup(paddles=True)),
        )
        manual, paddle = gp.cars[:2]
        start = manual.x, manual.y
        for _ in range(20):
            gp.step()
        clutch, brake, gas = Pose.sample(0, manual).pedals
        self.assertEqual((manual.x, manual.y), start)
        self.assertEqual((clutch, brake), (1.0, 0.0))
        self.assertAlmostEqual(gas, manual.clutch.throttle)
        self.assertEqual(Pose.sample(1, paddle).pedals[0], 0.0)
        for _ in range(gp.countdown + 120):
            gp.step()
        self.assertLess(Pose.sample(0, manual).pedals[0], 1.0)

        gp.pits._arrive(0, Stop(1, None, 0))
        for _ in range(20):
            gp.step()
        self.assertEqual(Pose.sample(0, manual).pedals, REST)
        self.assertEqual(Pose.sample(0, manual).brake_reach, 0.0)

    def test_manual_and_paddle_drivers_resume_with_their_own_pedals(self):
        practice = Practice(self.track)
        practice.run()
        setups = GearSetup(), GearSetup(paddles=True)

        def race():
            return GrandPrix(practice, 3, 1967, era=EraGrid(1989, False), gear_setup=setups)

        live = race()
        for _ in range(live.countdown + 206):
            live.step()
        resumed = race()
        restore(resumed, snapshot(live))
        # Allow both feet to reach the current controls after loading.
        for _ in range(16):
            live.step()
            resumed.step()
        for i, setup in enumerate(setups):
            pose = Pose.sample(i, resumed.cars[i])
            self.assertEqual(pose.paddles, setup.paddles)
            self.assertEqual(pose.pedals, live.cars[i].pedal_pose[0])
            self.assertGreater(max(pose.pedals), 0)

    def test_adelaide_pilots_supply_independent_pedal_inputs(self):
        race = GridRace(Track(CIRCUIT), 1, personal=False)
        for _ in range(84):
            race.step()
        self.assertGreater(Pose.sample(0, race.cars[0]).pedals[2], 0.05)
        self.assertEqual(Pose.sample(2, race.cars[2]).pedals[0], 0.0)
        for i, car in enumerate(race.cars):
            pose = Pose.sample(i, car)
            pilot = race.pilots[i]
            self.assertAlmostEqual(pose.pedals[1], pilot.brake, delta=0.18)
            self.assertAlmostEqual(pose.pedals[2], pilot.gas, delta=0.18)
