"""Run the Adelaide V10 through the real timer and desktop controls."""

import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import ENGINE, AttackDriver, Car1989, Driver1989
from downforce.adelaide_driver import AdelaideDriver, supports
from downforce.app import App
from downforce.audio_stream import _Reading
from downforce.car_mesh import body_mesh
from downforce.draw import H, W, font
from downforce.drive import AdelaideSession
from downforce.drivetrain_audio import Transmission
from downforce.engine_specs import ENGINES, rpm_for
from downforce.neural import DT, Road
from downforce.track import Track
from downforce.vehicle import Car
from downforce.wheel_data import Condition
from tools.train_adelaide import SEED, scores, trial


class AdelaideDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def test_car_uses_all_gears_and_learns_faster_clean_laps(self):
        stock = trial(None, pace=1.09)
        untrained = trial(SEED)
        trained = trial(None, laps=3)
        for result in (stock, untrained, trained):
            self.assertTrue(result["clean"], result)
        self.assertLess(max(trained["laps"][1:]), untrained["laps"][1] - 4)
        self.assertLess(max(trained["laps"][1:]), stock["laps"][1] - 15)
        self.assertGreater(trained["kmh"], 250)
        self.assertGreater(trained["rpm"], 14500)

    def test_1989_six_speed_stint(self):
        self.assertEqual(ENGINE.cylinders, 10)
        self.assertEqual(ENGINE.litres, 3.5)
        self.assertIsNone(ENGINE.turbo)
        self.assertNotIn(6, Car.REDLINE_SPEED)
        self.assertNotEqual(Driver1989.model, AdelaideDriver.model)
        self.assertGreater(Car1989.POWER, Car.POWER)
        self.assertTrue(Car1989.wing.fitted)
        body = body_mesh(7, 0, Car1989.wing)
        self.assertTrue(np.isfinite(body).all())
        self.assertNotEqual(body.shape, body_mesh(7, 0, Car.wing).shape)
        result = trial(None, laps=3, vintage=True)
        self.assertTrue(result["clean"], result)
        self.assertLess(max(result["laps"][1:]), 91)
        self.assertGreater(result["kmh"], 275)
        self.assertLessEqual(result["rpm"], ENGINE.redline)

    def test_sixth_gear_sound_preserves_frozen_ratio(self):
        car = Car1989(*self.track.spawn)
        car.gear = 6
        car.vx = 80
        car.vy = car.heading = 0
        car.rpm = car.REDLINE_RPM * car.speed / car.REDLINE_SPEED[6]
        frame = _Reading.capture(car)

        def audio(source):
            return Transmission(7).render(source, 1, (), Condition(), 1, 735, 44100)

        live = audio(car)
        self.assertTrue(np.any(live[0]))
        np.testing.assert_array_equal(live, audio(frame))
        car.shift(-1)
        self.assertEqual(frame.gear, 6)
        self.assertEqual(frame.gear_speed, car.REDLINE_SPEED[6])

    def test_attack_plan_is_faster_on_the_same_car(self):
        self.assertNotEqual(Driver1989.model, AttackDriver.model)
        reference = trial(None, vintage=True)
        attack = trial(None, laps=3, attack=True)
        self.assertTrue(reference["clean"] and attack["clean"])
        self.assertLess(max(attack["laps"][1:]), reference["laps"][1] - 2)
        self.assertGreater(attack["rpm"], reference["rpm"])
        self.assertLessEqual(attack["rpm"], ENGINE.redline)

    def test_no_effect_on_shared_road_or_edited_routes(self):
        road = Road(self.track)
        before = road.limits.copy()
        pilot = AdelaideDriver(road)
        self.assertEqual(before, road.limits)
        self.assertGreater(max(pilot.targets), max(before))
        with self.assertRaises(ValueError):
            AdelaideDriver(road, np.full((16, 5), np.nan))
        edited = copy.copy(self.track)
        edited.set_start(*self.track.route[0], reverse=True)
        self.assertFalse(supports(edited))
        edited.set_start(*self.track.route[70])
        self.assertFalse(supports(edited))
        with self.assertRaises(ValueError):
            AdelaideDriver(Road(edited))

    def test_training_rejects_dirty_sections_on_either_lap(self):
        times = scores({"sections": [4.0] * 14, "faults": [0, 8]})
        self.assertTrue(np.isinf(times[:2]).all())
        self.assertEqual(times[2:].tolist(), [4.0] * 5)

    def test_spectating_isolated_from_player_and_frame_rate(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"):
            pg.init()
            self.addCleanup(pg.quit)
            self.addCleanup(font.cache_clear)
            with tempfile.TemporaryDirectory() as folder:
                app = App(pg.display.set_mode((W, H)), Path(folder))
                self.addCleanup(app.motor.silence)
                self.assertNotIn("adelaide-v10", [row[0] for row in app.buttons()])
                app._load(CIRCUIT)
                self.assertIn("adelaide-v10", [row[0] for row in app.buttons()])
                original = app.motor.team_engine
                saved = dict(app.best.times)
                app.key(pg.K_5)
                session = app.session
                self.assertIsInstance(session, AdelaideSession)
                self.assertEqual(session.view_mode, 3)
                self.assertIs(session.team_engine, ENGINES["V10"])
                session.key(pg.K_e)
                session.key(pg.K_i)
                self.assertEqual(session.car.gear, 1)
                self.assertFalse(session.ignition_off)
                for _ in range(120):
                    session.tick(2 * DT, 1, 1, -1)
                position = session.car.x, session.car.y
                session.key(pg.K_r)
                self.assertEqual(session.pilot.ticks, 0)
                for _ in range(240):
                    session.tick(DT, 0, 0, 0)
                self.assertEqual(position, (session.car.x, session.car.y))
                self.assertAlmostEqual(
                    session._gauge_rpm(), rpm_for(ENGINES["V10"], session.car.rpm)
                )
                for _ in range(1900):
                    session.tick(0.125, 0, 1, -1)
                    if session.timer.laps >= 2:
                        break
                self.assertEqual(session.timer.laps, 2)
                self.assertLess(session.timer.last, 107)
                app.key(pg.K_ESCAPE)
                app.key(pg.K_g)
                self.assertEqual(app.state, "garage")
                self.assertIs(app.motor.team_engine, original)
                self.assertEqual(saved, app.best.times)
                self.assertFalse((Path(folder) / "records.json").exists())
                app.key(pg.K_6)
                other = app.session
                self.assertIsInstance(other.car, Car1989)
                self.assertIsInstance(other.pilot, Driver1989)
                self.assertEqual(other.team_engine, ENGINE)
                other.tick(0.125, 0, 0, 0)
                self.assertEqual(other._gauge_rpm(), rpm_for(ENGINE, other.car.rpm))
                other.key(pg.K_r)
                self.assertIsInstance(other.car, Car1989)
                self.assertEqual(other.pilot.ticks, 0)
                app.key(pg.K_ESCAPE)
                app.key(pg.K_g)
                app.key(pg.K_5)
                self.assertIs(type(app.session.car), Car)
                self.assertIs(app.session.team_engine, ENGINES["V10"])
