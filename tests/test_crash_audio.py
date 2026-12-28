"""Exercise the contact synth directly, through SDL and in the live worker."""

import os
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio, _RaceQueue
from downforce.contact_data import Strike
from downforce.crash_audio import LAYERS, Crashes
from downforce.sound import Motor
from downforce.vehicle import Car

HIT = Strike("wall", 23, 0, "front", "left")


def block(bus, hit=None, layer=None, hz=44100, ms=40):
    if hit is not None:
        bus.submit("car", (hit,), (1, 1, 1), "cockpit", True)
    y = np.zeros((round(hz * ms / 1000), 2))
    bus.mix(y, {k: float(layer is None or k == layer) for k in LAYERS}, hz)
    return y


class CrashTests(unittest.TestCase):
    def test_pileup_preserves_each_attack_and_the_loudest_recoil(self):
        bus = Crashes()
        for i in range(6):
            bus.submit(i, (HIT,), (0.1 * i, 0.5, 1), "trackside", False)
        # A louder late arrival should retain its full tail.
        bus.submit(5, (HIT,), (1, 0, 1), "trackside", False)
        wave = block(bus, layer="impact", ms=450)
        self.assertEqual(len([w for w in bus.pending if w[0] == 0]), 1)
        self.assertTrue(wave[:1000, 1].any())
        self.assertFalse(wave[-2000:, 1].any())
        self.assertTrue(wave[-2000:, 0].any())

    def test_closing_speed_controls_impact_folding_and_shattering(self):
        for speed, active in (
            (0, ()),
            (2, LAYERS[:1]),
            (6, LAYERS[:2]),
            (8, ("impact", "crumple", "debris")),
        ):
            hit = replace(HIT, speed=speed)
            for layer in LAYERS:
                with self.subTest(speed=speed, layer=layer):
                    wave = block(Crashes(), hit, layer, ms=500)
                    self.assertEqual(wave.any(), layer in active)
        light = block(Crashes(), replace(HIT, speed=3), "impact")
        hard = block(Crashes(), HIT, "impact")
        self.assertGreater(hard.std(), 2 * light.std())

    def test_material_location_and_side_change_the_impact(self):
        left = block(Crashes(), HIT, "impact")
        right = block(Crashes(), replace(HIT, side="right"), "impact")
        np.testing.assert_array_equal(left[:, ::-1], right)
        self.assertGreater(left[:, 0].std(), 2 * left[:, 1].std())
        for strike in (replace(HIT, end="rear"), replace(HIT, kind="car")):
            self.assertGreater((left - block(Crashes(), strike, "impact")).std(), 0.1)

    def test_slide_without_closing_only_grinds_and_follows_speed(self):
        slide = replace(HIT, speed=0, slide=45)
        fast = block(Crashes(), slide)
        np.testing.assert_array_equal(fast, block(Crashes(), slide, "scrape"))

        # Average over several panel joints. Both scrapes start on a seam
        # and the slower wheel spends much longer crossing the first joint.
        def grind(speed):
            bus = Crashes()
            return np.concatenate(
                [block(bus, replace(slide, slide=speed)) for _ in range(30)]
            )

        self.assertGreater(grind(45).std(), 2 * grind(4).std())
        self.assertFalse(block(Crashes(), replace(slide, slide=1)).any())

    def test_sustained_rub_has_one_knock_but_can_rebound(self):
        impact, scrape = Crashes(), Crashes()
        hit = replace(HIT, speed=2, slide=18)
        for i in range(12):
            pulse = block(impact, hit, "impact")
            self.assertTrue(block(scrape, hit, "scrape").any())
            if i == 0:
                self.assertTrue(pulse.any())
            if i > 6:
                self.assertFalse(pulse.any())
        for _ in range(5):
            block(impact, layer="impact")
            block(scrape, layer="scrape")
        self.assertFalse(scrape.pending)
        self.assertTrue(block(impact, hit, "impact").any())

    def test_harder_second_hit_retriggers_before_separation(self):
        bus = Crashes()
        block(bus, replace(HIT, speed=1), "crumple")
        self.assertTrue(block(bus, HIT, "crumple").any())

    def test_picked_up_fragments_start_underfoot_and_only_use_debris(self):
        pickup = replace(HIT, kind="debris", speed=48)
        wave = block(Crashes(), pickup, ms=300)
        np.testing.assert_array_equal(wave, block(Crashes(), pickup, "debris", ms=300))
        self.assertTrue(wave[:440].any())
        self.assertFalse(block(Crashes(), HIT, "debris")[:440].any())
        self.assertTrue(wave[4400:].any())

    def test_four_isolated_layers_sum_to_full_mix(self):
        strike = replace(HIT, slide=28)
        parts = [block(Crashes(), strike, layer, ms=800) for layer in LAYERS]
        self.assertTrue(all(x.any() for x in parts))
        np.testing.assert_allclose(sum(parts), block(Crashes(), strike, ms=800))

    def test_fragment_timing_survives_variable_blocks_and_sample_rates(self):
        for hz in (22050, 44100, 48000, 96000):
            with self.subTest(hz=hz):
                bus = Crashes()
                pieces = [
                    block(bus, None if i else HIT, hz=hz, ms=ms)
                    for i, ms in enumerate([40, 60, 100] * 14)
                ]
                wave = np.concatenate(pieces)
                self.assertTrue(np.isfinite(wave).all())
                self.assertTrue(wave[hz : 2 * hz].any())
                np.testing.assert_array_equal(
                    wave, block(Crashes(), HIT, hz=hz, ms=2800)
                )
                self.assertFalse(bus.pending)
                self.assertFalse(pieces[-1].any())

    def test_debris_fader_reaches_silence_during_an_existing_tail(self):
        bus = Crashes()
        block(bus, HIT, "debris", ms=100)
        block(bus, layer="impact")
        muted = dict.fromkeys(LAYERS, 0)
        y = np.zeros((1764, 2))
        bus.mix(y, muted, 44100)
        y.fill(0)
        bus.mix(y, muted, 44100)
        self.assertTrue(bus.pending)
        self.assertFalse(y.any())


