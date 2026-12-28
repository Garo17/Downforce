"""Agent negotiations, racing obligations and winter transfers."""

import json
import tempfile
import unittest
from pathlib import Path

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.paddock.contracts import Clauses
from downforce.paddock.personnel import TABS
from tests.campaign_fixture import ASSETS, campaign, result
from tests.test_campaign_safety import cases
from tests.test_championship import race

WIN = (0, 1, 2, 3, 4, 5)
PROMISES = Clauses(12, 2, 3, True, 2)


def reload(c):
    return Career._decode(json.dumps(c.to_dict(), allow_nan=False))


def signed(terms=PROMISES, *, register=True):
    c = campaign(sign=False)
    for i in range(2):
        k = terms if not i else Clauses()
        q = c.driver_quote(i, i, 40, 1, 3, clauses=k)
        c.sign(i, i, q.counter, 1, 3, clauses=k)
    if register:
        c.register()
    return c


class ContractTests(unittest.TestCase):
    def test_offer_concessions_and_conflicting_commitments(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = CareerBook(Path(tmp), ASSETS)
            c = b.career = campaign(sign=False)
            b.show("market")
            b.action("candidate-0")
            self.assertEqual(TABS[b.tab], "Contract offer")
            price = c.driver_quote(0, 0, 20, 0, 3)
            for command in ("years-", "starts-", "tests+", "first+", "status+", "status+", "target+", "match"):
                b.action("world:deal-"+command)
            d = b.knobs["agent"]
            self.assertLess(d.salary, price.counter)
            b.action("world:deal-sign")
            self.assertEqual(TABS[b.tab], "Duty roster")
            contract = c.world.contracts.active(0)
            self.assertEqual(contract.terms, Clauses(12, 2, 3, True, 1))
            self.assertEqual(Career.load(b.path).world.contracts.active(0), contract)
            self.assertEqual(c.market.leader, 0)
            before = c.to_dict()
            for request in (Clauses(first=True), Clauses(status=1), Clauses(status=2)):
                with self.assertRaises(ValueError):
                    c.sign(1, 1, 60, 2, 2, clauses=request)
                self.assertEqual(c.to_dict(), before)
            c.sign(1, 1, 54, 1, 1, clauses=Clauses(status=3))
            c.market.leader = -1
            c.register()
            self.assertEqual([q.reason for q in c.world.contracts.claims], ["Team status", "Team status"])
            self.assertEqual(c.world.contracts, reload(c).world.contracts)

    def test_duty_is_one_round_and_qualifying_records_the_practice_laps(self):
        c = signed()
        agency = c.world.contracts
        reserve = agency.relief(c, 0)[0]
        agency.rotate(c, 0, reserve.id)
        c._bind()
        self.assertNotIn(reserve, c.world.invitation.candidates(c))
        with self.assertRaises(ValueError):
            agency.rotate(c, 1, reserve.id)
        c = reload(c)
        self.assertEqual(c.season.grid_options["world_setup"]["people"][0], reserve.id)
        result(c, WIN)
        self.assertEqual(c.season.grid_options["world_setup"]["people"][0], 0)
        self.assertEqual(c.due, sum(d.salary for d in c.market.seats[:2]) + c.factory.overhead)
        agency = c.world.contracts
        a = agency.active(0)
        from tests.campaign_fixture import heat

        heat(c, c.world.academy)
        gp, q = race(c.season, WIN, ())
        gp.track.path = Path(c.season.calendar[1]+".png")
        q.learned = [3, 0, 0, 0, 0, 0]
        c.record(gp, q)
        self.assertEqual((a.starts, a.laps), (1, 3))
        for _ in range(10):
            result(c, WIN)
        self.assertEqual([q.reason for q in agency.claims], ["Guaranteed starts"])
        claim = agency.claims[0]
        budget = c.funds
        agency.resolve(c, claim)
        self.assertEqual((claim.paid, c.funds), (4, budget-4))
        with self.assertRaises(ValueError):
            agency.resolve(c, claim)
        c.advance()
        self.assertEqual(a.award, 8)
        self.assertEqual(agency.active(0).terms, a.terms)
        self.assertEqual(agency, reload(c).world.contracts)

    def test_medical_relief_never_breaches_the_start_guarantee(self):
        c = signed(Clauses(starts=12))
        cases(c, {0: 3})
        for _ in range(11):
            result(c)
        a = c.world.contracts.active(0)
        self.assertGreater(a.excused, 0)
        self.assertEqual(a.starts+a.excused, 12)
        self.assertEqual(c.world.contracts.claims, [])

    def test_untested_driver_can_seek_compensation(self):
        c = signed()
        book = c.world.contracts
        for _ in range(12):
            result(c, WIN)
        self.assertEqual(book.claims[-1].reason, "Test laps")
        q = book.claims[-1]
        before = c.funds
        book.resolve(c, q, mediate=True)
        self.assertEqual(c.funds, before-3-q.paid)
        state = q.state
        self.assertIn(state, ("Mediated", "Awarded"))
        c.advance()
        self.assertEqual(book.claims[0].state, state)
        self.assertEqual(book, reload(c).world.contracts)

    def test_incoming_buyout_counteroffer_and_early_release(self):
        c = signed()
        for _ in range(12):
            result(c, WIN)
        c.advance()
        self.assertTrue(c.world.contracts.bids)
        for choice in ("accept", "counter", "reject"):
            other = reload(c)
            agency = other.world.contracts
            b = agency.bids[0]
            seat, dest = b.seat, b.destination
            fee, wallet = b.fee, other.funds
            old = other.market.seats[dest]
            agency.answer(other, b, choice)
            if choice == "accept":
                self.assertIsNone(other.market.seats[seat])
                self.assertEqual(other.market.seats[dest].driver, b.driver)
                self.assertEqual(other.funds, wallet+fee)
                self.assertIsNone(other.market.seat(old.driver))
                with self.assertRaisesRegex(ValueError, "binding"):
                    other.sign(seat, b.driver, 84, 3, 3)
                driver = other.world.invitation.candidates(other)[0]
                other.sign(seat, driver.id, driver.ask, 0, 1)
                other.register()
            elif choice == "counter":
                self.assertTrue(b.countered)
                self.assertTrue(b.state == "Withdrawn" or b.fee > fee)
                with self.assertRaises(ValueError):
                    agency.answer(other, b, choice)
            else:
                self.assertEqual(b.state, "Rejected")
            self.assertEqual(agency, reload(other).world.contracts)

    def test_tampered_guarantee_and_duplicate_duties_are_rejected(self):
        c = signed()
        raw = c.to_dict()
        raw["campaign"]["contracts"]["agreements"][0]["terms"]["starts"] = 13
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(raw))
        raw = c.to_dict()
        raw["campaign"]["contracts"]["substitutes"] = [3, 3]
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(raw))
