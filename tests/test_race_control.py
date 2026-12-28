"""Live grid, track restrictions and the race officials' shared clock."""

import math
import os
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide import CIRCUIT
from downforce.adelaide_event import Signals
from downforce.adelaide_gp import AdelaideGP
from downforce.adelaide_grid import GridRace
from downforce.draw import H, W, font
from downforce.intervention import Dispatch
from downforce.race_control import LAP, POSTS, sectors
from downforce.track import Track
from downforce.wheel_loss import WheelLoss


class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def setUp(self):
        r = self.race = GridRace(self.track)
        self.d = r.director
        self.dispatch = Dispatch(self.track)
        self.run = SimpleNamespace(
            race=r, cars=r.cars, hazards=[], post=lambda *_: None
        )

    def report(self, seconds):
        self.race.elapsed = seconds
        self.race.ticks = round(seconds * 120)
        self.dispatch.grid_tick(self.run)

    def test_approach_wraparound_and_overlapping_warnings(self):
        self.assertEqual(sectors([(0, False)]), {3742: "yellow"})
        self.assertEqual(
            sectors([(758, True), (620, False)]), {566: "double", 758: "double"}
        )
        self.d.warnings = sectors([(12, True), (150, False)])
        flags = dict(self.d.sample().flags)
        self.assertEqual(
            flags, {3565: "double", 3742: "double", 133: "yellow", 313: "green"}
        )
        r = self.race
        first, second = r.order[:2]
        r.progress[first], r.progress[second] = 620, -18
        self.d.plan(r)
        self.assertIsNone(r.pilots[first].limit)
        self.assertLessEqual(r.pilots[second].limit, 16)
        self.d.warnings.clear()
        self.d.plan(r)
        self.assertFalse(self.d.restricted)
        self.assertTrue(all(p.limit is None for p in r.pilots))

    def test_ordinary_retirement_never_calls_the_optional_car(self):
        self.d.enabled = True
        self.race.retire(0, "Stranded")
        self.report(1)
        self.report(5)
        self.assertEqual(self.d.phase, "yellow")
        self.assertIsNone(self.d.car)
        self.assertFalse(self.d.sample().lights)

    def test_loose_wheel_restricts_its_sector_until_clear(self):
        r, d = self.race, self.d
        x, y = map(float, self.dispatch.road[160])
        car = r.cars[0]
        car.wheel_loss = WheelLoss("FL", 0, x, y, car.road_height, 0, 0, 0, 0, 0, False)
        self.report(1)
        self.assertEqual(d.phase, "yellow")
        self.assertEqual(d.warnings, {133: "yellow"})
        self.assertEqual(dict(Signals.sample(r, 0).neutral.flags)[133], "yellow")
        near, far = r.order[:2]
        r.progress[near], r.progress[far] = 155, 500
        d.plan(r)
        self.assertIn(near, d.restricted)
        self.assertNotIn(far, d.restricted)
        self.assertLessEqual(r.pilots[near].limit, 26)

        car.wheel_loss = replace(car.wheel_loss, x=-100, y=-100)
        self.report(1.2)
        self.assertEqual(d.phase, "green")
        self.assertEqual(dict(d.sample().flags)[133], "green")
        d.plan(r)
        self.assertIsNone(r.pilots[near].limit)

    def _isolate_black_flag_target(self):
        r = self.race
        for i in r.active:
            if i not in (0, 1):
                r.retire(i, "Stranded")
        self.dispatch.grid_out.update(r.retired)
        r.step()
        self.assertTrue(self.d.black_flag(r, 0))
        self.assertFalse(self.d.black_flag(r, 0))
        self.assertFalse(self.d.black_flag(r, 2))
        return r

    def test_black_flag_returns_one_car_to_the_pit_lane(self):
        r = self._isolate_black_flag_target()
        car = r.cars[0]
        station = -305
        car.x, car.y = r.road.points[station]
        dx, dy = r.road.tangent[station]
        car.heading = math.atan2(dy, dx)
        car.vx, car.vy = 23 * dx, 23 * dy
        r.indices[0] = r.progress[0] = r._marker[0] = r.distance + station
        travelled_in_lane = False
        for _ in range(1200):
            r.step()
            if 0 in r.pit_returns and r.pit_line.project(car)[1] > 10:
                travelled_in_lane = True
            if 0 in r.retired:
                break
        self.assertTrue(travelled_in_lane)
        self.assertEqual(r.pit_disqualifications, {0})
        self.assertEqual(r.reasons[0], "Disqualified")
        self.assertIsNone(r.finish[0])
        self.assertEqual(car.speed, 0)
        self.assertEqual(r.active, (1,))
        self.assertEqual(r.order[-1], 0)
        self.assertFalse(self.d.black_flags)
        self.dispatch.grid_tick(self.run)
        self.assertNotIn(0, [call.driver for call in self.dispatch.calls.values()])

    def _cross_under_black_flag(self, race):
        car = race.cars[0]
        line = race.pit_line
        car.x, car.y = line.x - 0.1 * line.dx, line.y - 0.1 * line.dy
        car.heading = math.atan2(line.dy, line.dx)
        car.vx, car.vy = 25 * line.dx, 25 * line.dy
        race.indices[0] = race.distance - 1
        timer = race.timers[0]
        timer.active, timer.next_gate = True, 0
        race.step()

    def test_black_flag_expires_after_three_ignored_crossings(self):
        race = self._isolate_black_flag_target()
        race.laps = 5
        for remaining in (2, 1):
            self._cross_under_black_flag(race)
            self.assertEqual(self.d.black_flags, {0: remaining})
        self._cross_under_black_flag(race)
        self.assertEqual(race.reasons[0], "Disqualified")
        self.assertFalse(race.pit_disqualifications)
        self.assertIsNone(race.finish[0])

    def test_black_flagged_car_cannot_take_the_chequered_flag(self):
        race = self._isolate_black_flag_target()
        race.laps = 1
        self._cross_under_black_flag(race)
        self.assertEqual(race.reasons[0], "Disqualified")
        self.assertIsNone(race.winner)
        self.assertFalse(race.finished)

    def test_race_control_flags_sustained_wrong_way_motion(self):
        race = self.race
        car = race.cars[0]
        road = race.road
        station = max(range(350, road.n - 400), key=lambda i: math.dist(road.points[i - 60], road.points[i]))
        car.x, car.y = road.points[station]
        dx, dy = road.tangent[station]
        race.indices[0] = race.progress[0] = race._marker[0] = station

        def reverse(dt, *_):
            car.vx, car.vy = -10 * dx, -10 * dy
            car.x += dt * car.vx
            car.y += dt * car.vy

        with patch.object(car, "step", side_effect=reverse):
            for _ in range(240):
                race.step()
            self.assertEqual(self.d.officiating.strikes[0], 1)
            self.assertNotIn(0, self.d.black_flags)
            for _ in range(360):
                race.step()
        self.assertIn(0, self.d.black_flags)
        self.assertEqual(self.d.last_offence[2].reason, "Sustained wrong-way driving")
        self.assertEqual(sum(self.d.officiating.strikes[1:]), 0)

    def test_third_checkpoint_miss_flags_only_the_offender(self):
        race = self.race
        car = race.cars[0]
        timer = race.timers[0]
        gate = self.track.gates[2]
        x, y = gate.center
        dx, dy = gate.forward

        def cross(*_):
            car.x, car.y = x + 0.2 * dx, y + 0.2 * dy

        with patch.object(car, "step", side_effect=cross):
            for attempt in range(1, 4):
                car.x, car.y = x - 0.2 * dx, y - 0.2 * dy
                timer.active, timer.invalid, timer.next_gate = True, False, 1
                race.step()
                self.assertEqual(self.d.officiating.strikes[0], attempt)
                self.assertEqual(0 in self.d.black_flags, attempt == 3)
            race.step()
        self.assertEqual(self.d.last_offence[2].reason, "Missed checkpoint")
        self.assertEqual(self.d.black_flags, {0: 3})

    def test_black_flag_at_the_line_preserves_all_three_pit_chances(self):
        race = self.race
        car = race.cars[0]
        timer = race.timers[0]
        gate = self.track.gates[0]
        x, y = gate.center
        dx, dy = gate.forward
        for _ in range(2):
            self.d.officiating.review(0, missed_checkpoint=True)
        timer.active, timer.next_gate = True, 1
        car.x, car.y = x - 0.2 * dx, y - 0.2 * dy

        def cross(*_):
            car.x, car.y = x + 0.2 * dx, y + 0.2 * dy

        with patch.object(car, "step", side_effect=cross):
            race.step()
        self.assertEqual(self.d.black_flags, {0: 3})

    def test_local_order_holds_until_clear_and_retirements_still_count(self):
        r = self.race
        a, b, c = r.order[:3]
        self.d.restricted.update((a, b))
        r.progress[b] = r.progress[a] + 5
        r._classify()
        self.assertEqual(r.order[:3], [a, b, c])
        self.assertFalse(r.passes)
        self.d._change("safety", r)
        r.retire(a, "Stranded")
        self.assertEqual(r.order[:2], [b, c])
        self.assertEqual(r.order[-1], a)
        self.assertFalse(r.passes)

    def test_serious_incident_and_optional_full_course_restriction(self):
        r, d = self.race, self.d
        r.retire(1, "Accident")
        self.report(1)
        self.report(5)
        self.assertEqual(d.phase, "double")
        saved = Signals.sample(r, 0)
        self.assertFalse(d.enabled)
        d.enabled = True
        self.report(6)
        self.assertEqual(d.phase, "safety")
        self.assertEqual(saved.neutral.phase, "double")
        self.assertEqual(set(dict(d.sample().flags)), {0, *POSTS})
        self.assertTrue(d.sample().lights)
        d.plan(r)
        r._traffic()
        self.assertEqual(set(r.active), d.restricted)
        self.assertFalse(r.duels)
        a, b = r.order[:2]
        r.progress[b] = r.progress[a] + 10
        r._classify()
        self.assertEqual(r.order[:2], [a, b])
        self.assertFalse(r.passes)

    def test_real_second_impact_red_flag_and_no_stranded_penalty(self):
        r, d = self.race, self.d
        i, j = r.order[:2]
        a, b = r.cars[i], r.cars[j]
        dx, dy = math.cos(a.heading), math.sin(a.heading)
        b.x, b.y, b.heading = a.x - 4 * dx, a.y - 4 * dy, a.heading
        b.vx, b.vy = 24 * dx, 24 * dy
        r.step()
        self.dispatch.grid_tick(self.run)
        self.assertEqual(r.retired, {i, j})
        self.assertEqual(d.phase, "red")
        self.assertEqual(Signals.sample(r, 0).lights, "red")
        self.assertEqual(set(dict(d.sample().flags).values()), {"red"})
        for _ in range(1300):
            r.step()
            self.dispatch.grid_tick(self.run)
        self.assertEqual(r.retired, {i, j})
        self.assertTrue(all(abs(r.cars[i].speed) < 0.25 for i in r.active))
        self.assertFalse(any(not call.retired for call in self.dispatch.calls.values()))
        end = max(j.end for j in self.dispatch.medical)
        self.report(end + 1)
        self.assertEqual(d.phase, "red")
        clear = max(j.end for j in self.dispatch.recoveries)
        self.report(clear + 1)
        self.assertEqual(d.phase, "restart")
        self.report(clear + 4.5)
        self.assertTrue(d.stopped)
        self.report(clear + 5.1)
        self.assertEqual(d.phase, "green")
        self.assertEqual(Signals.sample(r, 0).lights, "green")
        for _ in range(240):
            r.step()
            self.dispatch.grid_tick(self.run)
        self.assertTrue(all(r.cars[i].speed > 0 for i in r.active))
        self.assertEqual(r.retired, {i, j})

    def test_escort_waits_for_clear_lap_and_releases_at_line(self):
        d, r = self.d, self.race
        d.enabled = True
        d._change("safety", r)
        lead = r.order[0]
        r.progress[lead] = 1900
        d.advance(r)
        self.assertIsNone(d.car)
        r.progress[lead] = 3520
        d.advance(r)
        self.assertAlmostEqual(d.release, LAP + 40)
        self.assertGreater(d.car, 40)
        d.car = LAP - 619
        d.warnings = {758: "double"}
        d.advance(r)
        self.assertEqual(d.phase, "safety")
        d.car = 2 * LAP - 619
        d.warnings.clear()
        d.advance(r)
        self.assertEqual(d.phase, "in")
        self.assertFalse(d.sample().lights)
        d.car = 2 * LAP + 12
        r.progress[lead] = 3 * LAP - 1
        d.advance(r)
        self.assertEqual(d.phase, "in")
        r.progress[lead] += 2
        d.advance(r)
        self.assertEqual(d.phase, "green")
        self.assertFalse(d.queue)
        for _ in range(1000):
            d.advance(r)
        self.assertIsNone(d.car)


class ControlViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(
            patch.dict(
                os.environ,
                SDL_VIDEODRIVER="dummy",
                SDL_AUDIODRIVER="dummy",
                DOWNFORCE_SOFTWARE="0",
            )
        )
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.screen = pg.display.set_mode((W, H))
        cls.session = AdelaideGP(Track(CIRCUIT))
        cls.addClassCleanup(cls.session.close)

    def setUp(self):
        self.session.reset()
        self.session.follow(0)

    def test_drills_are_exclusive_and_restart_resets_options(self):
        s = self.session
        s.key(pg.K_F5)
        self.assertTrue(s.race.director.enabled)
        s.key(pg.K_F9)
        self.assertTrue(s.drill and s.blockage)
        s.key(pg.K_F7)
        self.assertTrue(s.drill and not s.blockage)
        s.key(pg.K_F9)
        s.key(pg.K_F9)
        self.assertFalse(s.drill or s.blockage)
        s.key(pg.K_r)
        self.assertFalse(s.race.director.enabled or s.cam.control_feed)

    def test_black_flag_shortcut_targets_the_selected_running_car(self):
        s = self.session
        with patch.object(pg.key, "get_mods", return_value=pg.KMOD_SHIFT):
            s.key(pg.K_b)
            self.assertFalse(s.race.director.black_flags)
            s.race.step()
            s.follow(2)
            s.key(pg.K_b)
            self.assertEqual(s.race.director.black_flags, {2: 3})
        s.key(pg.K_r)
        self.assertFalse(s.race.director.black_flags)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_officials_safety_car_and_cockpit_share_one_race(self):
        s = self.session
        s.key(pg.K_F5)
        s.key(pg.K_F7)
        s.key(pg.K_SPACE)
        s.draw(self.screen, False)
        s.tick(4, 0, 0, 0)
        s.key(pg.K_F5)
        s.draw(self.screen, False)
        self.assertFalse(s.view_error, s.view_error)
        self.assertEqual(s.view.stage, "RACE CONTROL")
        s.tick(28, 0, 0, 0)
        s.draw(self.screen, False)
        self.assertEqual(s.cam.incident, 1)
        self.assertEqual(s.race.director.phase, "safety")
        s.key(pg.K_F5)
        s.draw(self.screen, False)
        self.assertEqual(s.view.stage, "RACE CONTROL")
        s.tick(96, 0, 0, 0)
        s.draw(self.screen, False)
        self.assertFalse(s.view_error, s.view_error)
        self.assertEqual(s.view.stage, "SAFETY CAR")
        self.assertEqual(Listener.from_view(s).mode, "trackside")
        self.assertIsNone(s.cam.incident)
        s.key(pg.K_F5)
        s.draw(self.screen, False)
        self.assertEqual((s.focus, s.view.mode), (0, 3))
        self.assertTrue(s.race.director.enabled)
