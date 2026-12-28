"""Exercise live classification, the crew signals and the spectator controls together."""

import os
import pickle
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide import CIRCUIT, cross_sections
from downforce.adelaide_event import Signals
from downforce.adelaide_gp import AdelaideGP
from downforce.adelaide_grid import GridRace, Pass
from downforce.classification import Classification
from downforce.draw import H, W, font
from downforce.pack import grid
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.wall_data import CALL_TIME, REACTION, VICTORY, priority
from downforce.wall_teams import WallTeams, _actions
from downforce.wall_view import _shot, anchor


class TeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.road, cls.normal, _ = cross_sections(cls.track)

    def test_timing_is_by_car_number_and_snapshots_survive_retirement(self):
        race = GridRace(self.track)
        before = Signals.sample(race, 360)
        self.assertEqual([r.number for r in before.wall], list(range(7, 33)))
        self.assertTrue(all(r.status == "GRID" for r in before.wall))
        self.assertEqual(before.wall[0].position, race.order.index(0) + 1)
        race.elapsed = 102
        race.timers[0].last = 88.1234
        race.timers[0].laps = 1
        race.passes.append(Pass(101, 0, 1, 3960))
        saved = Signals.sample(race, 0)
        self.assertEqual(saved.wall[0].screen[2:], (1, 88123, "PASS"))
        self.assertEqual(saved.wall[0].age, 1)
        race.retire(1, "Accident")
        pair = Signals.sample(race, 0).wall[:2]
        self.assertEqual((priority(pair).reason, pair[1].position), ("Accident", 0))
        self.assertEqual(len(Signals.sample(race, 0).boards), 25)
        race.elapsed += REACTION
        pair = Signals.sample(race, 0).wall[:2]
        self.assertIsNone(priority(pair))
        self.assertEqual([r.status for r in pair], ["RACE", "OUT"])
        self.assertEqual(saved, pickle.loads(pickle.dumps(saved)))
        self.assertEqual(saved.wall[1].status, "RACE")
        self.assertIsNone(before.wall[0].lap_ms)

    def test_flags_calls_and_victory_use_the_race_clock(self):
        race = GridRace(self.track)

        def first():
            return Signals.sample(race, 0).wall[0]

        race.director.phase = "red"
        self.assertEqual(first().status, "RED")
        race.director.phase = "safety"
        self.assertEqual(first().status, "SC")
        race.director.phase = "racing"
        race.director.restricted.add(0)
        self.assertEqual(first().status, "YEL")
        race.director.restricted.clear()
        race.wall_calls[0] = race.elapsed = 12
        self.assertTrue(first().drill)
        race.elapsed += CALL_TIME
        self.assertEqual(first().status, "RACE")
        race.winner = 0
        race.finish[0] = race.elapsed
        self.assertEqual(first().event, "win")
        race.elapsed += VICTORY
        self.assertIsNone(first().event)
        self.assertEqual(first().status, "WIN")

    def test_grand_prix_reads_real_visits_without_creating_a_drill(self):
        race = Classification(self.track, 3, grid(self.track))
        race.elapsed = 92
        race.retire(3)
        visits = [None, SimpleNamespace(arrived=91), None, None, None, None]
        rows = Signals.sample(race, 0, visits).wall
        self.assertEqual(len(rows), 6)
        self.assertEqual((rows[1].event, rows[1].age), ("box", 1))
        self.assertEqual(rows[3].status, "OUT")
        self.assertFalse(any(r.drill for r in rows))
        visits[1] = None
        self.assertEqual(Signals.sample(race, 0, visits).wall[1].status, "RACE")
        self.assertEqual(rows[1].status, "BOX")

    def test_crew_look_up_then_down_the_straight_for_their_car(self):
        race = GridRace(self.track)
        shot = Signals.sample(race, 0)
        base = anchor(7, 26, self.road, self.normal, self.terrain)

        def cues(distance, side):
            x, y = (base @ (distance, side, 0, 1))[:2]
            car = replace(shot.boards[0], x=x, y=y)
            return list(_actions(shot.wall[:2], {7: car}, base, 6))

        front, back = cues(55, 6), cues(-55, 6)
        self.assertGreater(front[1][2], 0)
        self.assertLess(back[1][2], 0)
        self.assertEqual(
            [i for i, c in enumerate(front) if c[0] == "approach"], [0, 1, 3]
        )
        self.assertFalse(any(c[0] == "approach" for c in cues(2, -5)))

    def test_station_roster_and_live_screens_can_be_rewound(self):
        def mesh(data, *, dynamic=False):
            return (Mock(), Mock(), Mock()) if dynamic else (Mock(), Mock())

        gpu = SimpleNamespace(_mesh=mesh)
        wall = WallTeams(gpu, 26, self.road, self.normal, self.terrain)
        self.assertEqual(sum(len(s.staff) for s in wall.kits[0]), 52)
        grid_frame = wall.frame(None, 0)
        self.assertEqual(grid_frame[1], Signals.sample(GridRace(self.track), 360).wall)
        station = wall.kits[0][0]
        screen = station.screens[0]
        matrix = Mock()
        row = grid_frame[1][0]
        screen.draw(matrix, row)
        screen.draw(matrix, replace(row, age=3.1))
        self.assertEqual(screen.mesh[2].write.call_count, 1)
        screen.draw(matrix, replace(row, status="RACE", lap_ms=91053))
        screen.draw(matrix, row)
        self.assertEqual(screen.mesh[2].write.call_count, 3)
        self.assertEqual(screen.previous, row.screen)
        six = WallTeams(gpu, 6, self.road, self.normal, self.terrain)
        self.assertFalse(six.frame(None, 0))
        first, second = six._prepare(0), six._prepare(1)
        self.assertEqual(len(first), 3)
        self.assertNotEqual(first[0].team.base, second[0].team.base)
        self.assertEqual(first[1].team.base, second[1].team.base)
        self.assertTrue(np.isfinite(wall.points).all())


