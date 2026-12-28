"""Geometry, acoustic impulse timing and Sound Lab integration."""

import math
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import acousticbench
from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.circuit_audio import LAYERS, Reflections, Travel
from downforce.circuit_data import Space, Surface, circuit_inputs
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.sound import Motor
from downforce.track import BARRIER, Track
from downforce.vehicle import Car


class Geometry(unittest.TestCase):
    def setUp(self):
        road = Track.__new__(Track)
        road.cells = road.ground_cells = np.zeros((256, 256), np.uint8)
        road.width = road.height = 128
        road.wall_gap = None
        road.adelaide = False
        road.layers = {}
        road.gates = road.decks = ()
        cam = SimpleNamespace(angle=0, overview=False, grandstands=[(76, 60)])
        self.view = SimpleNamespace(classic=True, track=road, cam=cam)
        self.car = Car(60, 60, 0)

    def sample(self, listener=None):
        return circuit_inputs(
            self.view, listener or Listener("chase"), self.car, [self.car]
        )["space"]

    def test_rails_and_seats_follow_microphone_and_camera(self):
        self.view.track.cells[:, 99] = BARRIER
        s = self.sample()
        self.assertAlmostEqual(s.left.distance, 10, delta=0.5)
        self.assertFalse(s.right.level)
        self.assertGreater(s.stand.pan, 0)
        fixed = Listener("trackside", (60, 60, 4), 0)
        self.view.cam.angle = math.pi
        self.assertEqual(self.sample().right.distance, s.left.distance)
        self.assertLess(self.sample().stand.pan, 0)
        self.car.x = 90
        self.assertEqual(self.sample(fixed), s)
        self.assertFalse(self.sample().right.level)

    def test_ridge_only_blocks_the_car_behind_it(self):
        heights = np.zeros_like(self.view.track.cells, dtype=float)
        heights[:, 150:158] = 9
        self.view.track.layers["height"] = heights
        near, far = Car(64, 60, 0), Car(92, 60, 0)
        data = circuit_inputs(self.view, Listener(), self.car, [near, far])
        self.assertEqual(data["obstruction"], {far: 1})
        self.assertGreater(data["space"].hill.level, 0)
        self.assertGreater(data["space"].hill.pan, 0)

    def test_elevated_road_is_clear_at_the_rail_and_on_board(self):
        # On a surveyed layout the simulation's bridge selector stays at zero.
        # Raising the whole street must not bury the cars or the microphone.
        heights = np.full_like(self.view.track.cells, 48.0, dtype=float)
        self.view.track.layers["height"] = heights
        rival = Car(92, 60, 0)
        fixed = Listener("trackside", (44, 60, 4), 0)
        for mic in (fixed, Listener("chase")):
            data = circuit_inputs(self.view, mic, self.car, [self.car, rival])
            self.assertFalse(data["obstruction"])
            self.assertFalse(data["space"].hill.level)
            self.assertEqual(data["elevations"], {self.car: 48, rival: 48})
        self.assertEqual((self.car.road_height, rival.road_height), (0.0, 0.0))
        heights[:, 160:168] += 9
        data = circuit_inputs(self.view, fixed, self.car, [self.car, rival])
        self.assertEqual(data["obstruction"], {rival: 1})
        self.assertGreater(data["space"].hill.level, 0)

    def test_bridge_does_not_cover_the_upper_road(self):
        deck = SimpleNamespace(
            bridge=SimpleNamespace(extent=35, deck_depth=0.7),
            local=lambda x, y: (x - 60, y - 60),
            elevation=lambda along: 6,
            half_width=8,
        )
        self.view.track.decks = (deck,)
        self.view.track.layers["height"] = np.zeros_like(self.view.track.cells)
        self.assertAlmostEqual(self.sample().roof.distance, 4.6)
        self.car.road_height = 6
        self.assertFalse(self.sample().roof.level)


