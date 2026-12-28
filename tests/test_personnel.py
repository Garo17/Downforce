"""Regression cases for the staff market, engineer influence and weekend decisions."""
import json
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pygame as pg

from downforce import engineer_board, personnel
from downforce.career import Career
from downforce.damage import Fault
from downforce.grand_prix import GrandPrix
from downforce.politics import History
from downforce.pressure import cold_psi
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from tests import test_weekend
from tests.test_career import finish, register

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


def reload(c):
    return Career._decode(json.dumps(c.to_dict()))


class PersonnelContracts(unittest.TestCase):
    def test_terms_protect_driver_budget_and_charge_retainer_once(self):
        c = Career(31)
        e = c.staff.candidates[0]
        got = c.staff_quote(0, e.uid, 3)
        self.assertEqual((got.cost, got.salary, got.issue), (e.salary, e.salary, ""))
        budget = c.available
        c.hire_engineer(0, e.uid, 3)
        self.assertEqual(c.available, budget - e.salary)
        c = reload(c)
        other = c.staff.candidates[0]
        self.assertEqual(c.staff_quote(0, other.uid, 1).cost, other.salary + 2 * e.salary)
        c.funds = c.reserved + other.salary
        before = c.to_dict()
        for uid, years in [(other.uid, 2), (True, 2), (e.uid, 1), (99, 1), (other.uid, 4)]:
            with self.assertRaises(ValueError):
                c.hire_engineer(0, uid, years)
            self.assertEqual(c.to_dict(), before)

    def test_locked_deal_survives_rival_interest_and_archives_separately(self):
        c = Career(142)
        e = c.staff.candidates[0]
        c.hire_engineer(0, e.uid, 3)
        register(c)
        with self.assertRaises(ValueError):
            c.hire_engineer(1, c.staff.shortlist[0], 1)
        finish(c)
        e.loyalty = 0
        c.advance()
        c = reload(c)
        self.assertEqual(c.staff.engineers[0].uid, e.uid)
        self.assertEqual(c.staff.engineers[0].years, 2)
        self.assertEqual(c.history[0].season.staff.engineers[0].years, 3)
        self.assertTrue(any(f"Annual salary   -£{e.salary}k" in row for row in c.journal))
        self.assertEqual(c.staff_quote(0, e.uid, 3).cost, c.staff_quote(0, e.uid, 3).salary - e.salary)

    def test_expired_engineer_can_renew_or_receive_an_in_house_replacement(self):
        c = Career(22)
        e = c.staff.candidates[0]
        c.hire_engineer(0, e.uid, 1)
        for i in (0, 1):
            c.sign(i, i, 40, 0, 2)
        c.register()
        finish(c)
        c.advance()
        c = reload(c)
        self.assertEqual(c.staff.engineers[0].years, 0)
        renewed = reload(c)
        offer = renewed.staff_quote(0, e.uid, 2)
        self.assertGreater(offer.cost, 0)
        self.assertEqual(offer.cost, offer.salary)
        renewed.hire_engineer(0, e.uid, 2)
        renewed.register()
        c.register()
        self.assertNotEqual(c.staff.engineers[0].uid, e.uid)
        self.assertEqual(c.staff.engineers[0].salary, 0)
        self.assertEqual(reload(renewed).staff.engineers[0].uid, e.uid)

    def test_engineer_follows_driver_to_rival_and_others_can_be_poached(self):
        c = Career(2)
        for i in (0, 1):
            c.sign(i, i, 30, 0, 1)
        c.register()
        finish(c)
        c.season.politics_setup = History(satisfaction=[0.11, 0.62]).record()
        a, b = c.staff.engineers
        a.bonds[0] = 94
        b.loyalty = 12
        c.advance()
        self.assertIn(c.market.seat(0), range(2, 6))
        self.assertTrue(any(a.name in row and "followed" in row for row in c.journal))
        self.assertTrue(any(b.name in row and "rival offer" in row for row in c.journal))
        self.assertEqual(set(c.staff.away), {a.uid, b.uid})
        self.assertFalse(set(c.staff.seats + c.staff.shortlist).intersection(c.staff.away))
        self.assertEqual(reload(c).staff.record(), c.staff.record())

    def test_pairing_follows_driver_and_skills_change_at_sign_off(self):
        c = Career(61)
        register(c)
        e = c.staff.engineers[0]
        e.bonds[0] = 82
        self.assertEqual(c.staff.chemistry[0], 0.82)
        c.swap_engineers()
        self.assertNotEqual(c.staff.chemistry[1], 0.82)
        c.swap_engineers()
        self.assertEqual(c.staff.chemistry[0], 0.82)
        before = deepcopy(e)
        policy = SimpleNamespace(verdict=["broken", "kept"], queued=[True, False], reply=["broken", "kept"])
        result = SimpleNamespace(order=[0, 1], finish=[1, 2])
        c.staff.finish(SimpleNamespace(politics=policy), result)
        self.assertGreater(e.experience, before.experience)
        self.assertLess(e.morale, before.morale)
        self.assertLess(e.loyalty, before.loyalty)
        self.assertLess(e.bonds[0], before.bonds[0])
        self.assertEqual(reload(c).staff.chemistry, c.staff.chemistry)

    def test_legacy_and_corrupt_staff(self):
        c = Career(1967)
        register(c)
        saved = c.to_dict()
        del saved["season"]["staff"]
        legacy = Career._decode(json.dumps(saved))
        self.assertEqual(legacy.funds, c.funds)
        self.assertEqual(legacy.staff.seats, [0, 1])
        for key, value in [("technical", True), ("loyalty", -1), ("years", 0), ("salary", 50),
                           ("bonds", [[1, 40], [1, 99]]), ("bonds", [[999, 12]])]:
            invalid = c.to_dict()
            invalid["season"]["staff"]["people"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                Career._decode(json.dumps(invalid))
        invalid = c.to_dict()
        invalid["season"]["staff"]["seats"] = [0, 0]
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(invalid))


