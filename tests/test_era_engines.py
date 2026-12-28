"""Historical engine fits stay with their constructors in every race view."""

import os
import unittest
from dataclasses import replace
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce.boost import LARGE
from downforce.engine_specs import DF89, ENGINES, is_1989, race_engines, tune
from downforce.engineering import Design
from downforce.grand_prix import GrandPrix
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.sound import Motor
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.weekend import Weekend

LAB = replace(ENGINES["H16"], turbo=LARGE)


class HistoricalEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.mixer.init(44100, -16, 2, 512)
        cls.addClassCleanup(pg.mixer.quit)
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        )

    def setUp(self):
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None
        self.motor.output.get_busy.return_value = False
        self.motor.team_engine = LAB

    def desk(self, era):
        gp = GrandPrix(self.practice, 5, 1967, era=era, team_engine=LAB)
        desk = SimpleNamespace(
            gp=gp,
            phase="live",
            track=gp.track,
            team_engine=LAB,
            focus=2,
            paused=False,
            menu=False,
            rate=1,
            accum=0,
            classic=True,
            render3d=None,
            overview=False,
            cam=SimpleNamespace(angle=0, overview=False),
        )
        desk.weekend = Weekend(desk)
        return desk

    def test_grid_ignores_garage_turbo_and_applies_formula_after_development(self):
        designs = tuple(Design(i * 3, i, i) for i in range(3))
        for year, fit, teams in (
            (1976, False, ()),
            (1977, False, (1,)),
            (1982, False, (1, 2)),
            (1986, True, (0, 1, 2)),
            (1987, False, (1,)),
            (1988, True, (0, 1)),
            (1989, False, ()),
        ):
            with self.subTest(year=year):
                era = EraGrid(year, fit)
                options = {"era": era, "designs": designs, "team_engine": LAB}
                for run in (
                    TimedRun(self.practice, 832, human=1, **options),
                    TimedRun(self.practice, 832, qualifying=True, **options),
                    GrandPrix(
                        self.practice, 5, 832, order=list(reversed(range(6))), **options
                    ),
                ):
                    self.assertEqual(run.era, era)
                    self.assertEqual(run.team_engine, era.engines[0])
                    rotors = set()
                    for i, car in enumerate(run.cars):
                        team = i // 2
                        self.assertEqual(car.turbo is not None, team in teams)
                        rated = designs[team].hp * 745.7 * era.power_factor(team)
                        self.assertAlmostEqual(car.rated_power, rated)
                        self.assertAlmostEqual(car.POWER, rated)
                        if car.turbo:
                            self.assertEqual(car.turbo.spec, era.engines[team].turbo)
                            rotors.add(car.turbo)
                    self.assertEqual(len(rotors), 2 * len(teams))

    def test_rival_rotors_reach_the_mixer_during_every_session(self):
        era = EraGrid(1986, True)
        desk = self.desk(era)
        for run in (
            TimedRun(self.practice, 731, era=era),
            TimedRun(self.practice, 731, True, era=era),
            desk.gp,
        ):
            desk.phase = "live" if run is desk.gp else "timed"
            if desk.phase == "timed":
                desk.weekend.run = run
                run.active.update(range(6))
            for i, car in enumerate(run.cars):
                car.turbo.step(0.6, 0.92, (i + 1) / 6)
            measurements = [car.turbo_reading for car in run.cars]
            for desk.focus in (2, 4, 0):
                PitWall.update(desk, 0, self.motor, False)
                self.assertEqual(self.motor.turbo, measurements[desk.focus])
                for i, car in enumerate(run.cars):
                    engine = self.motor.voices[car].engine
                    self.assertEqual(engine.spec, era.engines[i // 2])
                    self.assertEqual(engine.turbo.reading, measurements[i])
                    self.assertEqual(car.turbo_reading, measurements[i])

    def test_1989_audio_follows_the_whole_grid_across_the_audio_pipe(self):
        era = EraGrid(1989, False)
        gp = self.desk(era).gp
        engines = race_engines(gp.cars, range(6), LAB, era=era)
        specs = tuple(engines[car] for car in gp.cars)
        saved = ForkingPickler.loads(ForkingPickler.dumps((DF89, *specs)))
        self.assertEqual([s.code for s in saved], ["V10", "V8", "V8", "V10", "V10", "V8", "V8"])
        self.assertTrue(all(is_1989(spec) for spec in saved))
        self.assertEqual(len(set(specs)), 3)
        self.assertNotEqual(specs[0].headers, specs[4].headers)
        self.assertTrue(is_1989(gp.team_engine))
        for year in (1987, 1988, 1990, 1994):
            self.assertFalse(any(is_1989(spec) for spec in EraGrid(year, False).engines))
        self.assertFalse(is_1989(tune(ENGINES["V10"], 3.5, 13000, 1.13)))
        self.assertFalse(is_1989(None))

    def test_rival_box_and_passing_car_use_different_historical_engines(self):
        era = EraGrid(1985, False)
        desk = self.desk(era)
        gp = desk.gp
        for i in (2, 3):
            gp.pits._arrive(i, Stop(1, 1, 0))
        passing = gp.cars[5]
        gate = gp.track.gates[0]
        passing.x, passing.y = gate.center
        dx, dy = gate.forward
        passing.vx, passing.vy = 50 * dx, 50 * dy
        passing.gear, passing.rpm = 4, 9700
        passing.turbo.step(2, 0.92, 1)
        motor = Mock(team_engine=LAB)
        PitWall.update(desk, 0, motor, False)
        states = motor.update.call_args.kwargs["pits"]
        frozen = ForkingPickler.loads(ForkingPickler.dumps(states))
        self.motor.update(gp.cars[2], 0, False, pits=frozen)
        bus = self.motor.pit
        self.assertEqual(
            [v.engine.spec for v in bus.engines.values()], [era.engines[1]] * 2
        )
        self.assertEqual(bus.passer[0].spec, era.engines[2])
        self.assertEqual(bus.passer[0].turbo.reading, passing.turbo_reading)
