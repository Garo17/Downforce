"""Exercise wheel loss from the measured contact and race pit paths."""

import json
import unittest
from dataclasses import replace
from math import atan2
from pathlib import Path

from downforce import mechanics
from downforce.adelaide_lane import DECISION, PitLine
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.storm import Conditions
from downforce.strategy import Stop
from downforce.track import ROAD, Track
from downforce.vehicle import Car
from downforce.wheel_loss import (
    LIFETIME,
    WheelLoss,
    collide,
    crash,
    height,
    motion_age,
    obstructions,
    position,
)

CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"


class WheelLossTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.goldstone = Practice(Track(CIRCUITS / "Goldstone.png"))
        cls.adelaide = Practice(Track(CIRCUITS / "Adelaide_1995.json"))

    def race(self, practice, mode="normal"):
        crew = mechanics.trial()
        crew.mode = "attack"
        gp = GrandPrix(practice, 3, 123, reliability=mode, mechanics_setup=crew.record())
        gp.countdown = 0
        return gp

    def test_side_impact_selects_nearest_axle_and_launches_only_once(self):
        gp = self.race(self.goldstone)
        car = gp.cars[0]
        car.heading, car.vx = 0.0, 12.0
        car.record_impact(13, 0.55, -0.75)
        gp.reliability.advance((0,))
        self.assertIsNone(car.wheel_loss)
        self.assertIn(0, gp.race.active)
        gp.race.elapsed = 1.0
        car.record_impact(25, -0.55, -0.75)
        gp.reliability.advance((0,))
        event = car.wheel_loss
        self.assertEqual(event.corner, "RL")
        self.assertIn(0, gp.race.retired)
        self.assertEqual(car.speed, 0)
        self.assertLess(position(event, 0.4)[1], event.y - 2)
        self.assertGreater(height(event, 0.4), 1)
        self.assertIsNone(crash(car, car.impact, 1.2))
        self.assertIs(car.wheel_loss, event)
        self.assertEqual(Conditions.sample(gp, 1).loose_wheels, ((7, False, event),))

    def test_real_missed_fastening_on_guided_and_virtual_rollout(self):
        for practice in (self.goldstone, self.adelaide):
            with self.subTest(circuit=practice.road.track.path.name):
                gp = self.race(practice)
                car = gp.cars[0]
                route = gp.pits.route
                if route:
                    route.move(car, DECISION, 11)
                gp.pits._arrive(0, Stop(1, 2, 0))
                visit = gp.pits.visits[0]
                self.assertIsNone(car.loose_wheel)
                for _ in range(3600):
                    if visit.fitted:
                        break
                    gp.race.elapsed += DT
                    gp.pits.tick()
                self.assertTrue(visit.fitted)
                self.assertEqual(car.loose_wheel, "FL")
                self.assertIsNone(car.wheel_loss)
                if not route:
                    dx, dy = gp.track.gates[0].forward
                    for other in gp.cars[1:]:
                        other.x += 50 * dx
                        other.y += 50 * dy
                for _ in range(600):
                    if car.wheel_loss:
                        break
                    gp.race.elapsed += DT
                    gp.pits.tick()
                    if not route and gp.pits.visits[0] is None:
                        dx, dy = gp.track.gates[0].forward
                        car.vx, car.vy = 5 * dx, 5 * dy
                        car.heading = atan2(dy, dx)
                        gp.reliability.advance((0,))
                self.assertIsNone(gp.pits.visits[0])
                self.assertEqual(len(gp.pits.history[0]), 1)
                self.assertEqual(car.wheel_loss.corner, "FL")
                self.assertEqual(gp.reasons[0], "Loose wheel")
                self.assertIn(0, gp.race.retired)

    def test_save_preserves_a_pending_and_an_airborne_wheel(self):
        gp = self.race(self.goldstone)
        gp.cars[0].loose_wheel = "FR"
        car = gp.cars[1]
        car.record_impact(25, 0.4, -0.8)
        gp.reliability.advance((1,))
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        restored = self.race(self.goldstone)
        restore(restored, saved)
        self.assertEqual(restored.cars[0].loose_wheel, "FR")
        self.assertEqual(restored.cars[1].wheel_loss, car.wheel_loss)
        self.assertEqual(snapshot(restored), saved)
        wheel = saved["incident_state"]["wheels"][1][1]
        wheel.pop("redirected")
        wheel.pop("rise")
        restore(restored, saved)
        self.assertEqual(restored.cars[1].wheel_loss, car.wheel_loss)
        saved["incident_state"].pop("wheels")
        restore(restored, saved)
        self.assertIsNone(restored.cars[0].loose_wheel)
        self.assertIsNone(restored.cars[1].wheel_loss)

    def test_missing_corner_has_no_contact_load_and_cannot_take_power(self):
        car = Car(*self.goldstone.road.track.gates[0].center, 0.0)
        car.vx = 12.0
        car.record_impact(25, 0.4, -0.8)
        crash(car, car.impact, 0.0)
        car.step(DT, 1, 0, 0, self.goldstone.road.track)
        self.assertEqual(car.wheels[0].load, 0)
        self.assertTrue(all(w.load > 0 for w in car.wheels[1:]))
        self.assertLess(car.speed, 12.0)

    def test_swept_contact_kicks_wheel_off_line_and_punctures_other_car(self):
        gp = self.race(self.goldstone)
        source, driver = gp.cars[:2]
        x, y = gp.track.route[8]
        loss = WheelLoss("FL", 0.0, x, y, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, False)
        source.wheel_loss = loss
        gp.reasons[0] = "Loose wheel"
        gp.race.retire(0)
        gp.race.elapsed = 1.0
        gp.steps = 1
        driver.x, driver.y, driver.heading, driver.vx = x - 2.55, y - 0.6, 0, 30.0
        old = [(c.x, c.y) for c in gp.cars]
        old[1] = (x - 2.8, driver.y)
        gp.reliability.advance((1,), old=old)
        moved = source.wheel_loss
        self.assertEqual(moved.elapsed, loss.elapsed)
        self.assertEqual(moved.redirected, gp.race.elapsed)
        self.assertLess(driver.vx, 30)
        self.assertGreater(abs(driver.yaw_rate), 0)
        self.assertEqual(gp.health[1].puncture, "FR")
        self.assertGreater(position(moved, motion_age(moved, 1.25))[0], x + 1)
        self.assertIn(1, gp.race.active)
        self.assertEqual(collide(gp.track, gp.cars, (1,), 1.0 + DT), ())
        resumed = self.race(self.goldstone)
        restore(resumed, snapshot(gp))
        self.assertEqual(resumed.cars[0].wheel_loss, moved)

    def test_high_wheel_can_pass_over_car_without_contact_or_yellow(self):
        track = self.goldstone.road.track
        x, y = track.route[8]
        source, target = Car(x, y, 0), Car(x - 2.55, y, 0)
        source.wheel_loss = WheelLoss("FR", 0.0, x, y, 0.0, 0.0, 0.0, 5.9, 0, 0, False)
        target.vx = 30
        cars = (source, target)
        self.assertEqual(collide(track, cars, (1,), 0.6), ())
        self.assertEqual(obstructions(track, cars, 0.6), ())
        self.assertEqual(target.vx, 30)
        self.assertEqual(len(obstructions(track, cars, 1.3)), 1)
        self.assertEqual(obstructions(track, cars, LIFETIME), ())

    def test_stationary_wheel_in_paved_pit_lane_is_not_a_track_obstruction(self):
        track = self.adelaide.road.track
        line = PitLine(track)
        car = Car(0, 0, 0)
        line.move(car, -152, 15.5)
        self.assertEqual(track.surface_at(car.x, car.y), ROAD)
        car.wheel_loss = WheelLoss("FL", 0, car.x, car.y, 0, 0, 0, 0, 0, 0, False)
        self.assertFalse(obstructions(track, (car,), 1.0))
        line.move(car, -152, 0)
        car.wheel_loss = replace(car.wheel_loss, x=car.x, y=car.y)
        self.assertTrue(obstructions(track, (car,), 1.0))