class MixerTests(unittest.TestCase):
    def test_race_queue_refills_in_order_and_clears_spare_on_pause(self):
        device = Mock()
        queue = _RaceQueue(device)
        device.get_queue.return_value = "second"
        self.assertEqual(queue.get_queue(), "second")
        queue.reserve = True
        self.assertIsNone(queue.get_queue())
        queue.queue("third")
        device.queue.assert_not_called()
        self.assertEqual(queue.get_queue(), "third")
        device.get_queue.return_value = None
        self.assertIsNone(queue.get_queue())
        device.queue.assert_called_once_with("third")
        device.get_queue.return_value = "third"
        queue.queue("fourth")
        queue.stop()
        device.stop.assert_called_once()
        device.get_queue.return_value = None
        self.assertIsNone(queue.get_queue())
        device.queue.assert_called_once_with("third")

    def setUp(self):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(pg.mixer.quit)
        pg.mixer.quit()
        self.car = Car(0, 0, 0)
        self.other = Car(9, 0, 0)

    def motor(self):
        motor = Motor()
        motor.output = Mock()
        motor.output.get_queue.return_value = None
        for level in motor.levels:
            motor.levels[level] = float(level in LAYERS)
        return motor

    def test_full_queue_keeps_the_loudest_strike_when_rival_retires(self):
        motor = self.motor()
        motor.update(self.car, 0, False, self.other)
        motor.output.get_queue.return_value = object()
        for strike in (HIT, replace(HIT, speed=0.5)):
            self.other.strikes = (strike,)
            motor.update(self.car, 0, False, self.other)
            self.assertFalse(self.other.strikes)
        motor.output.get_queue.return_value = None
        motor.update(self.car, 0, False)
        left, right = motor.last_block.T
        self.assertGreater(right.std(), 2 * left.std())
        self.assertNotIn(self.other, motor.voices)
        self.assertTrue(any(layer == 3 for layer, *_ in motor.crashes.pending))
        motor.silence()
        self.assertFalse(motor.crashes.pending)

    def test_departed_car_sounds_once_without_an_engine(self):
        motor = self.motor()
        self.other.strikes = (HIT,)
        motor.update(
            self.car, 0, False, departed=(self.other,), listener=Listener("cockpit")
        )
        self.assertFalse(self.other.strikes)
        self.assertNotIn(self.other, motor.voices)
        self.assertTrue(motor.last_block.any())
        self.assertGreater(motor.last_block[:, 1].std(), motor.last_block[:, 0].std())

    def test_live_worker_does_not_replay_the_last_strike(self):
        motor = LiveAudio(Motor())
        self.addCleanup(motor.close)
        self.assertIsNone(motor.local)
        self.car.strikes = (replace(HIT, speed=3, slide=28),)
        motor.update(
            self.car, 0, False, bench=True, crash=True, listener=Listener("cockpit")
        )
        self.assertFalse(self.car.strikes)
        deadline = time.monotonic() + 4
        while not motor.last_block.any() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(motor.last_block.any())
        time.sleep(0.55)
        self.assertFalse(motor.last_block.any())
        motor.silence()
        self.assertIsNone(motor.last_block)
