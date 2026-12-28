"""Spectator event timing and the per-seat GPU attention pass."""

import os
import sys
import unittest
from math import pi
from types import SimpleNamespace as NS

import numpy as np

from downforce.spectator_attention import Attention, Batch
from downforce.spectator_draw import _place_fans
from downforce.spectator_events import Moment, SpectatorEvents
from downforce.spectators import BEARERS, CARER, CHILD, LAP_CHILD, POSES
from downforce.storm import Conditions


def _car(number, x, y, *, speed=35, angle=0, z=0, vacant=False):
    return NS(
        number=number,
        x=x,
        y=y,
        z=z,
        heading=angle,
        speed=speed,
        vacant=vacant,
        impact=None,
    )


class SpectatorEventTests(unittest.TestCase):
    def setUp(self):
        self.cars = (_car(7, 10, 12), _car(8, 14, 16))
        self.events = SpectatorEvents()
        self.race = NS(
            cars=self.cars,
            finish=[None, None],
            elapsed=42,
            timers=[NS(invalid=False), NS(invalid=False)],
        )

    def test_nose_ahead_is_not_a_pass(self):
        for gap in (-4, -0.5, 1, -0.2, 2):
            self.race.gap = gap
            self.events.contest(self.race, (0, 1))
        self.assertFalse(self.events.recent)
        self.race.gap = 3
        self.events.contest(self.race, (0, 1))
        self.assertEqual(list(self.events.recent), [Moment("pass", 42, 12, 14, (7, 8))])

    def test_pits_lapping_invalid_laps_and_finish_clear_the_previous_lead(self):
        race = self.race
        for reason in ("pit", "lap", "invalid", "finish", "stopped"):
            race.distance = [100, 105]
            self.events.contest(race, (0, 1))
            race.distance[0] = 3100 if reason == "lap" else 108
            race.timers[0].invalid = reason == "invalid"
            race.finish[1] = 41 if reason == "finish" else None
            self.cars[1].speed = 0 if reason == "stopped" else 35
            self.events.contest(race, (0,) if reason == "pit" else (0, 1))
            race.distance[0] = 109
            race.timers[0].invalid = False
            race.finish[1] = None
            self.cars[1].speed = 35
            self.events.contest(race, (0, 1))
            self.assertFalse(self.events.recent, reason)
            self.events.contest(race, ())

    def test_capture_between_frames_and_freeze_for_a_photo(self):
        a, b = self.cars
        a.impact = NS(speed=2)
        self.events.impacts(40, self.cars, (0, 1))
        self.assertFalse(self.events.recent)
        a.impact = b.impact = NS(speed=10)
        self.events.impacts(41, self.cars, (0, 1))
        self.events.impacts(41.2, self.cars, (0, 1))
        a.impact = b.impact = None
        run = NS(
            race=self.race,
            spectator_events=self.events,
            pits=NS(visits=[None, object()]),
        )
        photo = Conditions.sample(run, 0)
        self.events.impacts(47, self.cars, ())
        self.assertFalse(self.events.recent)
        self.assertEqual(photo.crowd_events, (Moment("crash", 41, 10, 12),))
        self.assertEqual(photo.in_pits, (8,))


@unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
class AttentionTests(unittest.TestCase):
    def setUp(self):
        import moderngl as gl

        options = (
            {"backend": "egl"}
            if sys.platform.startswith("linux") and not os.getenv("DISPLAY")
            else {}
        )
        ctx = gl.create_standalone_context(require=330, **options)
        self.addCleanup(ctx.release)
        ctx.gc_mode = "auto"
        self.target = ctx.simple_framebuffer((1, 1))
        self.target.use()
        gpu = NS(ctx=ctx, gl=gl, _keep=lambda obj: obj)
        self.attention = Attention(gpu)
        # Same location isolates variations due to the person, not their seat.
        self.rows = np.zeros((128, 19), "f4")
        self.rows[:, 3:7] = (1, 1, 0, 1)
        self.rows[1::2, 6] = -1
        self.rows[:, 7] = np.random.default_rng(23).random(len(self.rows))
        self.rows[:, 13] = -1
        self.batch = Batch(gpu, self.attention, len(self.rows))

    def cues(self, now, cars=(), events=(), pits=()):
        self.attention.prepare(
            now, cars, Conditions(now, crowd_events=events, in_pits=pits)
        )
        b = self.batch
        b.rows.write(self.rows)
        b.solve.transform(b.cues, mode=b.gl.POINTS, vertices=len(self.rows))
        return np.frombuffer(b.cues.read(), "f4").reshape(-1, 13)

    def sample(self, *args, **kwargs):
        return self.cues(*args, **kwargs)[:, :6]

    def families(self):
        # Each group of four has a child on a lap, then one in a seat
        # with an adult immediately to the right.
        seats = self.rows[:, :16].copy()
        seats[:, 0] = np.tile((0, 0, 1.2, 1.95), 32)
        seats[:, 3] = np.tile((1, 0.57, 0.73, 1), 32)
        seats[:, 6] = np.tile((1, -1, 1, -1, -1, 1, -1, 1), 16)
        seats[:, 13] = np.tile((CARER, LAP_CHILD, CHILD, -1), 32)
        seats[:, 14] = np.tile((0, 1, 1, 0), 32)
        self.rows = _place_fans(seats)

    def test_only_children_point_at_nearby_moving_cars_and_follow_their_bearing(self):
        self.families()
        kids = np.isin(self.rows[:, 13], (CHILD, LAP_CHILD))
        near = _car(8, 14, 20)
        far = _car(8, 100, 80)
        times = np.arange(-1, 12, 0.1)
        frames = np.stack([self.cues(t, (near,)) for t in times])
        self.assertFalse(frames[:, ~kids, 8].any())
        reach = frames[:, kids, 8]
        self.assertTrue((reach > 0.9).any() and (reach < -0.9).any())
        self.assertLess((abs(reach) > 0.3).mean(axis=1).max(), 0.45)
        self.assertGreater((abs(reach) > 0.9).any(axis=0).sum(), 45)
        i = (abs(reach) > 0.7).sum(axis=1).argmax()
        t = times[i]
        active = abs(frames[i, :, 8]) > 0.7
        left = self.cues(t, (_car(8, -14, 20),))
        self.assertTrue((frames[i, active, 6] * self.rows[active, 6] < 0).all())
        self.assertTrue((left[active, 6] * self.rows[active, 6] > 0).all())
        for cars in (
            (),
            (far,),
            (_car(8, 0, -12),),
            (_car(8, 0, 12, speed=3),),
            (_car(8, 0, 15, vacant=True),),
        ):
            self.assertFalse(self.cues(t, cars)[:, 8].any())
        self.assertFalse(self.cues(t, (near,), pits=(8,))[:, 8].any())
        np.testing.assert_array_equal(self.cues(t, (near,)), frames[i])

    def test_glances_are_paired_with_varied_delayed_replies_and_survive_culling(self):
        self.families()
        children = np.flatnonzero(np.isin(self.rows[:, 13], (CHILD, LAP_CHILD)))
        adults = children + np.tile((-1, 1), 32)
        times = np.arange(0, 18, 0.05)
        frames = np.stack([self.cues(t) for t in times])
        asking = frames[:, children, 11] > 0.45
        answering = frames[:, adults, 11] > 0.45
        self.assertGreater((asking & answering).any(axis=0).sum(), 52)
        self.assertLess(asking.sum(axis=1).max(), 24)
        self.assertTrue((frames[:, children, 10][asking] > 0).all())
        self.assertTrue((frames[:, adults, 10][answering] < 0).all())
        # Measure fully observable starts, excluding exchanges in progress at t=0.
        starts = np.argwhere(asking[1:] & ~asking[:-1]) + (1, 0)
        delays = []
        for start, pair in starts:
            if start + 15 >= len(times):
                continue
            replies = np.flatnonzero(answering[start : start + 16, pair])
            self.assertTrue(len(replies))
            delays.append(replies[0])
        self.assertGreater(min(delays), 1)
        self.assertGreater(np.ptp(delays), 4)
        i = np.argmax((asking & answering).sum(axis=1))
        order = np.random.default_rng(5).permutation(len(self.rows))
        self.rows = self.rows[order]
        np.testing.assert_array_equal(self.cues(times[i]), frames[i, order])
        self.rows[:, 16:] = 0
        self.assertFalse(self.cues(times[i])[:, 11].any())

    def test_nearby_crash_interrupts_points_and_conversations(self):
        self.families()
        traffic = (_car(8, 5, 20),)
        ordinary = self.cues(4, traffic)
        self.assertTrue((abs(ordinary[:, 8]) > 0.5).any())
        self.assertTrue((ordinary[:, 11] > 0.5).any())
        incident = self.cues(4, traffic, (Moment("crash", 2.8, 0, 12),))
        self.assertFalse(incident[:, (8, 11)].any())
        self.assertTrue((incident[:, 5] > 0).all())
        np.testing.assert_array_equal(self.cues(4, traffic), ordinary)

    def neighbours(self):
        seats = self.rows[:, :16].copy()
        seats[:, 0] = np.tile((0, 0.74), 64)
        seats[:, 6] = np.tile((1, -1, -1, 1, 1, 1, -1, -1), 16)
        seats[:, 15] = np.tile((3, 5, POSES + 1, POSES + 7), 32)
        self.rows = _place_fans(seats)
        self.assertTrue((self.rows[:, 16] < 0).all())
        np.testing.assert_array_equal(self.rows[::2, 16], self.rows[1::2, 16])

    def test_neighbours_take_turns_and_reply_at_different_times(self):
        self.neighbours()
        times = np.arange(0, 35, 0.05)
        frames = np.stack([self.cues(t) for t in times])
        turn = frames[:, :, 11].reshape(len(times), -1, 2) > 0.5
        speech = frames[:, :, 12].reshape(turn.shape) > 0.15
        self.assertFalse(frames[:, :, 8].any())  # Chatting between cars.
        self.assertFalse(speech.all(axis=2).any())
        self.assertGreater(speech.any(axis=0).all(axis=1).sum(), 34)
        self.assertGreater(turn.all(axis=2).any(axis=0).sum(), 52)
        self.assertLess(turn.mean(axis=(1, 2)).max(), 0.4)
        # Face one another even when one or both meshes are mirrored.
        yaw = frames[:, :, 9] * self.rows[:, 6]
        across = yaw.reshape(turn.shape) * (-1, 1)
        self.assertTrue((across[turn] > 1.4).all())
        first = turn.any(axis=2)
        starts = np.argwhere(first[1:] & ~first[:-1]) + (1, 0)
        delays = []
        for i, pair in starts:
            if i + 18 >= len(times):
                continue
            both = turn[i : i + 18, pair].all(axis=1)
            self.assertTrue(both.any())
            delays.append(both.argmax())
        self.assertGreater(min(delays), 1)
        self.assertGreater(np.ptp(delays), 6)
        # A camera cut can split the two partners between draw calls.
        i = turn.all(axis=2).sum(axis=1).argmax()
        order = np.random.default_rng(19).permutation(len(self.rows))
        self.rows = self.rows[order]
        np.testing.assert_array_equal(self.cues(times[i]), frames[i, order])

    def test_one_adult_points_out_visible_traffic_until_interrupted(self):
        self.neighbours()
        near = (_car(9, 13, 17),)
        times = np.arange(1, 25, 0.1)
        frames = np.stack([self.cues(t, near) for t in times])
        reach = frames[:, :, 8]
        self.assertTrue((reach < -0.95).any() and (reach > 0.95).any())
        pointing = abs(reach) > 0.8
        self.assertFalse(pointing.reshape(len(times), -1, 2).all(axis=2).any())
        self.assertLess(pointing.mean(axis=1).max(), 0.15)
        self.assertGreater(pointing.any(axis=0).sum(), 30)
        i = pointing.sum(axis=1).argmax()
        t = times[i]
        active = pointing[i]
        other = self.cues(t, (_car(9, -13, 17),))
        self.assertTrue((frames[i, active, 6] * self.rows[active, 6] < 0).all())
        self.assertTrue((other[active, 6] * self.rows[active, 6] > 0).all())
        for car in (_car(9, 0, -15), _car(9, 0, 13, speed=2), _car(9, 0, 79)):
            self.assertFalse(self.cues(t, (car,))[:, 8].any())
        self.assertFalse(self.cues(t, near, pits=(9,))[:, 8].any())
        passed = self.cues(t, events=(Moment("pass", t - 2.6, -10, 20),))
        self.assertTrue((abs(passed[active, 8]) > 0.8).all())
        self.assertTrue((passed[active, 6] * self.rows[active, 6] > 0).all())
        for age, x, y in ((4, -10, 20), (2.6, 1, -10), (2.6, 1, 72)):
            old = self.cues(t, events=(Moment("pass", t - age, x, y),))
            self.assertFalse(old[:, 8].any())
        crash = self.cues(t, near, (Moment("crash", t - 1.2, 0, 12),))
        self.assertFalse(crash[:, (8, 11, 12)].any())
        np.testing.assert_array_equal(self.cues(t, near), frames[i])

    def test_follow_through_and_relax_even_for_mirrored_seats(self):
        self.rows[-2, 4] = -1  # facing away
        self.rows[-1, 13] = -2  # working in a garage
        left = self.sample(1, (_car(7, -14, 16),))
        right = self.sample(2, (_car(7, 14, 16),))
        self.assertTrue((left[:-2, 0] * self.rows[:-2, 6] > 0).all())
        self.assertTrue((right[:-2, 0] * self.rows[:-2, 6] < 0).all())
        self.assertGreater(np.ptp(abs(right[:-2, 0])), 0.1)
        self.assertFalse(left[-2].any())
        self.assertGreater(left[-1, 0] * self.rows[-1, 6], 0)
        self.assertLess(right[-1, 0] * self.rows[-1, 6], 0)
        self.assertFalse(self.sample(4, (_car(7, 175, 16),)).any())

    def test_garage_crew_follow_the_pack_without_cheering_and_brace_for_crashes(self):
        self.rows[:, 13] = -2
        cars = (_car(7, 0, 15), _car(8, 2, 18))
        passing = self.sample(4, cars, (Moment("pass", 3, 1, 15),))
        self.assertTrue((passing[:, 2] > 0.7).all())
        self.assertFalse(passing[:, 3:].any())
        crash = (Moment("crash", 4, 10, 12),)
        early = self.sample(4.45, events=crash)
        self.assertGreater((early[:, 5] > 0.1).sum(), 10)
        self.assertGreater((early[:, 5] == 0).sum(), 10)
        watching = self.sample(5, events=crash)
        self.assertTrue((watching[:, 3] > 0.7).all())
        self.assertFalse(watching[:, 4].any())
        self.assertFalse(self.sample(9, events=crash).any())

    def test_only_same_bay_mechanics_talk_and_point_between_incidents(self):
        seats = self.rows[:, :16].copy()
        seats[:, 13] = -2
        seats[:, 15] = POSES + 2
        seats[:, 0] = np.tile((0, 1.12, 5, 6), 32)
        seats[:, 10] = np.tile((11, 11, 11, 12), 32)
        self.rows = _place_fans(seats)
        paired = np.tile((True, True, False, False), 32)
        np.testing.assert_array_equal(self.rows[:, 16] < 0, paired)
        times = np.arange(1.3, 26, 0.1)
        cars = (_car(7, 7, 20),)
        cues = np.stack([self.cues(t, cars) for t in times])
        self.assertFalse(cues[:, ~paired, 8:].any())
        self.assertFalse(cues[:, :, 3:6].any())
        both = (cues[:, ::4, 11] > 0.8) & (cues[:, 1::4, 11] > 0.8)
        self.assertGreater(both.any(axis=0).sum(), 20)
        reach = abs(cues[:, :, 8]) > 0.9
        self.assertGreater(reach.any(axis=0).sum(), 12)
        t = times[reach.sum(axis=1).argmax()]
        interrupted = self.cues(t, cars, (Moment("crash", t - 1.1, 0, 13),))
        self.assertFalse(interrupted[:, (8, 11, 12)].any())

    def test_one_car_can_lift_nearby_flags_without_an_overtake(self):
        self.rows[::2, 13:16] = (0, 1.5, BEARERS[0])
        self.rows[2::4, 15] += POSES
        car = _car(7, 0, 14, speed=48)
        peak = self.sample(12, (car,))[:, 4]
        self.assertTrue((peak[::2] > 0.95).all())
        self.assertFalse(peak[1::2].any())
        def passing(age, direction):
            angle = 0 if direction > 0 else pi
            moving = _car(7, direction * 48 * age, 14, speed=48, angle=angle)
            return self.sample(12 + age, (moving,))[::2, 4]

        for direction in (1, -1):
            self.assertFalse(passing(-1, direction).any())
            self.assertGreater(np.ptp(passing(-0.4, direction)), 0.2)
            self.assertTrue((passing(0.35, direction) > 0.95).all())
            self.assertFalse(passing(1.8, direction).any())
        for other in (
            _car(7, 0, -12),
            _car(7, 0, 70),
            _car(7, 0, 14, speed=3),
            _car(7, 0, 14, vacant=True),
        ):
            self.assertFalse(self.sample(12, (other,))[:, 4].any())
        self.assertFalse(self.sample(12, (car,), pits=(7,))[:, 4].any())
        crash = Moment("crash", 11, 0, 14)
        self.assertFalse(self.sample(12, (car,), events=(crash,))[:, 4].any())
        np.testing.assert_array_equal(peak, self.sample(12, (car,))[:, 4])

    def test_battles_are_local_varied_and_independent_of_draw_order(self):
        car, other = _car(7, 1, 14), _car(8, -3, 17)
        battle = self.sample(5, (car, other))
        self.assertGreater((battle[:, 3] > 0.5).sum(), 35)
        self.assertGreater((battle[:, 3] == 0).sum(), 4)
        for decoy in (
            _car(8, -3, 17, angle=pi),
            _car(8, -3, 17, z=6),
            _car(8, -3, 17, speed=0),
            _car(8, -3, 17, vacant=True),
            _car(8, -3, 29),
        ):
            self.assertFalse(self.sample(6, (car, decoy))[:, 3].any())
        self.assertFalse(self.sample(6, (car, other), pits=(7, 8)).any())
        np.testing.assert_array_equal(battle, self.sample(5, (other, car)))

    def test_staggered_cheers_and_flinches_remain_local_and_subside(self):
        for kind, channel in (("pass", 4), ("crash", 5)):
            moment = Moment(kind, 3, 10, 20)
            self.assertFalse(self.sample(2, events=(moment,)).any())
            early = self.sample(3.36, events=(moment,))[:, channel]
            peak = self.sample(3.93, events=(moment,))[:, channel]
            self.assertGreater((early > 0.1).sum(), 2)
            self.assertGreater(((early == 0) & (peak > 0.5)).sum(), 10)
            self.assertGreater((peak < 0.35).sum(), 2)
            self.assertFalse(self.sample(8, events=(moment,)).any())
            self.assertFalse(self.sample(4, events=(Moment(kind, 3, 10, 200),)).any())
            self.assertFalse(self.sample(4, events=(Moment(kind, 3, 10, -20),)).any())

    def test_crash_interrupts_cheers_and_holds_attention_after_cars_leave(self):
        events = (Moment("pass", 3, 10, 20), Moment("crash", 3.1, 10, 20))
        result = self.sample(4.35, events=events)
        self.assertFalse(result[:, 4].any())
        self.assertTrue((result[:, 2] > 0.7).all())
        self.assertTrue((result[:, 0] * self.rows[:, 6] < 0).all())
        self.assertGreater((result[:, 5] > 0.6).sum(), 50)
