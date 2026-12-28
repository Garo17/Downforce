"""Render real mixer blocks on the dummy SDL driver, without a sound card."""

import math
import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.sound import Motor
from downforce.vehicle import Car


class MotorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        cls.addClassCleanup(pg.mixer.quit)

    def setUp(self):
        pg.mixer.quit()
        pg.mixer.init(44100, -16, 2, 512)
        self.car = Car(0, 0, 0)
        self.car.rpm = 4400
        self.other = Car(4, 0, 0)
        self.other.rpm = 7900

    def _motor(self):
        motor = Motor()
        motor.rng = np.random.default_rng(2468)
        # Control queue availability deterministically, leaving conversion to
        # actual pygame Sound objects and their PCM format intact.
        motor.output = Mock()
        motor.output.get_queue.return_value = None
        return motor

    def _block(self, motor, *args, **kwargs):
        motor.update(self.car, 0.4, False, *args, **kwargs)
        sound = motor.output.queue.call_args.args[0]
        return pg.sndarray.array(sound).astype(float)

    def test_stereo_tracks_camera_and_fades_with_distance(self):
        base = self._block(self._motor())
        right = self._block(self._motor(), self.other, 1) - base
        left = self._block(self._motor(), self.other, 1, angle=math.pi) - base
        centre = self._block(self._motor(), self.other, 1, angle=math.pi / 2) - base
        self.assertGreater(np.linalg.norm(right[:, 1]), np.linalg.norm(right[:, 0]) * 2)
        np.testing.assert_array_equal(right, left[:, ::-1])
        np.testing.assert_array_equal(centre[:, 0], centre[:, 1])
        self.other.x = 40
        far = self._block(self._motor(), self.other, 1) - base
        self.assertLess(np.linalg.norm(far), np.linalg.norm(right) / 5)
        self.other.x = 100
        np.testing.assert_array_equal(self._block(self._motor(), self.other, 1), base)

    def test_rival_has_separate_rpm_and_load(self):
        full = self._block(self._motor(), self.other, 1)
        closed = self._block(self._motor(), self.other, 0)
        self.other.rpm = 2100
        slow = self._block(self._motor(), self.other, 1)
        self.assertGreater(np.std(full - closed), 200)
        self.assertGreater(np.std(full - slow), 500)

    def test_rain_taps_at_rest_and_spray_only_while_moving(self):
        dry = self._block(self._motor())
        np.testing.assert_array_equal(dry, self._block(self._motor(), water=1))
        rain = self._block(self._motor(), rain=1)
        self.assertGreater(np.std(rain - dry), 200)
        self.assertGreater(np.std(rain[:, 0] - rain[:, 1]), 250)
        self.car.vx = 40
        moving = self._block(self._motor())
        spray = self._block(self._motor(), water=1)
        self.assertGreater(np.std(spray - moving), 280)

    def test_hit_survives_full_queue_and_decays_during_sustained_contact(self):
        hit, plain = self._motor(), self._motor()
        hit.output.get_queue.return_value = object()
        hit.update(self.car, 0.4, False, self.other, contact=True)
        hit.output.queue.assert_not_called()
        hit.output.get_queue.return_value = None

        def impact(contact):
            wave = self._block(hit, self.other, contact=contact)
            return np.std(wave - self._block(plain, self.other))

        self.assertGreater(impact(False), 1000)
        for _ in range(8):
            impact(True)
        self.assertEqual(impact(True), 0)
        impact(False)
        self.assertGreater(impact(True), 1000)

    def test_real_channel_stop_and_transition_to_solo(self):
        motor = Motor()
        motor.update(self.car, 0.5, False, self.other, 0.8, True)
        motor.update(self.car, 0.5, False, self.other, 0.8)
        motor.update(self.car, 0.5, False)
        solo = pg.sndarray.array(motor.output.get_sound())
        np.testing.assert_array_equal(solo[:, 0], solo[:, 1])
        motor.update(self.car, 0.5, False, self.other, 0.8)
        motor.silence()
        self.assertFalse(motor.output.get_busy())
        self.assertIsNone(motor.output.get_queue())

    def test_mono_and_no_device(self):
        pg.mixer.quit()
        pg.mixer.init(22050, -16, 1)
        self.assertEqual(self._block(self._motor(), self.other).shape, (882,))
        self.assertEqual(self._block(self._motor(), rain=0.6, water=0.3).shape, (882,))
        pg.mixer.quit()
        with patch.object(pg.mixer, "init", side_effect=pg.error("no audio device")):
            motor = Motor()
            motor.update(self.car, 1, False, self.other, 0.5, True)
            motor.silence()
            self.assertIsNone(motor.output)