class WavePaths(unittest.TestCase):
    def test_rail_change_plays_out_the_old_path_without_a_pitch_jump(self):
        hz = 44100
        path = Travel(hz)
        # A ramp identifies the original sample at each microphone. The
        # second mic is much further away, enough to span several blocks.
        samples = np.arange(hz, dtype=float)
        for start in range(0, 22050, 735):
            path.render(samples[start:start + 735], 34.3, 0, hz)
        path.relocate(crossfade=True)
        blocks = [
            path.render(samples[start:start + 735], 68.6, 0, hz)
            for start in range(22050, 29400, 735)
        ]
        self.assertAlmostEqual(blocks[0][0], 22050 - 4410)
        self.assertAlmostEqual(path.delay, 8820)
        np.testing.assert_allclose(blocks[-1], samples[28665 - 8820:29400 - 8820])
        self.assertIsNone(path.outgoing)

    def test_remote_delay_and_ridge_filter(self):
        path = Travel(44100)
        pulse = np.zeros(1764)
        pulse[0] = 1
        self.assertFalse(path.render(pulse, 17.15, 0, 44100).any())
        wave = path.render(pulse * 0, 17.15, 0, 44100)
        self.assertEqual(wave.argmax(), 441)
        # The moving average rejects a high frequency even after the
        # transition block. The same car becomes clear again on the flat.
        tone = np.tile([1.0, -1.0], 882)
        for shadow in (1, 0):
            for _ in range(4):
                wave = path.render(tone, 17.15, shadow, 44100)
            self.assertAlmostEqual(wave.std(), 1 - shadow)

    def test_wall_round_trip_survives_block_boundary_and_pans_left(self):
        field = Reflections(22050)
        levels = dict.fromkeys(LAYERS, 1)
        levels["direct"] = 0
        space = Space(left=Surface(17.15, 0.4, -0.9))
        signal = np.zeros((4000, 2))
        signal[0] = 1
        for block in np.split(signal, 5):
            field.mix(block, space, levels, "chase")
        self.assertEqual(np.flatnonzero(signal[:, 0])[0], 2205)
        self.assertGreater(signal[:, 0].sum(), 2 * signal[:, 1].sum())
        self.assertFalse(signal[2210:].any())

    def test_isolated_layers_and_delayed_hill_echo(self):
        for i, active in (
            (0, set()),
            (1, {"walls"}),
            (7, {"echoes"}),
            (6, {"walls", "structures", "echoes"}),
        ):
            for layer in LAYERS[1:]:
                levels = {k: float(k == layer) for k in LAYERS}
                block = np.zeros((22050, 2))
                block[0] = 1
                field = Reflections(44100)
                field.mix(block, acousticbench.environment(i, 1.5), levels, "chase")
                self.assertEqual(block.any(), layer in active)
                if i == 7 and layer == "echoes":
                    self.assertEqual(
                        np.flatnonzero(block[:, 0])[0], round(128 * 44100 / 343)
                    )


class SoundLab(unittest.TestCase):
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

    def test_sweep_loop_mix_and_stop(self):
        lab = Dyno(self.motor)
        pos = _CONTROLS["acoustics"][0].center
        lab.event(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=pos, button=1))
        self.assertEqual(lab.tab, "acoustics")
        self.assertEqual(tuple(lab.faders), LAYERS)
        lab.key(pg.K_SPACE)
        for i in range(8):
            lab.update(1.5, {}, False)
            lab.draw(self.screen, (-1, -1), False)
            self.assertGreater(self.motor.last_block.std(), 100)
            lab.update(1.5, {}, False)
        self.assertIsNone(self.motor.field)
        lab.key(pg.K_7)
        self.motor.levels["exhaust"] = 0.22
        for layer in LAYERS:
            self.motor.levels[layer] = 0
        lab.update(3.42, {}, False)
        self.assertAlmostEqual(lab.elapsed, 18.42)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_v)
        lab.key(pg.K_r)
        lab.update(0.04, {}, False)
        self.assertTrue(self.motor.last_block.any())
        self.assertEqual(self.motor.levels["exhaust"], 0.22)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "ignition")
        self.assertIsNone(self.motor.last_block)

    def test_no_shared_memory_keeps_the_local_mixer_and_its_settings(self):
        with patch("downforce.audio_stream.mp.get_context") as context:
            context.return_value.RawArray.side_effect = FileNotFoundError("/dev/shm")
            live = LiveAudio(self.motor)
        self.assertIs(live.local, self.motor)
        self.assertIs(live.levels, self.motor.levels)
        self.assertIs(live.output, self.motor.output)
        live.update(Car(0, 0, 0), 0.5, False)
        self.assertTrue(live.last_block.any())
        live.close()
        self.assertIsNone(live.last_block)

    def test_remote_worker_mapping_and_single_doppler_stage(self):
        car, other = Car(0, 0, 0), Car(17, 0, 0)
        other.vx = 40
        live = LiveAudio.__new__(LiveAudio)
        live.local, live.levels, live.pipe = None, self.motor.levels, Mock()
        live.update(
            car,
            1,
            False,
            other,
            1,
            listener=Listener("chase"),
            space=Space(),
            obstruction={other: 0.8},
            elevations={car: 48, other: 51},
        )
        args, options, _ = live.pipe.send.call_args.args[0]
        self.motor.update(*args, **options)
        voice = self.motor.voices[args[3]]
        self.assertEqual(voice.travel.shadow, 0.8)
        self.assertAlmostEqual(voice.travel.delay, math.hypot(17, 3) * self.motor.hz / 343)
        self.assertEqual(voice.engine.pitch, 1)
        self.motor.update(*args, **options, propagate=False)
        self.assertEqual(voice.travel.delay, 0)
        self.assertLess(voice.engine.pitch, 1)
