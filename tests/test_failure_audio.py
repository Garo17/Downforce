"""Check wear against the race director, the worker and the Sound Lab."""

import os
import unittest
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce import failurebench
from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.damage import FAILURE, Health
from downforce.draw import H, W, font
from downforce.dyno import Dyno
from downforce.failure_audio import HEALTHY, LAYERS, Breakdown, Symptoms, retirements
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.sound import Motor
from downforce.track import Track
from downforce.vehicle import Car
from downforce.wheel_data import Condition, Wheel, conditions


class Failures(unittest.TestCase):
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
        self.car = Car(0, 0, 0)
        self.car.vx = 32
        self.car.rpm = 6000
        self.car.gear = 2

    def render(self, symptom, gas=0.8):
        self.motor.update(
            self.car,
            gas,
            False,
            bench=True,
            listener=Listener("chase"),
            failure_test=symptom,
        )
        return self.motor.last_block.astype(float)

    def test_live_temperature_damage_and_partial_repairs(self):
        car, motor = self.car, self.motor
        health = Health()
        session = SimpleNamespace(cars=[car], health=[health], temperature=[110])
        health.damage.update(Engine=0.94, Brakes=0.65)
        state = conditions(session, [0])[car]
        hot = Symptoms.live(0.94, state)
        self.assertGreater(hot.steam, Symptoms.live(0.94, Condition()).steam)
        self.assertGreater(hot.bearing, Symptoms.live(0.30, state).bearing)
        self.assertEqual(Symptoms.live(0.19, Condition()), HEALTHY)

        def advance():
            motor.update(
                car,
                0.8,
                False,
                engine_damage={car: health.damage["Engine"]},
                conditions=conditions(session, [0]),
            )
            return motor.voices[car]

        voice = advance()
        self.assertEqual(voice.engine.valve_loss, 1)
        self.assertGreater(len(voice.engine.fault_strokes), 0)
        health.service(car, ("Engine",), False, 1)
        self.assertEqual(advance().engine.valve_loss, 0)
        self.assertIsNotNone(voice.wear)
        self.assertGreater(Symptoms.live(0, conditions(session, [0])[car]).brakes, 0)
        health.service(car, ("Brakes",), False, 1)
        self.assertIsNone(advance().wear)

    def test_load_and_severity_change_knock_at_matching_rpm(self):
        def energy(wear, gas):
            self.motor.silence()
            return self.render(Symptoms(bearing=wear), gas).std()

        self.assertGreater(energy(1, 1), 3 * energy(0.25, 1))
        self.assertGreater(energy(1, 1), 2 * energy(1, 0))
        self.assertEqual(energy(0, 1), 0)

    def test_suspension_hit_is_local_and_does_not_repeat_on_frozen_frame(self):
        car = self.car
        car.wheels = (Wheel(strike=0.055),) + (Wheel(),) * 3
        hit = self.render(Symptoms(front=1))
        self.assertGreater(hit[:, 0].std(), 3 * hit[:, 1].std())
        self.render(Symptoms(front=1))
        self.assertFalse(self.render(Symptoms(front=1)).any())
        self.motor.silence()
        self.assertFalse(self.render(Symptoms(rear=1)).any())

    def test_brake_demand_and_clutch_engagement(self):
        self.car.wheels = (Wheel(),) * 4
        self.assertFalse(self.render(Symptoms(brakes=1)).any())
        self.car.wheels = (Wheel(brake=0.8),) * 4
        self.assertTrue(self.render(Symptoms(brakes=1)).any())
        self.motor.silence()
        self.car.gear = 0
        self.assertFalse(self.render(Symptoms(clutch=1)).any())
        self.car.gear = 1
        self.assertTrue(self.render(Symptoms(clutch=1)).any())

    def test_stems_cover_every_preset_and_repairs_silence_the_rig(self):
        for i, layer in enumerate((0, 0, 1, 1, 2, 2, 2, 3)):
            with self.subTest(preset=failurebench.PRESETS[i]):
                gas, faults = failurebench.demo(
                    self.car, 5 * i + (3.85 if i == 7 else 2.5)
                )
                for audible in (True, False):
                    self.motor.silence()
                    self.motor.levels.update(
                        {k: float((k == LAYERS[layer]) == audible) for k in LAYERS}
                    )
                    self.assertEqual(self.render(faults, gas).any(), audible)
                if i < 7:
                    gas, faults = failurebench.demo(self.car, 5 * i + 4.4)
                    self.assertEqual(faults, HEALTHY)
                    self.assertFalse(self.render(faults, gas).any())

    def test_lab_tab_reference_toggle_loop_and_sweep(self):
        lab = Dyno(self.motor)
        lab.action("ignition")
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "failures")
        self.assertEqual(tuple(lab.faders), LAYERS)
        lab.draw(self.screen, (-1, -1), False)
        lab.key(pg.K_2)
        lab.update(4.6, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_i)
        lab.update(0.04, {}, False)
        self.assertTrue(self.motor.last_block.any())
        lab.update(0.5, {}, False)
        self.assertEqual(lab.loops, 1)
        lab.key(pg.K_v)
        self.assertEqual(lab.position, "cockpit")
        lab.key(pg.K_8)
        lab.update(3.92, {}, False)
        self.assertTrue(lab.condition.seized)
        lab.draw(self.screen, (-1, -1), False)
        for _ in range(32):
            block = self.render(lab.condition)
        self.assertFalse(block.any())
        lab.key(pg.K_SPACE)
        lab.key(pg.K_SPACE)
        lab.update(40, {}, False)
        self.assertIsNone(lab.elapsed)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "tyres")
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "engine")

    def test_only_mechanical_retirements_leave_a_positioned_tail(self):
        # Cover every registered reason, including the oil pump, plus the
        # separate bearing seizure and non-mechanical retirements.
        reasons = [*FAILURE.values(), "Engine seizure", "No progress", "Tyre failure"]
        previous = range(len(reasons))
        cars = [Car(2 * i, 0, 0) for i in previous]
        gp = SimpleNamespace(
            cars=cars, reasons=reasons,
            race=SimpleNamespace(active=(), retired=set(previous)),
        )
        events = retirements(gp, previous, 0, Listener(), 0)
        self.assertEqual([e.part for e in events], [*FAILURE, "Engine"])
        self.assertGreater(events[1].right, events[1].left)
        self.assertFalse(
            retirements(gp, previous, 0, Listener("trackside", (500, 0, 1)), 0)
        )

    def test_live_worker_holds_a_breakdown_across_a_full_queue(self):
        motor = self.motor
        live = LiveAudio.__new__(LiveAudio)
        live.local, live.levels, live.pipe = None, motor.levels, Mock()
        live.update(
            self.car,
            0,
            False,
            bench=True,
            crash=True,
            breakdowns=(Breakdown("Engine", 7300),),
        )
        args, options, _ = ForkingPickler.loads(
            ForkingPickler.dumps(live.pipe.send.call_args.args[0])
        )
        motor.output.get_queue.return_value = True
        motor.update(*args, **options)
        self.assertIsNone(motor.last_block)
        motor.output.get_queue.return_value = None
        options["breakdowns"] = ()
        motor.update(*args, **options)
        self.assertTrue(motor.last_block.any())
        self.assertFalse(motor.voices)
        for _ in range(30):
            motor.update(*args, **options)
        self.assertFalse(motor.last_block.any())

    def test_gp_focus_change_keeps_one_failure_across_auto_pause(self):
        practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        practice.run()
        wall = PitWall(practice, 5, 1970, mode="dry")
        wall.start()
        gp = wall.gp
        gp.countdown = 0
        old = wall.focus
        gp.health[old].damage["Engine"] = 1
        gp.auto_pause = True
        motor = Mock(team_engine=None)
        wall.update(0.12, motor, False)
        self.assertIn(old, gp.race.retired)
        self.assertNotEqual(wall.focus, old)
        self.assertTrue(wall.paused)
        wall.paused = False
        wall.update(0.02, motor, False)
        events = motor.update.call_args.kwargs["breakdowns"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].part, "Engine")
        self.assertEqual(events[0].left, 1)
        wall.update(0.02, motor, False)
        self.assertFalse(motor.update.call_args.kwargs["breakdowns"])
