"""Drivers respond to race events, retain form and resume a coaching call exactly."""
import json
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from downforce import psychology as psy
from downforce.championship import Season
from downforce.grand_prix import FIELD, GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.track import Track
from downforce.turbo_era import EraGrid
from tests.test_championship import race


def driver(i=0):
    return psy.Mind(FIELD[i].name, psy.Temperament.for_driver(FIELD[i]), *psy.PRESSURE_TEST[i])


class Personality(unittest.TestCase):
    def test_coaching_changes_real_decisions_and_expires(self):
        calm, press, focus, quiet, home, encourage = [driver() for _ in range(6)]
        for m, job in zip((calm, press, focus, quiet, home, encourage), ("calm", "press", "focus", "quiet", "home", "encourage"), strict=True):
            m.tell(job)
            for _ in range(32):
                m.advance(0.72, "Car closing")
        self.assertLess(calm.pressure, quiet.pressure)
        self.assertGreater(press.pressure, quiet.pressure)
        self.assertLess(focus.strain, quiet.strain)
        self.assertLess(home.pace_factor, quiet.pace_factor)
        self.assertGreater(press.style, home.style)
        self.assertGreater(encourage.confidence, quiet.confidence)
        for _ in range(58):
            press.advance(0.15, "Clear track")
        self.assertEqual((press.order, press.response, press.cooldown, press.remaining), ("quiet", "", 0, 0))

    def test_personality_changes_reaction_to_conflicting_advice(self):
        first, second = driver(1), driver(1)
        first.tell("calm")
        second.tell("focus")
        self.assertEqual((first.response, second.response), ("Reluctant", "Understood"))
        self.assertLess(first.morale, second.morale)
        self.assertNotEqual(driver().traits, first.traits)
        self.assertEqual(driver(1).traits, second.traits)

    def test_contact_is_debounced_then_recovery_depends_on_the_driver(self):
        a, b = driver(), driver(1)
        for m in (a, b):
            m.incident()
            self.assertEqual(m.mood, "Shaken")
            old = m.to_dict()
            m.incident()
            self.assertEqual(old, m.to_dict())
            for _ in range(45):
                m.advance(0.1, "Clear track")
            self.assertGreater(m.confidence, old["confidence"] - 0.01)
            m.lap(True, True)
            self.assertGreater(m.confidence, old["confidence"])
        self.assertGreater(a.shock, b.shock)

    def test_fatigue_amplifies_the_cost_of_pressure(self):
        m = driver()
        fresh = m.controls(18, 0.2, 0.6, 0.5, 0)
        tired = m.controls(18, 0.2, 0.6, 0.5, 1)
        self.assertLess(tired[1], fresh[1])
        self.assertLess(tired[3], fresh[3])
        self.assertGreater(abs(tired[2] - 0.5), abs(fresh[2] - 0.5))

    def test_title_stakes_only_for_contenders(self):
        season = Season(17)
        for n in range(11):
            order = (1, 0, 2, 3, 4, 5) if n % 2 else (0, 1, 2, 3, 4, 5)
            season.record(*race(season, order))
        rows = psy.for_round(season)
        self.assertEqual([row[-1] for row in rows], [1, 1, 0, 0, 0, 0])
        won = Season(19)
        for _ in range(11):
            won.record(*race(won))
        self.assertTrue(all(not row[-1] for row in psy.for_round(won)))

    def test_winter_carries_form_by_name_instead_of_car(self):
        prior = SimpleNamespace(season=Season(38), names=[e.name for e in FIELD])
        prior.season.driver_form = ((0.9, 0.8), (0.3, 0.2)) + ((0.6, 0.6),) * 4
        field = [FIELD[1], FIELD[0], SimpleNamespace(name="Rookie")]
        cold = psy.winter(prior, field)
        self.assertLess(cold[0][0], 0.6)
        self.assertGreater(cold[1][1], 0.6)
        self.assertEqual(cold[2], (0.6, 0.6))
        bad = prior.season.to_dict()
        bad["driver_form"][0][1] = False
        with self.assertRaises(ValueError):
            Season.from_dict(bad)


class PressureRacing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def create(self, setup=psy.PRESSURE_TEST):
        return GrandPrix(self.practice, 3, 1967, weather="dry", mind_setup=setup, era=EraGrid(1988, True))

    def test_resume_at_arbitrary_tick(self):
        gp = self.create()
        gp.cars[0].mind.tell("calm")
        gp.cars[1].mind.tell("focus")
        for _ in range(975):
            gp.step()
        twin = self.create()
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        restore(twin, data)
        self.assertEqual(snapshot(twin), data)
        self.assertTrue(all(m["cue"] != "Grid tension" for m in data["psychology"]))
        for _ in range(300):
            twin.step()
            gp.step()
        self.assertEqual(snapshot(twin), snapshot(gp))

    def test_bad_state_rejected_before_live_changes(self):
        gp = self.create()
        gp.cars[0].mind.tell("calm")
        saved = snapshot(gp)
        for k, value in (("pressure", float("nan")), ("morale", True), ("name", "Luca Bellini"),
                         ("order", "invalid"), ("cooldown", 6), ("remaining", -1), ("rival", 0)):
            data = deepcopy(saved)
            data["psychology"][0][k] = value
            with self.subTest(key=k), self.assertRaises(ValueError):
                restore(gp, data)
            self.assertEqual(saved, snapshot(gp))
        other = self.create((psy.FRESH,) * 6)
        with self.assertRaises(ValueError):
            restore(other, saved)

    def test_old_checkpoint_has_no_hidden_carryover(self):
        gp = self.create(None)
        old = snapshot(gp)
        old.pop("psychology")
        gp.cars[0].mind.incident()
        restore(gp, old)
        self.assertEqual(gp.cars[0].mind.mood, "Settled")

    def test_real_distances_and_pit_exclusion(self):
        gp = self.create(None)
        gp.race.elapsed = 20
        gp.race.distance[:] = [100, 94, 220, 280, 400, 700]
        mind = gp.cars[0].mind
        for _ in range(70):
            psy.sample(gp, 0, 1, False)
        self.assertEqual(mind.cue, "Teammate closing")
        stressed = mind.pressure
        gp.pits.visits[1] = object()
        for _ in range(70):
            psy.sample(gp, 0, 1, False)
        self.assertEqual(mind.cue, "Clear track")
        self.assertGreater(stressed, mind.pressure + 0.40)

    def test_failed_challenge_and_successful_pass(self):
        gp = self.create(None)
        gp.race.elapsed = 20
        gp.race.distance[:] = [100, 111, 220, 280, 400, 700]
        m = gp.cars[0].mind
        for _ in range(16):
            psy.sample(gp, 0, 2, False)
        old = m.frustration
        gp.race.distance[1] = 127
        psy.sample(gp, 0, 2, False)
        self.assertGreater(m.frustration, old)
        gp.race.distance[1] = 108
        for _ in range(10):
            psy.sample(gp, 0, 2, False)
        old = m.confidence
        gp.race.distance[1] = 94
        psy.sample(gp, 0, 2, False)
        self.assertGreater(m.confidence, old)

    def test_control_errors_defer_to_collision_avoidance(self):
        gp = self.create()
        a = gp.pack.drivers[0]
        car = gp.cars[0]
        car.mind.incident()
        def commands(risk):
            a.gas, a.brake, a.steer = 0, 0, 0
            a.command, a.ticks, a.risk = (0, 0.9, 0.2), 3, risk
            return a.controls(car)
        self.assertLess(commands(0)[1], commands(1)[1])
        self.assertAlmostEqual(commands(1)[1], 0.09)

