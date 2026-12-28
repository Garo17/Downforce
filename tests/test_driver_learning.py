import json
import unittest
from collections import OrderedDict
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from downforce import race_learning
from downforce.driver_learning import (
    SECTORS,
    WINDOW_TICKS,
    DriverLearning,
    RoutePolicy,
    circuit_key,
)
from downforce.duel import grid
from downforce.neural import Driver, Road, driving_features
from downforce.pack import Pack
from downforce.pack import grid as race_grid
from downforce.practice import Practice
from downforce.route_learning import train_route
from downforce.track import Track
from downforce.vehicle import Car
from tests import WAIT_SCALE
from tests.test_neural import held_out_track

CIRCUIT = Path(__file__).resolve().parents[1] / "circuits" / "Sandwort.png"


class DriverLearningTests(unittest.TestCase):
    def test_competitive_reward_trains_an_individual_value_head(self):
        state = driving_features((.1, .2, .1, 0, .1, .5))
        clean, contact = DriverLearning(), DriverLearning()
        for driver, hit in ((clean, False), (contact, True)):
            self.assertEqual(driver.select(True, 2, state), 2)
            for i in range(WINDOW_TICKS):
                driver.record(.2, hit, False, False, int(not hit and i == 45))
        self.assertGreater(sum(clean.to_dict()["heads"][1][2]), 0)
        self.assertLess(sum(contact.to_dict()["heads"][1][2]), 0)
        # Isolate the trained layer by giving both drivers identical overall
        # scores, practice preference, and experience of all three actions.
        for driver in (clean, contact):
            driver.scores[1] = [42.] * 3
            driver.visits[1] = [4] * 3
        self.assertEqual(clean.select(True, 0, state), 0)
        self.assertEqual(clean.select(True, 1, state), 1)
        self.assertNotEqual(contact.select(True, 2, state), 2)
        self.assertEqual(clean.select(True, 2, state), 2)
        saved = clean.to_dict()
        copy = DriverLearning.from_dict(saved)
        self.assertEqual(copy.to_dict(), saved)
        saved["heads"][1][2][0] = 9
        self.assertNotEqual(saved, copy.to_dict())
        with self.assertRaises(ValueError):
            DriverLearning.from_dict(saved)

    def test_qualifying_to_race_keeps_half_finished_training(self):
        road = Road(Track(CIRCUIT))
        qualifying, race = [SimpleNamespace(pack=Pack(road, race_grid(road.track), (1,) * 6)) for _ in range(2)]
        race_learning.install(qualifying, None, [None] * 6)
        driver = qualifying.pack.drivers[0]
        car = qualifying.pack.cars[0]
        driver.controls(car)
        for _ in range(WINDOW_TICKS - 1):
            driver.record_experience(car, progress=.1, contact=True)
        reward = driver.learning.to_dict()["pending"][0]
        self.assertTrue(reward[7])
        self.assertTrue(reward[8])
        race_learning.install(race, None, race_learning.results(qualifying))
        pending = race.training[0].to_dict()["pending"][0]
        self.assertEqual(pending[:7], reward[:7])
        self.assertEqual(pending[8], reward[8])
        self.assertFalse(pending[7])
        race.pack.drivers[0].record_experience(race.pack.cars[0], progress=.1, contact=True)
        self.assertEqual(race.training[0].windows, 1)
        self.assertEqual(qualifying.training[0].windows, 0)
        self.assertLess(race.training[0].scores[0][0], -30)

    def test_network_compares_passing_with_following_on_a_safe_straight(self):
        track = held_out_track()
        track.set_start(235, 33)
        road = Road(track)
        x, y, h = track.spawn
        cars = [Car(x, y + 1.2, h), Car(x + 16, y + 1.2, h)]
        for car, speed in zip(cars, (26, 17), strict=True):
            car.gear, car.vx = 2, speed
        paces = (1., .66)
        pack = Pack(road, cars, paces)
        me, other = pack.drivers
        for driver in pack.drivers:
            driver.attach_learning(DriverLearning())
        with patch.object(me, "policy", return_value=(.4, 0., 0.)) as neutral:
            self.assertFalse(me.wants_pass(cars[0], other, 16, 1))
            self.assertEqual(neutral.call_count, 2)
        self.assertTrue(me.wants_pass(cars[0], other, 16, 1))
        for _ in range(640):
            pairs = pack.step((0, 1), paces, ("race", "race"))
            self.assertFalse(pairs or cars[0].contact)
            me.record_experience(cars[0], progress=cars[0].speed / 120)
        self.assertGreater(me.position - other.position, 5)
        self.assertGreater(sum(me.learning.visits[1]), 0)

    def test_driver_keeps_individual_experience_and_resumes_with_pending_reward(self):
        pass_cleanly, make_contact = DriverLearning(), DriverLearning()
        for learning in (pass_cleanly, make_contact):
            self.assertEqual(learning.select(True, 2), 2)
            for _ in range(WINDOW_TICKS // 2):
                learning.record(0.20, False, False, False, 0)
        saved = json.loads(json.dumps(pass_cleanly.to_dict()))
        resumed = DriverLearning.from_dict(saved)
        for learning, contact in ((pass_cleanly, False), (resumed, False), (make_contact, True)):
            for _ in range(WINDOW_TICKS // 2):
                learning.record(0.20, contact, contact, False, 0)
        self.assertEqual(resumed.to_dict(), pass_cleanly.to_dict())
        self.assertGreater(pass_cleanly.scores[1][2], make_contact.scores[1][2])
        self.assertEqual(pass_cleanly.select(True, 2), 2)
        self.assertEqual(make_contact.select(True, 2), 0)
        self.assertEqual(pass_cleanly.visits[0], [0, 0, 0])
        pass_cleanly.reset_experience()
        self.assertEqual(pass_cleanly.visits[1][2], 1)

    def test_route_policy_changes_controls_through_the_shared_network(self):
        road = Road(Track(CIRCUIT))
        car = Car(*road.track.spawn)
        base, adapted = Driver(road), Driver(road)
        route = RoutePolicy(circuit_key(road.track), (1,) * SECTORS, (2,) * SECTORS)
        saved = json.loads(json.dumps(route.to_dict()))
        adapted.attach_learning(DriverLearning(), route_policy=RoutePolicy.from_dict(saved))
        self.assertNotEqual(base.controls(car), adapted.controls(car))
        adapted.record_experience(car, progress=0.25, contact=False)
        self.assertEqual(adapted.learning.to_dict()["pending"][0][1], 1)

    def test_circuit_identity_includes_marked_direction(self):
        track = Track(CIRCUIT)
        forward = circuit_key(track)
        self.assertEqual(forward, circuit_key(Track(CIRCUIT)))
        track.set_start(*track.route[0], reverse=True)
        self.assertNotEqual(forward, circuit_key(track))

    def test_background_practice_trains_before_signalling_ready(self):
        practice = Practice(Track(CIRCUIT))
        with patch("downforce.route_learning._CACHE", OrderedDict()):
            practice.start()
            self.assertTrue(practice.done.wait(20 * WAIT_SCALE))
        self.assertFalse(practice.error)
        self.assertTrue(practice.best.clean)
        self.assertEqual(practice.route_policy.circuit, circuit_key(practice.road.track))
        self.assertTrue(any(practice.route_policy.clear))
        self.assertTrue(any(practice.route_policy.traffic))
        self.assertGreater(practice.training_seconds, 0.0)

    def test_cancel_before_work_publishes_no_policy(self):
        practice = Practice(Track(CIRCUIT))
        practice.cancel.set()
        practice.run()
        self.assertTrue(practice.done.is_set())
        self.assertIsNone(practice.route_policy)

    def test_fresh_rollouts_repeat_and_pack_reports_competitive_experience(self):
        road = Road(Track(CIRCUIT))
        with patch("downforce.route_learning._CACHE", OrderedDict()):
            first = train_route(road, Event())
        with patch("downforce.route_learning._CACHE", OrderedDict()):
            second = train_route(road, Event())
        self.assertEqual(first, second)
        cars = grid(road.track)
        pack = Pack(road, cars, (0.84, 1.0))
        racer = pack.drivers[0]
        racer.attach_learning(DriverLearning(), route_policy=first)
        for _ in range(2 * WINDOW_TICKS):
            pack.step((0, 1), (0.84, 1.0), ("race", "race"))
            racer.record_experience(cars[0], progress=max(cars[0].speed, 0) / 120)
        self.assertGreaterEqual(racer.learning.windows, 1)
