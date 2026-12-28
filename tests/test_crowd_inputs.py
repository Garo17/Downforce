"""Exercise the actual stand placements, camera picks and race reactions."""

import unittest
from dataclasses import FrozenInstanceError
from math import pi
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from downforce.acoustics import Listener
from downforce.contact_data import Strike
from downforce.crowd_data import driving_crowd, track_crowd
from downforce.goldstone import scenery_mesh
from downforce.grand_prix import GrandPrix
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.race_save import snapshot
from downforce.track import Track
from downforce.vehicle import Car
from downforce.weekend import Weekend

FIXED = Listener("trackside", (0, 0, 6), 0)


class CrowdInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"
        cls.practice = Practice(Track(path))

    def setUp(self):
        gp = self.gp = GrandPrix(self.practice, 5, 1967, weather="rain")
        self.desk = SimpleNamespace(
            gp=gp,
            track=gp.track,
            focus=0,
            phase="live",
            rate=1,
            paused=False,
            menu=False,
            accum=0,
            overview=False,
            cam=SimpleNamespace(angle=0, overview=False, grandstands=[(-25, 0)]),
            render3d=SimpleNamespace(grandstands=((25, 0),)),
            classic=False,
            view_mode=1,
        )
        gp.countdown = 0
        for i, car in enumerate(gp.cars):
            car.x, car.y, car.heading = i * 300, 0, 0
            car.vx = 42

    def sample(self, listener=FIXED):
        return track_crowd(self.desk, self.gp, listener)

    def test_actual_stands_keep_their_coordinates_when_the_grid_moves(self):
        track = Track(self.gp.track.path)
        track.set_start(*track.route[115], reverse=True)
        seats = []
        scenery_mesh(track, grandstands=seats)
        self.assertEqual(len(seats), 7)
        self.desk.render3d.grandstands = seats
        x, y = self.gp.track.gates[0].center
        main = self.sample(Listener("trackside", (x, y, 5), -pi / 2))
        self.assertGreater(main.crowd, 0.78)
        self.assertLess(main.pan, -0.55)

    def test_fixed_mic_holds_pan_while_chase_moves_and_software_uses_its_own_seats(
        self,
    ):
        first = self.sample()
        self.assertGreater(first.pan, 0.6)
        self.desk.cam.angle = pi
        self.assertLess(self.sample(Listener()).pan, -0.6)
        self.gp.cars[0].x = 180
        self.assertEqual(first.pan, self.sample().pan)
        self.assertEqual(self.sample(Listener()).crowd, 0)
        self.desk.classic = True
        self.assertLess(self.sample().pan, -0.6)
        self.desk.cam.grandstands.clear()
        x, y = self.desk.track.gates[0].center
        self.assertGreater(self.sample(Listener("trackside", (x, y, 2))).crowd, 0.6)

    def test_pit_wall_reads_the_same_rain_and_ignores_muted_start(self):
        motor = Mock()
        self.gp.countdown = 1
        PitWall.update(self.desk, 0, motor, False)
        args = motor.update.call_args.kwargs
        self.assertEqual(args["crowd"].rain, args["rain"])
        self.assertGreater(args["crowd"].wind, 0)
        self.gp.countdown = 0
        PitWall.update(self.desk, 0, motor, True)
        PitWall.update(self.desk, 0, motor, False)
        self.assertFalse(motor.update.call_args.kwargs["crowd"].event)

    def test_start_and_winner_only_once_and_no_history_on_restore(self):
        self.gp.countdown = 7
        self.assertFalse(self.sample().event)
        self.gp.countdown = 0
        self.assertEqual(self.sample().event, "start")
        self.assertFalse(self.sample().event)
        self.gp.race.winner = 0
        self.assertEqual(self.sample().event, "finish")
        self.assertFalse(self.sample().event)
        del self.desk._crowd
        self.assertFalse(self.sample().event)

    def test_order_jitter_and_lapped_traffic_never_count_as_passes(self):
        race = self.gp.race
        self.gp.cars[1].x = 6

        def gap(distance):
            race.elapsed += 0.2
            race.distance[:2] = [10 + distance, 10]
            return self.sample().event

        for value in (5, 1, -1, 0.5, -0.1):
            self.assertFalse(gap(value))
        self.assertEqual(gap(-4), "pass")
        self.assertFalse(gap(4))
        self.assertFalse(gap(800))
        self.assertFalse(gap(-5))
        race.elapsed += 200
        self.assertFalse(gap(5))

    def test_rushing_pack_is_louder_and_excludes_queued_cars(self):
        solo = self.sample()
        self.gp.cars[1].x = 12
        both = self.sample()
        self.assertGreater(both.excitement, solo.excitement)
        self.assertEqual(both.event, "flyby")
        self.assertFalse(self.sample().event)
        self.gp.pits.visits[1] = object()
        self.assertEqual(self.sample().excitement, solo.excitement)
        self.gp.pits.visits[0] = object()
        self.assertEqual(self.sample().excitement, 0)

    def test_nearby_contact_is_a_reaction_without_consuming_the_strike(self):
        crash = Strike("wall", 12, 5, "front", "left")
        self.gp.cars[1].strikes = (crash,)
        self.assertFalse(self.sample().event)
        self.gp.cars[0].strikes = (crash,)
        self.assertEqual(self.sample().event, "crash")
        self.assertFalse(self.sample().event)
        self.assertEqual(self.gp.cars[0].strikes, (crash,))

    def test_timed_sessions_have_smaller_audiences(self):
        desk = self.desk
        weekend = desk.weekend = Weekend(desk)
        weekend.run = SimpleNamespace(
            cars=self.gp.cars,
            active=self.gp.race.active,
            pack=self.gp.pack,
            weather=self.gp.weather,
            human=None,
            elapsed=7,
        )
        race = self.sample().occupancy
        desk.phase = "timed"
        motor = Mock()
        levels = []
        for weekend.is_q in (False, True):
            weekend.run.qualifying = weekend.is_q
            PitWall.update(desk, 0, motor, False)
            levels.append(motor.update.call_args.kwargs["crowd"].occupancy)
        self.assertTrue(0 < levels[0] < levels[1] < race)

    def test_solo_and_duel_reuse_the_same_camera_and_progress_rules(self):
        view = self.desk
        view.car, view.rival, view.race = Car(0, 0, 0), None, None
        view.elapsed = 0.0
        view.car.vx = 35
        quiet = driving_crowd(view)
        view.countdown = 0
        view.race = SimpleNamespace(
            gap=4.0, elapsed=8, winner=None, timers=self.gp.race.timers[:2]
        )
        view.rival = Car(2, 1, 0)
        view.rival.vx = 41
        duel = driving_crowd(view)
        self.assertGreater(duel.occupancy, quiet.occupancy)
        self.assertGreater(duel.excitement, quiet.excitement)
        view.race.gap = -5
        self.assertEqual(driving_crowd(view).event, "pass")

    def test_readings_are_immutable_and_do_not_change_the_checkpoint(self):
        before = snapshot(self.gp)
        state = self.sample()
        self.assertEqual(ForkingPickler.loads(ForkingPickler.dumps(state)), state)
        with self.assertRaises(FrozenInstanceError):
            state.pan = 0
        self.assertEqual(before, snapshot(self.gp))
