"""The first workable design, copying, installed hardware and rule changes."""

import json
import tempfile
import unittest
from pathlib import Path

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.grand_prix import GrandPrix
from downforce.paddock.coachworks import BUYERS
from downforce.paddock.entries import Invitation
from downforce.paddock.innovation import CHANNELS, faculty
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from tests.campaign_fixture import ASSETS, campaign, result

WIN = (0, 1, 2, 3, 4, 5)


def reload(c):
    return Career._decode(json.dumps(c.to_dict(), allow_nan=False))


def winter(c):
    while not c.season.complete:
        result(c)
    c.advance()


def register(c):
    for i in range(2):
        if not c.market.seats[i]:
            p = c.world.invitation.candidates(c)[0]
            c.sign(i, p.id, p.ask, 0, 1)
    c.register()


def develop(c):
    book = c.world.innovation
    lab = book.labs[0]
    book.set_brief(c, 0, 2)
    book.start(c, 0, lab.drafts[0])
    for _ in range(4):
        book.expedite(c)
    result(c)
    return lab.roster[0]


class DevelopmentTests(unittest.TestCase):
    def test_works_progress_spending_and_live_car(self):
        c = campaign()
        book = c.world.innovation
        lab = book.labs[0]
        index = develop(c)
        item = book.patents[index]
        self.assertEqual(book.costs, 28 + 4 * 6)
        self.assertTrue(item.first)
        self.assertNotEqual(item.actual, book.concept(item.part))
        self.assertEqual(lab.testing, c.world.federation.permits(c))
        s = c.season
        p = Practice(s.circuit(ASSETS))

        def build():
            return GrandPrix(p, s.laps, s.round_seed(), **s.race_options())

        stock = build()
        book.install(c, index)
        c._bind()
        tuned = build()
        for i in (0, 1):
            a, b = stock.cars[i], tuned.cars[i]
            self.assertAlmostEqual((b.rated_power-a.rated_power)/745.7, item.actual.hp)
            self.assertAlmostEqual(b.dry_mass-a.dry_mass, item.actual.kg)
            self.assertAlmostEqual(b.wear_factor/a.wear_factor, 1+item.actual.wear/100)
            self.assertAlmostEqual(b.corner_factor**2, b.chassis_grip)
        self.assertEqual(tuned.cars[2].rated_power, stock.cars[2].rated_power)
        self.assertEqual(book.costs, 64)
        saved = json.loads(json.dumps(snapshot(tuned)))
        with self.assertRaises(ValueError):
            restore(stock, saved)
        restore(build(), saved)
        result(c, WIN)
        self.assertEqual((item.starts, item.wins), (2, 1))
        self.assertEqual(reload(c).world.innovation, book)
        book.install(c, -1)
        self.assertEqual(lab.fitted, -1)

    def test_all_transfer_routes_and_recruitment_are_real(self):
        source = campaign()
        winter(source)
        raw = json.dumps(source.to_dict())
        speeds = []
        for route, label in enumerate(CHANNELS):
            with self.subTest(source=label):
                c = Career._decode(raw)
                book = c.world.innovation
                item = book.patents[book.public(c, 1)[0]]
                incoming = c.season.technical[1].designer
                old = faculty(c, 0)
                spare = c.available
                book.start(c, 0, item.part, route, 1)
                q = book.labs[0].job
                self.assertEqual(q.source, label)
                self.assertEqual(q.supplier, c.teams[1])
                self.assertEqual(c.available, spare-q.cost)
                self.assertEqual(book.operations[-1].route, route)
                speeds.append(q.progress)
                if route == 1:
                    self.assertNotEqual(faculty(c, 0), old)
                    self.assertEqual(c.technical.designer, incoming)
                    self.assertEqual(len({o.designer.name for o in c.season.technical}), 3)
                    self.assertEqual(reload(c).technical.designer, incoming)
                if route == 5:
                    self.assertTrue(book.operations[-1].exposed)
                    court = c.world.tribunal
                    case = court.cases[-1]
                    self.assertEqual(case.device, q.part)
                    register(c)
                    result(c, WIN)
                    court.hear(c, case)
                    self.assertIn(case.ruling, ("Fine", "Title exclusion"))
                    self.assertGreaterEqual(case.amount, 25)
                self.assertEqual(reload(c).world.innovation, book)
        self.assertGreater(speeds[5], speeds[4])
        self.assertGreater(speeds[1], speeds[0])

    def test_spread_ban_and_sale_follow_real_deployments(self):
        c = campaign()
        w = c.world
        book = w.innovation
        index = develop(c)
        book.install(c, index)
        c._bind()
        result(c, WIN)
        w.chassis.sell(c, 0, BUYERS[0])
        candidate = w.invitation.candidates(c)[0]
        w.invitation = Invitation("Customer", candidate.id, privateer=BUYERS[0])
        c._bind()
        self.assertEqual(w.specification(c)["invention_ids"][5], index)
        for _ in range(10):
            result(c, WIN)
        item = book.patents[index]
        self.assertTrue(any(o.seller == c.teams[0] and o.part == item.part for o in book.operations))
        p = next(p for p in w.federation.active(c) if p.device == item.part)
        w.federation.cast(c, p, 1)
        for i in range(1, len(c.season.register.teams)):
            w.federation.lobby(c, p, i)
        c.advance()
        self.assertTrue(p.carried)
        self.assertIn(item.part, w.federation.disabled)
        with self.assertRaisesRegex(ValueError, "Banned"):
            book.install(c, index)
        register(c)
        w.invitation = Invitation("Customer", w.invitation.candidates(c)[0].id, privateer=BUYERS[0])
        c._bind()
        self.assertEqual(w.specification(c)["invention_ids"][5], -1)
        self.assertEqual(reload(c).world.innovation, book)

    def test_the_first_wing_can_be_delayed_indefinitely(self):
        reluctant = campaign(seed=92918)
        ambitious = campaign(seed=311)
        for c in (reluctant, ambitious):
            winter(c)
            register(c)
            winter(c)
            register(c)
            winter(c)
        self.assertIsNone(reluctant.aero.first)
        self.assertTrue(all(not w.fitted for w in reluctant.aero.wings))
        self.assertEqual(ambitious.aero.first[0], 1968)
        self.assertEqual(reload(ambitious).aero.first, ambitious.aero.first)
        self.assertGreater(len(reluctant.world.innovation.concepts), len(reluctant.world.config.technology))
        self.assertTrue(any(p.first and p.starts == 0 for p in reluctant.world.innovation.patents))

    def test_paddock_pages_and_locks(self):
        with tempfile.TemporaryDirectory() as root:
            b = CareerBook(Path(root), ASSETS)
            c = b.career = campaign()
            b.show("paddock")
            for cmd in ("group-2", "tab-3", "idea-focus-2", "idea-fund-2", "idea-reject", "idea-approve"):
                b.action("world:"+cmd)
            lab = c.world.innovation.labs[0]
            self.assertEqual(len(lab.discarded), 1)
            self.assertEqual(lab.funding, 2)
            self.assertTrue(lab.job)
            self.assertNotIn(lab.job.part, lab.discarded)
            self.assertEqual(Career.load(b.path).world.innovation, c.world.innovation)
            c.season.checkpoint = {"round": 1}
            with self.assertRaises(ValueError):
                c.world.innovation.expedite(c)
            c.season.checkpoint = None
            raw = c.to_dict()
            raw["campaign"]["innovation"]["labs"][0]["fitted"] = 0
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))