class EngineeringWeekend(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def race(self, reverse=False):
        crew = personnel.demonstration()
        if reverse:
            crew.engineers.reverse()
            crew.chemistry.reverse()
        return GrandPrix(self.practice, 3, 1994, reliability="off", personnel_setup=crew.record())

    def test_exhibition_handles_mouse_swaps_pressure_and_race(self):
        a = self.app
        a.action("garage")
        original = a.gp_weather, a.gp_reliability, a.gp_laps
        self.click("engineers-weekend")
        d = a.desk
        self.assertEqual((d.menu, d.era.year), ("engineers", 1993))
        self.click("engineers-swap")
        self.assertEqual(d.personnel.engineers[0].uid, 1)
        other = deepcopy(d.plans[1])
        self.click("engineers-use-0")
        self.assertEqual(d.plans[1], other)
        target = d.plans[0][0].setup
        self.assertEqual(target, (18.5, 18.5, 17.0, 17.0))
        self.assertFalse(engineer_board.action(d, "engineers-use-0"))
        a.key(pg.K_ESCAPE)
        a.key(pg.K_r)
        self.assertTrue(a.practice.done.wait(60))
        a.update(0, {})
        self.assertEqual(d.gp.personnel, d.personnel)
        self.assertEqual(d.gp.stints[0].setup, target)
        d.gp.stints[0].fuel = 0.1
        a.key(pg.K_9)
        self.assertFalse(engineer_board.action(d, "engineers-swap"))
        self.click("engineers-use-0")
        self.assertEqual(d.gp.pace[:2], [0, 1])
        a.key(pg.K_ESCAPE)
        a.action("garage")
        self.assertEqual((a.gp_weather, a.gp_reliability, a.gp_laps), original)

    def test_pressure_trim_in_practice_is_separate_from_race_and_saves_notes(self):
        d = self.d
        d.personnel = personnel.demonstration()
        grid = deepcopy(d.plans)
        d.weekend.briefing(False)
        d.weekend.settings[0][1] = 2
        self.app.key(pg.K_9)
        self.click("engineers-use-0")
        self.assertEqual(d.weekend.settings[0][1], cold_psi(1))
        self.assertEqual(grid, d.plans)
        self.app.key(pg.K_ESCAPE)
        d.weekend.start()
        run = d.weekend.run
        run.stints[0].age = 1
        run.stints[0].pressure.psi[1] += 1.0
        self.assertEqual(engineer_board.debrief(run)[0], (18, 17, 17, 17))
        run.active.clear()
        d.weekend._classify()
        self.assertEqual(d.notes[0], (18, 17, 17, 17))
        self.assertIsNone(d.notes[1])
        d.entry_sheet()
        d._forecast("dry")
        self.assertEqual(engineer_board.advice(d, 0).value, d.notes[0])
        self.assertTrue(engineer_board.action(d, "engineers-use-0"))
        self.assertEqual(d.plans[0][0].setup, d.notes[0])
        d.notes_wet = True
        self.assertEqual(engineer_board.advice(d, 0).value, cold_psi(1))

    def test_fault_reading_is_independent_of_physical_diagnosis(self):
        pro = self.race()
        junior = self.race(True)
        for gp in (pro, junior):
            gp.health[0].fault = Fault("Engine", "Part", 1.0, 0.77)
        self.assertIn("engine", engineer_board._fault(pro, 0, True)[0])
        self.assertEqual(engineer_board._fault(junior, 0, False), ("", False))
        junior.health[0].fault.stress = 0.94
        d = SimpleNamespace(phase="live", gp=junior)
        self.assertIn("clutch", engineer_board.advice(d, 0).instruction)
        self.assertIsNone(junior.health[0].suspect)
        junior.health[0].fault.diagnosed = True
        self.assertIn("Engine", engineer_board.advice(d, 0).instruction)

    def test_confidence_pressure_and_willingness_without_changing_initial_state(self):
        a, b = self.race(), self.race(True)
        self.assertEqual(a.cars[0].mind.confidence, b.cars[0].mind.confidence)
        responses = []
        for n in range(50):
            for gp in (a, b):
                gp.relationships.trust[0] = n / 100
            responses.append(tuple(gp.relationships.willing(gp, 0, "yield") for gp in (a, b)))
        self.assertIn((True, False), responses)
        for _ in range(720):
            a.step()
            b.step()
        self.assertGreater(a.cars[0].mind.confidence, b.cars[0].mind.confidence)
        self.assertLess(a.cars[0].mind.pressure, b.cars[0].mind.pressure)

    def test_session_crew_restores_atomically(self):
        gp = self.race()
        for _ in range(320):
            gp.step()
        rows = snapshot(gp)
        dest = self.race()
        original = snapshot(dest)
        for key, value in [("chemistry", [False, 0.3]), ("chemistry", [0.4, 0.8]),
                           ("engineers", rows["personnel"]["engineers"][::-1])]:
            bad = deepcopy(rows)
            bad["personnel"][key] = value
            with self.assertRaises(ValueError):
                restore(dest, bad)
            self.assertEqual(snapshot(dest), original)
        restore(dest, json.loads(json.dumps(rows)))
        for _ in range(160):
            gp.step()
            dest.step()
        self.assertEqual(snapshot(gp), snapshot(dest))

    def test_career_notes_and_paired_weekend_lock(self):
        c = Career(72)
        c.hire_engineer(1, c.staff.shortlist[1], 2)
        register(c)
        d = open_round(c.season, ASSETS)
        d.notes[0] = (18, 18, 17.5, 16)
        c.season.checkpoint = checkpoint(d)
        with self.assertRaises(ValueError):
            c.swap_engineers()
        restored = reload(c)
        wall = open_round(restored.season, ASSETS)
        self.assertEqual(wall.notes, d.notes)
        self.assertEqual(wall.personnel, d.personnel)
        restored.season.checkpoint["personnel"]["engineers"].reverse()
        with self.assertRaises(ValueError):
            open_round(restored.season, ASSETS)

