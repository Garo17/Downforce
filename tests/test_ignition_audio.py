"""Ignition controls, acoustic timing and the hand-off to normal engine audio."""

import os
import unittest
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import ignitionbench
from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.damage import REPAIR_TIME
from downforce.draw import H, W, font
from downforce.drive import TestSession as Solo
from downforce.dyno import Dyno
from downforce.engine_audio import Engine
from downforce.engine_specs import SPECS, V12
from downforce.ignition_audio import (
    LAYERS,
    Ignition,
    Switch,
    catch_time,
    grid_starts,
    revs,
)
from downforce.pit_audio import PitAudio
from downforce.pit_data import PitState
from downforce.sound import Motor
from downforce.vehicle import Car


class IgnitionTiming(unittest.TestCase):
    def test_all_layouts_crank_catch_flare_and_stop(self):
        car = Car(0, 0, 0)
        for i, spec in enumerate(SPECS):
            with self.subTest(layout=spec.code):

                def sample(t, i=i):
                    return ignitionbench.demo(car, i * ignitionbench.SPAN + t)[1]

                self.assertEqual(sample(0).lit, 0)
                self.assertEqual(car.rpm, 0)
                self.assertEqual(sample(0.65).stage, 1)
                self.assertTrue(80 < car.rpm < 450)
                self.assertTrue(
                    0 < sample(catch_time(spec) + 0.18).lit < spec.cylinders
                )
                self.assertGreater(
                    revs(spec, catch_time(spec) + 0.34, False), spec.idle
                )
                self.assertEqual(sample(3).lit, spec.cylinders)
                self.assertAlmostEqual(car.rpm, spec.idle, delta=20)
                self.assertTrue(sample(3.75).switch.off)
                self.assertTrue(0 < car.rpm < spec.idle)
                self.assertEqual(sample(5.5).stage, 5)
                self.assertEqual(car.rpm, 0)

    def test_no_ignitions_on_starter_or_after_cut_and_no_repeat_on_stale_input(self):
        car = Car(0, 0, 0)
        engine, key = Engine(42), Ignition(42)

        def at(cue):
            return key.render(engine, car, 0, cue, {}, "chase", 882, 22050)[1]

        self.assertGreater(at(Switch(0.04)).std(), 0.02)
        self.assertLess(at(Switch(0.04)).std(), 0.04)
        self.assertGreater(at(Switch(0.6)).std(), 0.01)
        self.assertEqual(engine.fired, 0)
        at(Switch(1.8))
        fired = engine.fired
        self.assertGreater(fired, 0)
        self.assertGreater(at(Switch(0.15, True)).std(), 0.01)
        self.assertFalse(at(Switch(9, True)).any())
        self.assertEqual(engine.fired, fired)
        self.assertEqual(car.rpm, car.IDLE_RPM)

    def test_engine_work_cuts_lane_motor_then_restarts_before_release(self):
        def lane(part, age):
            bus = PitAudio()
            bus.observe((PitState("service", repair=part, repair_age=age),))
            mix = np.zeros((1764, 2))
            bus.mix(mix, {"lane": 1, "wheels": 0, "service": 0, "garage": 0}, 44100)
            return mix.std()

        self.assertGreater(lane("Engine", 0.24), 0.001)
        self.assertEqual(lane("Engine", 8), 0)
        self.assertGreater(lane("Engine", REPAIR_TIME["Engine"] - 0.4), 0.001)
        self.assertGreater(lane("Brakes", 2), 0.001)

    def test_solo_key_and_throttle_never_write_the_physics_tachometer(self):
        session = Solo.__new__(Solo)
        session.car, session.team_engine = Car(0, 0, 0), V12
        session.timer = SimpleNamespace()
        session.elapsed, session.switch_at, session.gas = 3, 0, 0
        session.accum = session.contact_age = 0
        session.ignition_off = False
        session.key(pg.K_i)
        session.elapsed += 2
        self.assertTrue(session.engine_switches()[session.car].off)
        self.assertEqual(session._gauge_rpm(), 0)
        session.key(pg.K_i)
        self.assertFalse(session.engine_switches()[session.car].off)
        session.elapsed += 0.7
        self.assertTrue(0 < session._gauge_rpm() < 450)
        session.tick(0, 1, 0, 0)
        self.assertFalse(session.engine_switches())
        self.assertEqual(session.car.rpm, Car.IDLE_RPM)
        session.car.vx, session.gas = 4, 0
        session.key(pg.K_i)
        self.assertFalse(session.ignition_off)


class IgnitionMixer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.screen = pg.display.set_mode((W, H))

    def setUp(self):
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None

    def test_isolated_stems_and_silent_end(self):
        m, car = self.motor, Car(0, 0, 0)
        for layer, age in zip(LAYERS, (0.12, 0.64, 2.7, 3.8), strict=True):
            m.silence()
            m.levels.update({name: float(name == layer) for name in m.levels})
            for at in (age, 5.93):
                _, reading = ignitionbench.demo(car, 30 + at)
                m.update(
                    car,
                    0,
                    False,
                    bench=True,
                    listener=Listener("chase"),
                    ignitions={car: reading.switch},
                )
                self.assertEqual(bool(m.last_block.any()), at == age, layer)

    def test_grid_stagger_and_worker_round_trip(self):
        cars = [Car(-2 * i, 0, 0) for i in range(6)]
        starts = grid_starts(cars, 300)
        self.assertGreater(starts[cars[0]].age, starts[cars[-1]].age)
        self.assertFalse(grid_starts(cars, 1))
        self.assertFalse(grid_starts(cars, 0))
        live = LiveAudio.__new__(LiveAudio)
        live.local, live.levels, live.pipe = None, self.motor.levels, Mock()
        live.update(
            cars[0], 0, False, traffic=[(c, 0) for c in cars[1:]], ignitions=starts
        )
        payload = live.pipe.send.call_args.args[0]
        args, options, _ = ForkingPickler.loads(ForkingPickler.dumps(payload))
        self.motor.update(*args, **options)
        self.assertEqual(len(self.motor.voices), 6)
        for reading, voice in self.motor.voices.items():
            self.assertEqual(voice.ignition.last, options["ignitions"][reading])
            self.assertEqual(voice.engine.fired, 0)

    def test_tab_sweep_loop_faders_and_reset(self):
        lab = Dyno(self.motor)
        for _ in range(10):
            lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "ignition")
        self.assertEqual(tuple(lab.faders), LAYERS)
        lab.draw(self.screen, (-1, -1), False)
        lab.key(pg.K_SPACE)
        for spec in SPECS:
            lab.update(1.55, {}, False)
            self.assertEqual(lab.condition.spec, spec)
            self.assertEqual(self.motor.voices[lab.car].engine.spec, spec)
            self.assertTrue(self.motor.last_block.any())
            lab.draw(self.screen, (-1, -1), False)
            lab.update(4.45, {}, False)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
        self.motor.levels["exhaust"] = 0.27
        lab.key(pg.K_6)
        lab.key(pg.K_v)
        lab.update(6.6, {}, False)
        self.assertAlmostEqual(lab.elapsed, 30.6)
        self.assertEqual(lab.position, "cockpit")
        for box in lab.faders.values():
            lab.event(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=box.midleft, button=1))
        for _ in range(2):
            lab.update(0.04, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_r)
        self.assertEqual(self.motor.levels["exhaust"], 0.27)
        self.assertTrue(all(self.motor.levels[k] == 1 for k in LAYERS))
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "failures")
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "tyres")
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "engine")
        self.assertIsNone(self.motor.last_block)
