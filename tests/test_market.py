"""Winter transfers, contract reserves and the driver records behind the race grid."""

import json
import unittest

from downforce.championship import Season
from downforce.market import Deal, Market
from tests.test_championship import race


def championship():
    s = Season(1967)
    while not s.complete:
        s.record(*race(s))
    return s


def reload_market(m):
    return Market.from_dict(json.loads(json.dumps(m.to_dict(), allow_nan=False)))


class MarketTests(unittest.TestCase):
    def test_seeded_drivers_and_initial_vacancies(self):
        a = Market(1967)
        self.assertEqual(a.to_dict(), Market(1967).to_dict())
        self.assertNotEqual(a.drivers, Market(1968).drivers)
        self.assertEqual(a.year, 1967)
        self.assertEqual(a.seats[:2], [None, None])
        self.assertEqual(len(a.active), 12)
        self.assertEqual(len({d.entry.short for d in a.active}), 12)
        self.assertEqual(sum(a.seat(d.id) is None for d in a.active), 8)
        for d in a.active:
            self.assertLessEqual(len(d.report), 43)
            self.assertLessEqual(len(d.name), 15)
            self.assertEqual(d.entry.name, d.name)
        self.assertEqual(a.reserve, 0)
        with self.assertRaises(ValueError):
            a.lock()
        with self.assertRaises(ValueError):
            _ = a.entries

    def test_counter_guarantees_and_renewal(self):
        m = Market(1967)
        before = m.to_dict()
        q = m.quote(0, 0, 10, 0, 2)
        self.assertFalse(q.accepted)
        self.assertGreater(q.counter, m.drivers[0].ask)
        self.assertLess(m.quote(0, 0, 10, 2, 2).counter, q.counter)
        with self.assertRaises(ValueError):
            m.sign(0, 0, 10, 0, 2)
        self.assertEqual(m.to_dict(), before)
        accepted = m.sign(0, 0, q.counter, 1, 2)
        self.assertTrue(accepted.accepted)
        self.assertEqual(accepted.reserve, q.counter + 12)
        self.assertEqual(accepted.reserve, m.reserve)
        self.assertEqual(accepted.fee, 0)
        self.assertFalse(m.quote(1, 0, 84, 3, 3).accepted)
        with self.assertRaises(ValueError):
            m.sign(0, 0, 84, 3, 1)
        self.assertFalse(m.quote(0, 0, q.counter - 1, 1, 2).accepted)
        self.assertEqual(m.sign(0, 0, 28, 2, 3).fee, 0)
        self.assertEqual(m.seats[0], Deal(0, 28, 2, 3))
        m.sign(1, 1, 20, 0, 1)
        m.lock()
        with self.assertRaises(ValueError):
            m.sign(0, 5, 62, 0, 1)
        with self.assertRaises(ValueError):
            m.lock()
        with self.assertRaises(ValueError):
            m.advance(Season(1967))
        m.advance(championship())
        self.assertEqual(m.year, 1968)
        self.assertEqual(m.seats[:2], [Deal(0, 28, 2, 2), None])
        self.assertEqual(m.reserve, 52)
        self.assertTrue(m.quote(0, 0, 28, 2, 2).accepted)
        self.assertEqual(m.drivers[0].last_seat, 0)
        self.assertEqual((m.drivers[0].wins, m.drivers[0].titles, m.drivers[0].points), (12, 1, 90))
        self.assertEqual((m.drivers[1].starts, m.drivers[1].poles), (12, 12))
        with self.assertRaises(ValueError):
            m.advance(championship())

    def test_transfer_replaces_incumbent_and_rival_fills_vacancy(self):
        m = Market(27)
        m.sign(0, 1, 30, 0, 2)
        m.sign(1, 0, 20, 0, 1)
        rival = m.seats[2]
        offer = (0, rival.driver, 69, 1, 3)
        q = m.quote(*offer)
        self.assertGreater(q.buyout, 0)
        self.assertEqual(q.severance, 30)
        self.assertEqual(q.fee, q.buyout + q.severance)
        self.assertEqual(q.reserve, 69 + 12 + 20)
        self.assertEqual(q, m.sign(*offer))
        self.assertEqual(m.seat(rival.driver), 0)
        self.assertIsNone(m.seat(1))
        self.assertIsNone(m.seats[2])
        other = reload_market(m)
        for market in (m, other):
            market.lock()
            self.assertEqual(market.entries[0], market.drivers[rival.driver].entry)
            self.assertEqual(len({deal.driver for deal in market.seats}), 6)
        self.assertEqual(m.to_dict(), other.to_dict())

    def test_rival_can_take_expired_champion_and_statistics_follow_driver(self):
        m = Market(1967)
        m.sign(0, 5, 70, 0, 1)
        m.sign(1, 0, 24, 0, 3)
        m.lock()
        m.advance(championship())
        new_seat = m.seat(5)
        self.assertIn(new_seat, range(2, 6))
        self.assertEqual(m.seat(0), 1)
        self.assertTrue(any("from #07" in line for line in m.news))
        replacement = next(d for d in m.active if d.ask == 20 and m.seat(d.id) is None)
        m.sign(0, replacement.id, 20, 0, 1)
        m.lock()
        m.advance(championship())
        first = m.drivers[5]
        self.assertEqual(first.last_seat, new_seat)
        self.assertEqual((first.starts, first.wins, first.titles), (24, 12, 1))
        self.assertEqual((replacement.starts, replacement.wins, replacement.titles), (12, 12, 1))

    def test_repeated_deals_and_two_cheap_seats_every_year(self):
        m = Market(867)
        for i in range(35):
            m.sign(0, i % 2, 20, 0, 1)
        self.assertEqual(len(m.news), 24)
        self.assertEqual(reload_market(m).to_dict(), m.to_dict())
        m = Market(44)
        for year in range(1967, 2000):
            self.assertEqual(m.year, year)
            self.assertEqual(m.seats[:2], [None, None])
            self.assertEqual(len(m.active), 12)
            available = [d.id for d in m.active if m.seat(d.id) is None and d.ask == 20]
            self.assertGreaterEqual(len(available), 2)
            for seat, did in enumerate(available[:2]):
                self.assertEqual(m.sign(seat, did, 20, 0, 1).fee, 0)
            self.assertEqual(m.reserve, 40)
            m.lock()
            self.assertEqual(len({d.name for d in m.entries}), 6)
            m.advance(championship())
            m = reload_market(m)
        self.assertTrue(m.finished)
        self.assertTrue(m.locked)
        self.assertEqual(sum(d.starts for d in m.drivers), 33 * 12 * 6)
        self.assertEqual(sum(d.titles for d in m.drivers), 33)
        self.assertTrue(any(d.retired for d in m.drivers))
        with self.assertRaises(ValueError):
            m.advance(championship())

    def test_veterans_can_renew_and_are_never_poached_mid_deal(self):
        m = Market(0)
        for year in range(1967, 2000):
            for seat in (0, 1):
                m.sign(seat, 4 + seat, 84, 3, 3)
            self.assertEqual(m.reserve, 240)
            m.lock()
            m.advance(championship())
            m = reload_market(m)
            self.assertEqual([d.driver for d in m.seats[:2]], [4, 5])
        self.assertGreater(m.drivers[4].age, 42)
        self.assertEqual(m.drivers[4].titles, 33)
        self.assertEqual(m.drivers[5].starts, 396)

    def test_reject_bad_terms_and_corrupt_snapshots(self):
        m = Market(4)
        for args in (
            (2, 0, 23, 1, 1),
            (0, -1, 22, 0, 1),
            (0, 1, 23, 4, 1),
            (0, 1, 23, 0, 0),
            (0, 1, True, 1, 2),
            (0, 1, 24.0, 1, 2),
        ):
            with self.assertRaises(ValueError):
                m.sign(*args)
        m.sign(0, 0, 20, 0, 1)
        m.sign(1, 1, 20, 0, 1)
        m.lock()
        for edit in (
            lambda raw: raw["seats"][1].update(driver=0),
            lambda raw: raw["seats"][0].update(driver=9999),
            lambda raw: raw["seats"][0].update(years=0),
            lambda raw: raw["seats"].__setitem__(1, None),
            lambda raw: raw["drivers"][0].update(_pace=float("nan")),
            lambda raw: raw["drivers"][1].update(retired=True),
            lambda raw: raw["drivers"][2].update(age=100),
            lambda raw: raw["drivers"][0].update(wins=400),
            lambda raw: raw.update(year=2005),
        ):
            raw = m.to_dict()
            edit(raw)
            with self.assertRaises(ValueError):
                Market.from_dict(raw)
