"""Career persistence and shared-box behaviour under repeatable service errors."""

import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce import crew_board, mechanics
from downforce.career import Career
from downforce.grand_prix import GrandPrix
from downforce.pit_data import pit_states
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop, service_time
from downforce.track import Track
from tests.test_career import finish, register


class MechanicsTests(unittest.TestCase):
    def test_training_roster_winter_and_old_save(self):
        career = Career(24)
        register(career)
        money = career.funds
        reserve = career.mechanics.members[6]
        speed = reserve.speed
        career.swap_mechanics(1, 6)
        career.train_crew("drill")
        self.assertEqual(career.funds, money - mechanics.COSTS["drill"])
        self.assertEqual(reserve.speed, speed + 3)
        self.assertGreater(reserve.fatigue, 0)
        self.assertTrue(career.crew_issue("checks"))
        saved = career.season.to_dict()
        self.assertEqual(type(career.season).from_dict(saved).mechanics, career.mechanics)
        del saved["mechanics"]
        self.assertEqual(type(career.season).from_dict(saved).mechanics, mechanics.build(career.season.seed))
        finish(career)
        career.advance()
        self.assertEqual(career.mechanics.members[1].name, reserve.name)
        self.assertEqual(career.mechanics.members[1].speed, speed + 3)
        self.assertEqual(career.mechanics.members[1].fatigue, 0)
        self.assertFalse(career.mechanics.trained)
        self.assertIsNot(career.mechanics.members[1], reserve)

    def test_pace_fatigue_wet_and_back_to_back_risk(self):
        c = mechanics.trial()
        roles = mechanics.tasks(1, 0, 0)
        slow, normal, fast = [c.estimate(m, 7, roles) for m in mechanics.MODES]
        self.assertGreater(slow[0], normal[0])
        self.assertGreater(normal[0], fast[0])
        self.assertLess(slow[1], normal[1])
        self.assertLess(normal[1], fast[1])
        self.assertGreater(c.estimate("normal", 7, roles, wet=True)[1], normal[1])
        self.assertGreater(c.estimate("normal", 7, roles, rushed=True)[1], normal[1])
        c.train("rest")
        self.assertLess(c.estimate("normal", 7, roles)[1], normal[1])
        self.assertLess(c.estimate("normal", 7, roles)[0], normal[0])

    def test_only_possible_mistakes_for_each_job(self):
        gp = SimpleNamespace(weather=SimpleNamespace(wet=True))
        for tyre, added, repairs, eligible in (
            (None, 0, 0, {5}), (None, 10, 0, {4, 5}), (None, 0, 12, {0, 5}),
            (2, 0, 0, {1, 2, 3, 5}), (1, 10, 5, set(range(6))),
        ):
            seen = set()
            c = mechanics.trial()
            c.mode = "attack"
            for seed in range(250):
                gp.seed = seed
                c.history.clear()
                c.book(gp, 0, Stop(1, tyre, added), 1, 0, service_time(tyre, added) + repairs, added, repairs)
                r = c.history[0]
                if r.error:
                    seen.add(mechanics.ERRORS.index(r.error))
                    self.assertGreater(r.trigger, 0)
                    self.assertLess(r.trigger, r.service - r.delay)
                    self.assertEqual(mechanics.Crew.read(c.record(), live=True), c)
            self.assertEqual(seen, eligible)

    def test_altered_roster_is_rejected(self):
        saved = mechanics.build(124).record()
        for key, value in (("name", "Front"), ("speed", True), ("errors", 1), ("fatigue", 101)):
            other = copy.deepcopy(saved)
            other["members"][2][key] = value
            with self.assertRaises(ValueError):
                mechanics.Crew.read(other)


class BoxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def race(self):
        return GrandPrix(self.practice, 3, 2013, weather="dry", reliability="off",
                         mechanics_setup=mechanics.trial().record())

    def setUp(self):
        self.gp = self.race()
        self.crew = self.gp.crews[0]
        for i in (0, 1):
            self.gp.pits.schedule(i, [Stop(1, 2, 0)])
            self.gp.race.timers[i].laps = 1
            self.gp.pits.crossing(i)
        self.first, self.second = self.crew.history

    def tick(self, age):
        self.gp.race.elapsed = ENTRY + age
        self.gp.pits.tick()
        return pit_states(self.gp, 0)[0]

    def test_end_to_end_hold_queues_the_second_car_and_counts_only_once(self):
        r = self.first
        self.assertEqual(r.error, "Rear wheel nut")
        self.assertEqual(self.second.wait, r.service)
        self.assertEqual(self.crew.members[2].name, r.mechanic)
        desk = SimpleNamespace(phase="live", gp=self.gp)
        self.assertTrue(mechanics.order(desk, "attack"))
        self.assertEqual(self.second.mode, "normal")
        self.tick(1)
        waiting = crew_board._readings(desk, self.crew, 1)[0]
        self.assertAlmostEqual(waiting.wait, r.service - r.delay)
        self.assertAlmostEqual(self.gp.pits.visits[1].remaining, waiting.wait - 1)
        self.assertIsNone(mechanics.correction(self.gp, 0))
        tyre = self.tick(r.trigger + 0.1).tyre
        self.assertIs(mechanics.correction(self.gp, 0), r)
        self.assertEqual(crew_board._readings(desk, self.crew, 1)[0].wait, r.service)
        self.assertAlmostEqual(self.tick(r.trigger + r.delay - 0.1).tyre, tyre)
        self.assertFalse(self.gp.pits.visits[0].fitted)
        self.assertEqual(self.gp.pits.visits[1].phase, "queue")
        self.tick(r.service + 0.1)
        self.assertTrue(self.gp.pits.visits[0].fitted)
        self.assertEqual(self.gp.pits.visits[1].phase, "service")
        self.assertIsNone(mechanics.correction(self.gp, 0))
        self.tick(r.service + 0.2)
        self.assertEqual(self.crew.members[2].errors, 1)
        self.assertEqual([m.stops for m in self.crew.members], [1, 1, 1, 1, 0, 1, 0, 0])

    def test_grid_has_one_independent_crew_per_team(self):
        for i in (2, 4):
            self.gp.pits._arrive(i, Stop(1, 2, 0))
            r = self.gp.crews[i // 2].history[0]
            self.assertEqual((r.car, r.wait), (i, 0))
        self.assertEqual(24, len({m.name for team in self.gp.crews for m in team.members}))

    def test_corrupted_checkpoint_rejected_before_mutation(self):
        self.tick(self.first.trigger + 0.1)
        saved = json.loads(json.dumps(snapshot(self.gp)))
        target = self.race()
        original = snapshot(target)
        for field, value in (("car", 3), ("service", 1), ("error", "Fuel coupling"), ("done", True)):
            change = copy.deepcopy(saved)
            change["crews"]["state"][0]["history"][0][field] = value
            with self.assertRaises(ValueError):
                restore(target, change)
            self.assertEqual(snapshot(target), original)
        restore(target, saved)
        self.assertEqual(snapshot(target), saved)
