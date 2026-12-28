"""Aisle journeys, occupancy and clock consistency in the Adelaide stands."""

import unittest
from types import SimpleNamespace

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grandstands import plan
from downforce.adelaide_stand_mesh import draw_bank
from downforce.goldstone import _cell, _Mesh
from downforce.spectator_attendance import Attendance
from downforce.spectator_draw import Crowd, _place_fans
from downforce.storm import Conditions
from downforce.terrain import Terrain
from downforce.track import BARRIER, ROAD, Track


class AttendanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        mesh = _Mesh(spectators=[])
        for bank in plan(cls.track)[:4]:
            draw_bank(mesh, bank, cls.terrain)
        mesh.vertices(cls.terrain)
        cls.seats = _place_fans(np.array(mesh.spectators, dtype="f4"))

    def setUp(self):
        self.crowd = Attendance(self.seats.copy(), self.track, self.terrain)

    def test_sessions_and_staggered_entries_and_exits_keep_families_together(self):
        crowd = self.crowd
        self.assertGreater(len(crowd.ids), 40)
        self.assertEqual(len(crowd.ids), len(set(crowd.ids)))
        self.assertTrue((self.seats[crowd.ids, 13] == -1).all())
        self.assertTrue((self.seats[crowd.ids, 16] <= 0).all())
        groups = np.flatnonzero(crowd.links > 0)
        pairs = groups[np.argsort(crowd.links[groups])].reshape(-1, 2)
        fill = []
        for start in (9, 13, 15, 17):
            crowd.prepare(0, start, 8)
            fill.append(crowd.present.sum())
            for now in range(-10, 500, 21):
                crowd.prepare(now, start, 8)
                np.testing.assert_array_equal(
                    crowd.present[pairs[:, 0]], crowd.present[pairs[:, 1]]
                )
                active = set()
                for ticket, _, _ in crowd.moving:
                    self.assertFalse(crowd.present[ticket.seat])
                    aisle = ticket.path.bank.code, ticket.path.runs[2].x
                    self.assertNotIn(aisle, active)
                    active.add(aisle)
                left, right = crowd.peers.T
                np.testing.assert_array_equal(
                    crowd.seats[left, 16] != 0,
                    crowd.present[left] & crowd.present[right],
                )
        self.assertLess(fill[0], fill[1])
        self.assertLess(fill[1], fill[2])
        self.assertLess(fill[3], fill[2])
        self.assertGreater(len(set(np.round(crowd.duration, 1))), 20)

    def test_vacant_during_a_break_and_same_ticket_on_return_and_after_seeking(self):
        c = self.crowd
        t = c.tickets[0]
        begin = t.departure % t.period
        clock = Conditions(0, start_hour=15, sun_rate=1)
        view = SimpleNamespace(seats=c.seats, attendance=c)

        def sample(now):
            Crowd.prepare(view, now, clock)
            return view.walkers

        sample(begin - 0.1)
        self.assertTrue(c.present[t.seat])
        rows, cues = sample(begin + 1)
        self.assertFalse(c.present[t.seat])
        sample(begin + t.path.duration + 1)
        self.assertFalse(c.present[t.seat])
        self.assertNotIn(t.seat, [v.seat for v, _, _ in c.moving])
        returning, _ = sample(begin + t.absence + 1)
        same = returning[:, 7] == self.seats[t.seat, 7]
        self.assertEqual(same.sum(), 1)
        np.testing.assert_array_equal(
            returning[same][0, 8:12], self.seats[t.seat, 8:12]
        )
        sample(begin + t.absence + t.path.duration + 0.1)
        self.assertTrue(c.present[t.seat])
        other, pose = sample(begin + 1)
        np.testing.assert_array_equal(rows, other)
        np.testing.assert_array_equal(cues, pose)

    def test_route_continuity_seat_height_and_end_of_day(self):
        c = self.crowd
        for ticket in c.tickets:
            p = ticket.path
            seat = c.seats[ticket.seat]
            ground = np.array(
                [p.sample(t, False)[0][:2] for t in np.arange(0, p.ends[1], 0.5)]
            )
            self.assertFalse(np.isin(_cell(self.track, ground), (ROAD, BARRIER)).any())
            for leaving in (False, True):
                pose, cues = p.sample(0 if leaving else p.duration, leaving)
                np.testing.assert_allclose(
                    pose, (*seat[:2], seat[2] + 0.09 * seat[3], *seat[4:6]), atol=0.0003
                )
                self.assertAlmostEqual(cues[0], 0.0)
                for end in p.ends:
                    t = p.duration - end if leaving else end
                    left, right = [p.sample(t + dt, leaving)[0] for dt in (-1e-5, 1e-5)]
                    np.testing.assert_allclose(left, right, atol=0.0001)
            first, last = ticket.hours(9, 8)
            for now in (first - 1, last + 1):
                c.prepare(now, 9, 8)
                self.assertFalse(c.present[ticket.seat])
                self.assertNotIn(ticket.seat, [v.seat for v, _, _ in c.moving])

    def test_simulated_day_rate_is_captured_for_historical_frames(self):
        climate = SimpleNamespace(
            start_hour=13, rate=6, sun=(0.1, 0.3, 1), brightness=0.96, wind=(0.2, 0.3)
        )
        run = SimpleNamespace(climate=climate, elapsed=15)
        snap = Conditions.sample(run, 0)
        climate.start_hour = 17
        self.assertEqual((snap.start_hour, snap.sun_rate), (13, 6))
