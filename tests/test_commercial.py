"""Cash, ownership and commercial contracts in the full GP1 championship."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.paddock import motors
from downforce.paddock.coachworks import BUYERS
from tests.campaign_fixture import ASSETS, campaign, result


class CommercialTests(unittest.TestCase):
    def reopened(self, c):
        other = Career._decode(json.dumps(c.to_dict(), allow_nan=False))
        self.assertEqual(c.world.record(), other.world.record())
        return other

    def test_mandatory_bills_bankruptcy_and_buyback(self):
        c = campaign()
        t = c.world.treasury
        with self.assertRaises(ValueError):
            t.draw(c, c.available + 1, "Optional")
        t.draw(c, c.available + 90, "Repairs", mandatory=True)
        self.assertEqual(c.funds, c.reserved)
        self.assertEqual(t.arrears, 90)
        result(c)
        self.assertEqual((t.founder, t.bankruptcies, t.arrears), (25, 1, 0))
        t.credit(c, 240, "Prize")
        for _ in range(7):
            t.trade(c, 1, False)
        self.assertEqual(t.equity_quote(1, False)[0], 5)
        t.trade(c, 1, False)
        self.assertEqual((t.founder, t.backer), (100, -1))
        self.reopened(c)

    def test_bank_investor_and_protection(self):
        for defend in (False, True):
            c = campaign()
            t = c.world.treasury
            start = c.funds
            t.bank(c, "borrow")
            t.bank(c, "repay")
            self.assertEqual(c.funds, start)
            for _ in range(3):
                t.bank(c, "borrow")
                t.trade(c, 2, True)
            with self.assertRaises(ValueError):
                t.bank(c, "borrow")
            if defend:
                t.bank(c, "defend")
            result(c)
            self.assertEqual(t.founder, 70 if defend else 40)
            self.reopened(c)

    def test_merger_licences_and_annual_costs(self):
        c = campaign(register=False, origin=1)
        t = c.world.treasury
        t.acquire(c, 0, True)
        self.assertEqual(t.companies[0].owner, c.teams[0])
        self.assertEqual(t.companies[0].shares, 60)
        self.assertEqual(t.bid(c, 0, True), 0)
        with self.assertRaises(ValueError):
            t.acquire(c, 0, True)
        c.register()
        for _ in range(12):
            result(c)
        self.assertGreater(t.payroll, 0)
        self.assertTrue(any("obligation missed" in s for s in c.journal))
        self.assertTrue(any("Freight" in s for s in c.journal))
        self.assertTrue(any("Travel" in s for s in c.journal))
        c.advance()
        self.assertEqual(t.prize, c.history[-1].prize)
        self.assertEqual(t.reserve, max(0, c.history[-1].balance-100))
        self.reopened(c)

    def test_founder_resources_and_home_costs(self):
        free, body, works = (campaign(origin=i) for i in range(3))
        self.assertLess(free.world.treasury.rate(free), works.world.treasury.rate(works))
        self.assertLess(body.world.chassis.kit_cost(body), free.world.chassis.kit_cost(free))
        self.assertLess(works.world.motors.price(works, "In-house", ""),
                        body.world.motors.price(body, "In-house", ""))
        self.assertLess(sum(free.world.treasury.travel(free, 0)), sum(free.world.treasury.travel(free, 3)))
        self.assertNotEqual(free.world.sponsors.quote(free, 1, 0, False, 0).retainer,
                            free.world.sponsors.quote(campaign(base=3), 1, 0, False, 0).retainer)

    def test_livery_exclusivity_promises_and_performance(self):
        c = campaign()
        w = c.world
        ads = w.sponsors
        offers = [ads.quote(c, i, 0, False, 0) for i in range(5)]
        self.assertEqual({d.condition for d in offers}, {"driver", "person", "entry", "supplier", "appearance"})
        deal = ads.quote(c, 0, 1, True, 2, True)
        self.assertEqual(deal.condition, "appearance")
        ads.sign(c, deal)
        with self.assertRaisesRegex(ValueError, "Exclusive"):
            ads.sign(c, ads.quote(c, 2, 0, False, 0))
        self.assertEqual(ads.panels(c)[1], "Sonitec")
        ads.sign(c, ads.quote(c, 1, 0, False, 0))
        start = ads.earnings
        ads.attend(c, 0)
        ads.attend(c, 0)
        c._bind()
        result(c, order=(0, 2, 1, 3, 4, 5))
        self.assertEqual(ads.earnings-start, 4)
        self.assertIn(0, ads.fulfilled)
        with self.assertRaises(ValueError):
            ads.sign(c, ads.quote(c, 3, 2, False, 0))
        for _ in range(11):
            result(c)
        self.assertGreater(ads.reputation["Sonitec"], 0)
        self.assertLess(ads.reputation["Turfmaster"], 0)
        self.assertTrue(any("Turfmaster breach" in j for j in c.journal))
        c.advance()
        self.assertFalse(ads.active)
        self.assertEqual(len(ads.contracts), 2)
        self.reopened(c)

    def test_engine_terms_and_external_supply(self):
        for mode in motors.MODES[1:]:
            c = campaign(register=False)
            m = c.world.motors
            key = m.suppliers(c)[0].key
            if mode == "Works":
                self.assertLess(m.price(c, mode, key, True), m.price(c, mode, key, False))
            price = m.price(c, mode, key, True)
            funds = c.funds
            m.install(c, mode, key, True)
            self.assertEqual(funds-c.funds, price)
            if mode == "Works":
                with self.assertRaisesRegex(ValueError, "Tail"):
                    c.world.sponsors.sign(c, c.world.sponsors.quote(c, 4, 2, False, 1))
            if mode == "In-house":
                m.tune(c)
                m.supply(c, 1)
                self.assertGreater(m.royalties, 0)
            with self.assertRaises(ValueError):
                m.install(c, "Buy", key)
            c.register()
            spec = c.season.race_options()["world_setup"]
            cars = [SimpleNamespace(rated_power=(440+i)*745.7, supplier_wear=1., base_supplier_wear=1.)
                    for i in range(6)]
            motors.fit(SimpleNamespace(cars=cars), spec)
            self.assertAlmostEqual(cars[0].rated_power, (440+spec["motor_hp"])*745.7)
            if mode == "In-house":
                self.assertEqual(cars[0].rated_power, cars[3].rated_power)
                self.assertEqual(cars[0].base_supplier_wear, cars[3].base_supplier_wear)
                self.assertNotEqual(cars[0].rated_power, cars[5].rated_power)
            result(c)
            if mode == "Lease":
                self.assertTrue(any("lease payment" in s for s in c.journal))
            self.reopened(c)

    def test_winning_car_serial_survives_sale_and_rebuild(self):
        with tempfile.TemporaryDirectory() as path:
            b = CareerBook(Path(path), ASSETS)
            c = b.career = campaign()
            result(c, order=(0, 1, 2, 3, 4, 5))
            shop = c.world.chassis
            frame = shop.frames[shop.starts[0][0]]
            self.assertIn("P1", frame.changes[-1])
            self.assertLess(frame.condition, 100)
            b.show("paddock")
            for cmd in ("group-1", "tab-5", "sell-car-0", "rebuild-client", "invite-client"):
                b.action("world:" + cmd)
            self.assertEqual(frame.condition, 100)
            self.assertEqual(frame.owner, BUYERS[0])
            self.assertIn("Rebuilt", frame.changes[-1])
            self.assertEqual(c.season.race_options()["world_setup"]["customer"][0], frame.power)
            with self.assertRaises(ValueError):
                shop.sell(c, 1, BUYERS[0])
            race = result(c)
            self.assertEqual(race.entry.kind, "Customer")
            self.assertEqual(shop.starts[0][0], shop.starts[1][5])
            self.assertNotEqual(shop.starts[0][0], shop.starts[1][0])
            self.assertEqual(c.season.register.teams[race.entry.owners[5]], BUYERS[0])
            other = self.reopened(c).world.chassis
            self.assertEqual(other.frames[other.starts[1][5]].serial, frame.serial)