class WallViewTests(unittest.TestCase):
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
        cls.run_gp = AdelaideGP(Track(CIRCUIT))
        cls.addClassCleanup(cls.run_gp.close)

    def setUp(self):
        self.run_gp.reset()
        self.run_gp.view_mode = 3
        self.run_gp.follow(0)

    def start(self):
        s = self.run_gp
        s.key(pg.K_SPACE)
        s.tick(3, 0, 0, 0)
        s.key(pg.K_F1)
        self.assertEqual(s.cam.wall_number, s.focus + 7)
        return s

    def test_controls_select_driver_and_leave_other_cameras_independent(self):
        s = self.run_gp
        s.key(pg.K_F1)
        self.assertIsNone(s.cam.wall_number)
        self.start()
        s.key(pg.K_t)
        s.key(pg.K_RIGHTBRACKET)
        self.assertTrue(s.cam.wall_timing)
        self.assertEqual(s.cam.wall_number, s.focus + 7)
        self.assertNotEqual(s.cam.wall_number, 7)
        s.key(pg.K_LEFT)
        self.assertEqual(s.cam.wall_number, 7)
        s.key(pg.K_F5)
        self.assertIsNone(s.cam.wall_number)
        self.assertTrue(s.cam.control_feed)
        for key in (pg.K_F6, pg.K_F1, pg.K_v, pg.K_F3):
            s.key(pg.K_F1)
            self.assertEqual(s.cam.wall_number, 7)
            self.assertFalse(s.cam.control_feed or s.cam.wall_timing)
            s.key(key)
            self.assertIsNone(s.cam.wall_number)

    def test_drill_is_one_per_team_with_no_advance_to_the_race(self):
        s = self.start()
        s.key(pg.K_t)
        s.key(pg.K_F2)
        self.assertFalse(s.cam.wall_timing)
        self.assertEqual(s.race.wall_calls, {0: 0})
        self.assertEqual((s.elapsed, s.race.ticks), (0, 0))
        s.key(pg.K_F1)
        s.follow(1)
        s.key(pg.K_F1)
        s.key(pg.K_F2)
        self.assertEqual(s.race.wall_calls, {0: 0})
        pair = Signals.sample(s.race, 0).wall[:2]
        self.assertEqual(_shot(pair, 1, 0, False)[0], "PIT CALL")
        pair = (replace(pair[0], age=4), pair[1])
        self.assertEqual(_shot(pair, 1, 4, False)[0], "PIT CREW")
        self.assertEqual(_shot(pair, 1, 4, True)[0], "LIVE TIMING")
        # The other car's overtake cannot cut a rehearsal short, but an
        # emergency does bring the camera back to the principal.
        for event, expected in (("PASS", "PIT CREW"), ("OUT", "PIT WALL")):
            rows = (pair[0], replace(pair[1], status=event, age=0.5))
            self.assertEqual(_shot(rows, 1, 4, False)[0], expected)
        s.reset()
        self.assertFalse(s.race.wall_calls)
        self.assertIsNone(s.cam.wall_number)

    def test_retirement_holds_desk_even_when_driver_focus_moves(self):
        s = self.run_gp
        s.key(pg.K_F7)
        s.follow(1)
        self.start()
        # Start the next decision interval before staging the drill trigger.
        s.tick(1 / 120, 0, 0, 0)
        s.race.progress[1] = 800
        s.tick(1 / 120, 0, 0, 0)
        self.assertIn(1, s.race.retired)
        self.assertNotEqual(s.focus, 1)
        self.assertEqual(s.cam.wall_number, 8)
        self.assertIsNone(s.cam.incident)
        s.key(pg.K_F2)
        self.assertFalse(s.race.wall_calls)
        s.key(pg.K_RIGHT)
        self.assertEqual(s.cam.wall_number, s.focus + 7)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_live_camera_microphone_and_cockpit_return(self):
        s = self.start()
        for key, stage, delay in (
            (None, "PIT WALL", 0.1),
            (pg.K_t, "LIVE TIMING", 0),
            (pg.K_F2, "PIT CREW", 4.5),
            (pg.K_RIGHTBRACKET, "PIT WALL", 5),
        ):
            if key is not None:
                s.key(key)
            s.tick(delay, 0, 0, 0)
            s.draw(self.screen, False)
            self.assertFalse(s.view_error, s.view_error)
            self.assertEqual(s.view.stage, stage)
            self.assertEqual(Listener.from_view(s).mode, "trackside")
            self.assertIn(s.cam.wall_number, [r.number for r in s.view.pair])
        s.key(pg.K_F1)
        s.draw(self.screen, False)
        self.assertEqual(s.view.mode, 3)
