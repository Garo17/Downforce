"""Paddle availability and timing follow the car's accepted shifts."""

import unittest
from types import SimpleNamespace

from downforce.adelaide_1989 import Car1989
from downforce.cockpit import Cockpit, panel_1989
from downforce.draw import H, W
from downforce.gear_setup import GearSetup
from downforce.scene3d import Pose
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car

REST = (0.0, 0.0)


def advance(car, ticks):
    for _ in range(ticks):
        car._drive(1 / 120, car.speed, 0)
    return Pose.sample(0, car)


class PaddleTests(unittest.TestCase):
    def test_factory_paddles_follow_the_chassis_and_yield_to_fitted_setup(self):
        for number in range(7, 33):
            with self.subTest(number=number):
                car = Car1989(0, 0, 0, number=number, spread=0)
                pose = Pose.sample(number - 7, car)
                self.assertEqual(pose.paddles, number in (9, 10))
                self.assertEqual(pose.paddle_pull, REST)
                self.assertEqual(pose.paddle_reach, REST)
                car.fit_gears(GearSetup())
                self.assertFalse(advance(car, 0).paddles)
                car.fit_gears(GearSetup(paddles=True))
                self.assertTrue(advance(car, 0).paddles)
                car.fit_gears(None)
                self.assertEqual(advance(car, 0).paddles, number in (9, 10))

    def test_fitted_gp_paddles_and_forward_cockpit_use_the_1989_year(self):
        for year in (1989, 1990):
            with self.subTest(year=year):
                car = Car(0, 0, 0)
                EraGrid(year, False).apply(car, 0)
                car.fit_gears(GearSetup(paddles=True))
                car.shift(1)
                pose = advance(car, 6)
                expected = year == 1989
                self.assertEqual(pose.paddles, expected)
                self.assertEqual(pose.paddle_pull, (0.0, 1.0) if expected else REST)
                self.assertEqual(pose.paddle_reach, pose.paddle_pull)
                cam = SimpleNamespace(panel_1989=panel_1989(car, 0))
                view = Cockpit(cam, [pose], 0, (W, H))
                self.assertEqual(view.panel is not None, expected)
                if expected:
                    self.assertEqual((view.paddles, view.paddle_pull), (pose.paddles, pose.paddle_pull))
                    self.assertEqual(view.paddle_reach, pose.paddle_reach)

    def test_fingers_reach_before_the_pull_and_wrap_again_after_release(self):
        for direction, hand in ((-1, 0), (1, 1)):
            car = Car1989(0, 0, 0, number=9)
            car.gear = 2
            car.shift(direction)
            self.assertEqual(advance(car, 0).paddle_reach, REST)
            reaching = advance(car, 2)
            self.assertEqual(reaching.paddle_pull, REST)
            self.assertTrue(0 < reaching.paddle_reach[hand] < 1)
            self.assertEqual(reaching.paddle_reach[1 - hand], 0)
            for _ in range(15):
                pose = advance(car, 1)
                self.assertEqual(pose.paddle_reach[hand], 1)
                self.assertEqual(pose.paddle_reach[1 - hand], 0)
                self.assertGreater(pose.paddle_pull[hand], 0)
            closing = advance(car, 4)
            self.assertEqual(closing.paddle_pull, REST)
            self.assertTrue(0 < closing.paddle_reach[hand] < 1)
            self.assertEqual(advance(car, 10).paddle_reach, REST)

    def test_repeat_shift_resumes_from_a_partly_closed_grip(self):
        car = Car1989(0, 0, 0, number=10)
        car.shift(1)
        closing = advance(car, 24)
        self.assertTrue(0 < closing.paddle_reach[1] < 1)
        car.shift(1)
        self.assertEqual(advance(car, 0).paddle_reach, closing.paddle_reach)
        self.assertGreater(advance(car, 1).paddle_reach[1], closing.paddle_reach[1])
        self.assertEqual(advance(car, 5).paddle_pull, (0.0, 1.0))
        self.assertEqual(advance(car, 24).paddle_reach, REST)

    def test_pull_peaks_during_cut_and_returns_in_simulation_time(self):
        car = Car1989(0, 0, 0, number=9)
        car.shift(1)
        self.assertEqual(advance(car, 0).paddle_pull, REST)
        early = advance(car, 3)
        self.assertTrue(0 < early.paddle_pull[1] < 1)
        peak = advance(car, 3)
        self.assertEqual(peak.paddle_pull, (0.0, 1.0))
        self.assertGreater(car._shift_time, 0)
        self.assertEqual(advance(car, 1).paddle_pull, peak.paddle_pull)
        late = advance(car, 7)
        self.assertTrue(0 < late.paddle_pull[1] < 1)
        self.assertEqual(advance(car, 8).paddle_pull, REST)
        self.assertEqual(peak.paddle_pull, (0.0, 1.0))

    def test_rapid_shifts_overlap_and_can_restart_a_returning_pull(self):
        car = Car1989(0, 0, 0, number=10)
        car.shift(1)
        advance(car, 6)
        car.shift(-1)
        overlap = advance(car, 6)
        self.assertEqual(overlap.paddle_pull[0], 1)
        self.assertTrue(0 < overlap.paddle_pull[1] < 1)
        car.shift(1)
        self.assertEqual(advance(car, 0).paddle_pull, overlap.paddle_pull)
        self.assertEqual(advance(car, 6).paddle_pull[1], 1)
        car.fit_engine(car.engine_spec)
        self.assertEqual(advance(car, 0).paddle_pull, REST)
        self.assertEqual(advance(car, 0).paddle_reach, REST)
        car.shift(-1)
        self.assertEqual(advance(car, 6).paddle_pull, (1.0, 0.0))
        car.fit_gears(GearSetup(paddles=True))
        self.assertEqual(advance(car, 0).paddle_pull, REST)
        self.assertEqual(advance(car, 0).paddle_reach, REST)

    def test_rejected_shifts_and_automatic_retries_do_not_pull(self):
        car = Car1989(0, 0, 0, number=9)
        car.gear = max(car.REDLINE_SPEED)
        car.vx = car.REDLINE_SPEED[car.gear]
        for request in (1, 0, -1):
            car.shift(request)
            self.assertEqual(car.gear, max(car.REDLINE_SPEED))
            self.assertEqual(advance(car, 6).paddle_pull, REST)
            self.assertEqual(advance(car, 0).paddle_reach, REST)

        gp = Car(0, 0, 0)
        EraGrid(1989, False).apply(gp, 0)
        gp.fit_gears(GearSetup(paddles=True, mode=2))
        gp.vx = 26
        gp.rpm = gp.REDLINE_RPM * gp.speed / gp.REDLINE_SPEED[1]
        gp._drive(1 / 120, 26, 1)
        gp.clutch.skill, gp.clutch.seed = 0.1, 1972
        gp.shift(1)
        self.assertEqual(gp.clutch.retry, 2)
        self.assertEqual(advance(gp, 6).paddle_pull, REST)
        self.assertEqual(advance(gp, 0).paddle_reach, REST)
        self.assertEqual(advance(gp, 60).paddle_pull, REST)
        self.assertEqual(gp.gear, 2)
