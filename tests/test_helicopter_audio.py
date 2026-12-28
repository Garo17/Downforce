"""The helicopter exterior has its own sound, separate from the race feed."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.helicopter_audio import MAIN_RPM, TAIL_RPM, RotorAudio
from downforce.sound import Motor
from downforce.vehicle import Car


class HelicopterAudioTests(unittest.TestCase):
    def test_only_the_aircraft_shot_uses_the_rotor(self):
        cam = SimpleNamespace(
            overview=False, alongside=True, tv_mic=Listener("trackside")
        )
        session = SimpleNamespace(cam=cam, view_mode=5, classic=False, render3d=True)
        self.assertEqual(Listener.from_view(session), Listener(alongside=True))
        for obj, key, value in (
            (cam, "alongside", False),
            (session, "view_mode", 2),
            (session, "classic", True),
            (session, "render3d", None),
            (cam, "overview", True),
            (session, "overview", True),
        ):
            with patch.object(obj, key, value, create=True):
                self.assertEqual(Listener.from_view(session), Listener())
        for key, value in (("control_feed", True), ("incident", 0), ("grid_time", 0)):
            with patch.object(cam, key, value, create=True):
                self.assertEqual(Listener.from_view(session), cam.tv_mic)

    def test_blade_pass_frequencies_and_stereo_wash(self):
        for hz in (22050, 48000):
            out = np.zeros((2 * hz, 2))
            RotorAudio().mix(out, hz, 1)
            spectrum = np.abs(np.fft.rfft(out.mean(axis=1))) / len(out)
            for rpm, blades in ((MAIN_RPM, 3), (TAIL_RPM, 2)):
                self.assertGreater(spectrum[round(2 * blades * rpm / 60)], 0.012)
            self.assertGreater((out[:, 0] - out[:, 1]).std(), 0.02)

    def test_cuts_are_continuous_across_different_block_lengths(self):
        def render(block):
            rotor = RotorAudio()
            out = np.zeros((14400, 2))
            for start, end, level in ((0, 4800, 1), (4800, 9600, 0), (9600, 14400, 1)):
                for i in range(start, end, block):
                    rotor.mix(out[i : min(i + block, end)], 48000, level)
            return out

        wave = render(4800)
        np.testing.assert_allclose(render(960), wave, atol=1e-12)
        self.assertGreater(wave[4800:5400].std(), 0.02)
        self.assertFalse(wave[6240:9600].any())
        self.assertLess(abs(wave[9600]).max(), 0.001)

    def test_race_ducks_and_returns_under_the_rotor(self):
        quiet, loud = np.zeros((4800, 2)), np.ones((4800, 2))
        for mix in (quiet, loud):
            rotor = RotorAudio()
            rotor.mix(mix[:2400], 48000, 1)
            rotor.mix(mix[2400:], 48000, 0)
        race = loud - quiet
        self.assertTrue((race[1600:2400] > 0.2).all())
        self.assertTrue((race[1600:2400] < 0.4).all())
        np.testing.assert_array_equal(race[4000:], 1)

    @patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
    def test_mixer_respects_wind_fader_and_silence(self):
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        self.addCleanup(pg.mixer.quit)
        motor = Motor()
        motor.output = Mock()
        motor.output.get_queue.return_value = None
        motor.levels = dict.fromkeys(motor.levels, 0.0)
        car = Car(0, 0, 0)

        def play(alongside):
            motor.update(car, 0, False, listener=Listener(alongside=alongside))
            return motor.last_block

        self.assertFalse(play(True).any())
        motor.levels["wind"] = 1
        self.assertFalse(play(False).any())
        fade_in = play(True)
        self.assertGreater(play(True).std(), fade_in.std())
        motor.silence()
        self.assertFalse(play(False).any())
