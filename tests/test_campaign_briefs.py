"""Winter briefs exercise the real drawing-office simulator and race installations."""

import json
import unittest
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce.career import Career
from downforce.damage import Health
from downforce.grand_prix import GrandPrix
from downforce.inspection import Bench, Inspection
from downforce.paddock import briefs, headquarters
from downforce.paddock.contracts import Clauses
from downforce.paddock.records import load
from downforce.paddock.sheet import Sheet
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.suspension import factory
from downforce.timed_runs import TimedRun
from tests.campaign_fixture import ASSETS, campaign, result


def _sign(c):
    for seat, driver in enumerate(c.world.invitation.candidates(c)[:2]):
        c.sign(seat, driver.id, max(30, driver.ask), 0, 1)
    c.register()


def _complete_winter(c):
    if c.winter:
        c.register()
    for _ in range(12):
        result(c)
    c.advance()


class CampaignBriefTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = campaign(register=False)
        office = c.world.briefs
        office.file(c, 0)
        brief = office.files[-1]
        for i in range(2):
            office.decide(c, brief, i, True)
        circuits = tuple(c.season.calendar.index(name) for name in ("Goldstone", "Mozarelli"))
        job = briefs.TrialJob(c, brief, ASSETS, circuits, 0)
        cls.conditions = []
        from downforce.wing_trials import Stint

        apply_stint = Stint.apply

        def record_conditions(stint, car):
            apply_stint(stint, car)
            cls.conditions.append((stint.fuel, stint.compound, stint.temp, car.MASS-car.dry_mass))

        with patch("downforce.wing_trials.Stint.apply", autospec=True, side_effect=record_conditions):
            for _ in range(32):
                if job.run_slice(30):
                    break
            else:
                raise AssertionError("The two-circuit comparison never completed.")
        cls.report = job.report

    def _measured_brief(self, c):
        office = c.world.briefs
        office.file(c, 0)
        brief = office.files[-1]
        for i in range(2):
            office.decide(c, brief, i, True)
        brief.tests.append(self.report)
        return office, brief

    def test_equal_fuel_softs_and_different_physics_on_two_circuits(self):
        self.assertEqual(len(self.conditions), 8)
        for conditions in self.conditions:
            self.assertEqual(conditions[:3], (4, 1, 85))
            self.assertAlmostEqual(conditions[3], 7.2)
        self.assertEqual([c.track for c in self.report.courses], ["Goldstone", "Mozarelli"])
        for course in self.report.courses:
            aero, suspension = course.observations
            with self.subTest(circuit=course.track):
                self.assertGreater(aero.drag, 0)
                self.assertLess(aero.timed.top, course.control.top)
                self.assertEqual(suspension.drag, 0)
                self.assertEqual(len(course.control.trace), 120)
                self.assertNotEqual(aero.timed.trace, suspension.timed.trace)
                self.assertNotEqual(course.control.lap, aero.timed.lap)
                self.assertNotEqual(course.control.lap, suspension.timed.lap)
                self.assertTrue(aero.driver and suspension.engineer)
        goldstone, mozarelli = self.report.courses
        self.assertLess(goldstone.observations[0].timed.lap, goldstone.observations[1].timed.lap)
        self.assertLess(mozarelli.observations[1].timed.lap, mozarelli.observations[0].timed.lap)
        self.assertEqual(load(briefs.Comparison, asdict(self.report)), self.report)

    def test_decisions_respect_budget_and_a_stale_test_never_posts_partial_times(self):
        c = campaign(register=False)
        office = c.world.briefs
        office.file(c, 1)
        brief = office.files[0]
        with self.assertRaisesRegex(ValueError, "already|this season"):
            office.file(c, 2)
        available = c.available
        c.funds -= available
        with self.assertRaisesRegex(ValueError, "Insufficient funds"):
            office.decide(c, brief, 0, True)
        self.assertEqual(brief.proposals[0].decision, briefs.PENDING)
        c.funds += available
        office.decide(c, brief, 0, True)
        office.decide(c, brief, 1, False)
        self.assertEqual(c.available, available-briefs.STUDY_COST)
        with self.assertRaisesRegex(ValueError, "different circuits"):
            briefs.TrialJob(c, brief, ASSETS, (0, 0), 0)
        with self.assertRaisesRegex(ValueError, "matched tests"):
            office.build(c, brief, 0)
        book = SimpleNamespace(career=c, assets=ASSETS, knobs={}, notice="", save=Mock())
        briefs.action(book, "brief-run", briefs.TABS[1])
        self.assertTrue(book.brief_job.current(c))
        briefs.action(book, "brief-cancel", briefs.TABS[1])
        self.assertIsNone(book.brief_job)
        self.assertFalse(brief.tests)
        briefs.action(book, "brief-run", briefs.TABS[1])
        c.season.checkpoint = {"attempt": 1}
        briefs.update(book)
        self.assertIsNone(book.brief_job)
        self.assertFalse(brief.tests)
        book.save.assert_not_called()

    def test_report_banks_atomically_and_remains_accessible_on_all_three_sheets(self):
        c = campaign(register=False)
        office, brief = self._measured_brief(c)
        report = brief.tests.pop()
        book = SimpleNamespace(career=c, assets=ASSETS, knobs={}, notice="", save=Mock())
        briefs.action(book, "brief-run", briefs.TABS[1])
        book.brief_job.report = report
        book.brief_job.run_slice = Mock(side_effect=(False, True))
        briefs.update(book)
        self.assertEqual(brief.tests, [])
        briefs.update(book)
        self.assertEqual(brief.tests, [report])
        self.assertIsNone(book.brief_job)
        book.save.assert_called_once_with()
        canvas = pg.Surface((1280, 768))
        pg.font.init()
        for page, expected in zip(briefs.TABS, (None, "brief-run", "brief-build-0"), strict=True):
            sheet = Sheet(canvas, (-1, -1), 1967)
            briefs.render(book, sheet, page)
            if expected:
                self.assertIn("world:"+expected, [item[0] for item in sheet.items])
        briefs.action(book, "brief-trace", briefs.TABS[1])
        briefs.render(book, Sheet(canvas, (-1, -1), 1967), briefs.TABS[1])
        self.assertEqual(office.files[0].tests[0], report)

    def test_winter_handover_and_single_article_first_start_with_a_spare(self):
        c = campaign(register=False)
        office, brief = self._measured_brief(c)
        funds = c.available
        office.build(c, brief, 0)
        self.assertEqual(brief.batch.delivery, 12)
        self.assertEqual(brief.batch.stock, 0)
        self.assertEqual(c.available, funds-brief.race_drawing.cost)
        with self.assertRaisesRegex(ValueError, "already been released"):
            office.build(c, brief, 1)
        with self.assertRaisesRegex(ValueError, "serviceable"):
            office.assign(c, brief, 0)
        _complete_winter(c)
        self.assertEqual(c.year, 1968)
        self.assertEqual(brief.batch.stock, 1)
        office.order_spare(c, brief)
        self.assertEqual(brief.batch.stock, 2)
        office.assign(c, brief, 1)
        for seat, driver in enumerate(c.world.invitation.candidates(c)[:2]):
            c.sign(seat, driver.id, max(30, driver.ask), 0, 1, clauses=Clauses(first=seat == 0))
        c.register()
        args = c.season.race_options()
        self.assertEqual(args["world_setup"]["engineering_brief"]["seat"], 1)
        c.season.checkpoint = {"attempt": 1}
        with self.assertRaisesRegex(ValueError, "signed off"):
            office.assign(c, brief, 0)
        c.season.checkpoint = None

        def wear(gp):
            gp.world_setup = args["world_setup"]
            gp.wings = c.aero.wings
            gp.health = [Health() for _ in range(6)]
            gp.health[1].damage["Rear"] = .8
            gp.race.timers[1].best = 35.1

        recorded = result(c, prepare=wear)
        agency = c.world.contracts
        claim, = agency.claims
        self.assertEqual((claim.reason, claim.round), ("Equipment priority", 1))
        self.assertEqual(agency.agreements[claim.agreement], agency.active(0))
        self.assertEqual(brief.batch.stock, 1)
        self.assertEqual(office.seat, 1)
        start = brief.batch.starts[0]
        self.assertTrue(start.lost)
        self.assertEqual((start.fastest, start.track, start.position), (35.1, recorded.track, 5))
        twin = Career._decode(json.dumps(c.to_dict()))
        self.assertEqual(twin.world.briefs, office)
        self.assertEqual(twin.season.race_options()["world_setup"]["engineering_brief"],
                         args["world_setup"]["engineering_brief"])
        result(c, prepare=wear)
        self.assertEqual(office.seat, -1)
        self.assertNotIn("engineering_brief", c.season.race_options()["world_setup"])
        self.assertEqual(agency.claims, [claim])
        for _ in range(10):
            result(c)
        c.advance()
        self.assertEqual(claim.state, "Settled")
        self.assertEqual(agency, Career._decode(json.dumps(c.to_dict())).world.contracts)
        raw = c.to_dict()
        raw["campaign"]["briefs"]["files"][0]["proposals"][0]["drawing"]["stage"] = True
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(raw))

    def test_office_and_inspection_match_allocations_and_the_registered_grid(self):
        c = campaign(register=False)
        office, brief = self._measured_brief(c)
        office.build(c, brief, 0)
        _complete_winter(c)
        c.world.federation.power = 1
        c.season.register.colours[0] = [142, 36, 84]
        office.assign(c, brief, 1)
        # The design can be inspected before the winter entry is filed.
        self.assertEqual(Inspection(c).works[1].article, brief.sheet(0))
        _sign(c)
        sheet = headquarters.OfficeSheet(pg.Surface((1280, 768)), (-1, -1), c.year)
        for seat in (1, 0, -1):
            with self.subTest(seat=seat):
                office.assign(c, brief, seat)
                c._bind()
                s = c.season
                race = GrandPrix(Practice(s.circuit(ASSETS)), 1, s.round_seed(), weather="dry",
                                 reliability="off", **s.race_options())
                saved = json.dumps(c.to_dict())
                page = Inspection(c)
                page.selection = 2
                poses = Bench(page).poses
                for i, build in enumerate(page.works):
                    car = race.cars[i]
                    self.assertEqual(build.wing, car.wing)
                    self.assertEqual(poses[i].wing, car.wing)
                    self.assertEqual(poses[i].pigment, car.pigment)
                    self.assertEqual(poses[i].sponsors, tuple(c.world.sponsors.panels(c)))
                    self.assertEqual(build.kg, round(car.dry_mass))
                    self.assertEqual(build.peak, round(car.rated_power / 745.7))
                    self.assertAlmostEqual(build.wear, car.wear_factor * car.base_supplier_wear)
                    self.assertEqual(build.article, brief.sheet(0) if i == seat else "")
                with patch.object(sheet, "write") as write, patch("downforce.paddock.headquarters.draw_car") as draw:
                    headquarters._chassis_view(sheet, c)
                self.assertEqual(draw.call_args.kwargs["wing"], race.cars[0].wing)
                labels = " ".join(call.args[0] for call in write.call_args_list)
                self.assertEqual(brief.sheet(0) in labels, seat >= 0)
                first, second = page.works
                self.assertIn(f"{first.peak} hp  /  {first.kg} kg", labels)
                with patch("downforce.inspection.text") as text:
                    page._sheet(sheet.dst)
                expected = str(first.kg) if seat < 0 else f"{first.kg} / {second.kg}"
                self.assertIn(expected + " kg", [call.args[1] for call in text.call_args_list])
                self.assertEqual(json.dumps(c.to_dict()), saved)

    def test_fitted_dampers_work_in_timing_and_continue_to_move_after_race_reload(self):
        c = campaign(register=False)
        office, brief = self._measured_brief(c)
        office.build(c, brief, 1)
        _complete_winter(c)
        office.assign(c, brief, 0)
        _sign(c)
        season = c.season
        practice = Practice(season.circuit(ASSETS))
        args = season.race_options()
        timed = TimedRun(practice, season.round_seed(), qualifying=True, **args)
        self.assertIsNone(timed.suspension)
        self.assertIsNotNone(timed.cars[0].suspension)
        self.assertEqual(timed.cars[1].suspension.setup, factory(timed.cars[1].floor))
        self.assertNotEqual(timed.cars[0].suspension.setup, timed.cars[1].suspension.setup)

        def grid():
            return GrandPrix(practice, 1, season.round_seed(), weather="dry", reliability="off", **args)

        race = grid()
        page = Inspection(c)
        self.assertEqual(page.suspension[0], race.cars[0].suspension.setup)
        self.assertEqual(page.works[0].kg, round(race.cars[0].dry_mass))
        self.assertEqual(page.works[0].article, brief.sheet(1))
        self.assertEqual(page.works[1].article, "")
        self.assertIsNone(c.suspension)
        self.assertEqual(race.cars[0].suspension.setup, timed.cars[0].suspension.setup)
        self.assertAlmostEqual(race.cars[0].dry_mass, race.cars[1].dry_mass + brief.race_drawing.mass)
        for _ in range(270):
            race.step()
        state = json.loads(json.dumps(snapshot(race), allow_nan=False))
        self.assertIsNotNone(state["suspension"][0])
        self.assertEqual(len(state["suspension"]), 6)
        self.assertEqual(state["suspension"][1], race.cars[1].suspension.to_dict())
        twin = grid()
        restore(twin, state)
        self.assertEqual(snapshot(twin), state)
        for _ in range(90):
            race.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(race))


if __name__ == "__main__":
    unittest.main()
