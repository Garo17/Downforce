"""Listen to the separate, generated sound components with deterministic inputs."""

import os
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.road_audio import Chassis
from downforce.sound import Motor
from downforce.vehicle import Car
from downforce.wheel_data import Condition, Wheel

ROLL = Wheel(speed=32)
DRY = Condition()


def block(w=ROLL, state=DRY, layer="tyres", channel=0, synth=None, hz=44100, ms=40):
    wheels = [Wheel()] * 4
    wheels[channel] = w
    levels = {k: float(layer == k) for k in ("tyres", "brakes", "suspension")}
    return (synth or Chassis(7)).render(
        wheels, state, levels, "cockpit", 1.0, round(hz * ms / 1000), hz
    )


class CornerAudioTests(unittest.TestCase):
    def test_stationary_car_is_quiet_and_each_corner_has_the_correct_side(self):
        for layer in ("tyres", "brakes", "suspension"):
            self.assertFalse(block(Wheel(brake=1), layer=layer).any())
        for i in range(4):
            pcm = block(channel=i)
            self.assertGreater(pcm[i % 2].std(), 2.5 * pcm[1 - i % 2].std())
            self.assertLess(block(Wheel(speed=9), channel=i).std(), pcm.std() * 0.6)

    def test_scrub_gives_warning_before_squeal_and_wet_tread_has_its_own_sound(self):
        scrub = block(replace(ROLL, lateral=0.8))
        slide = block(replace(ROLL, lateral=1.5))
        self.assertLess(block().std(), scrub.std())
        self.assertGreater(slide.std(), scrub.std() * 2)
        self.assertGreater(np.std(block(state=Condition(wet=True)) - block()), 0.003)
        water = Condition(wet=True, water=0.88, aquaplaning=True)
        self.assertGreater(block(state=water).std(), 2 * block().std())
        self.assertGreater(block(replace(ROLL, grass=True)).std(), 2 * block().std())
        self.assertGreater(block(state=Condition(wear=1)).std(), block().std())

    def test_cockpit_skids_do_not_settle_on_a_single_note(self):
        for corner, wheel in (
            (0, replace(ROLL, lateral=1.5)),
            (0, replace(ROLL, brake=1, longitudinal=-1.5)),
            (2, replace(ROLL, longitudinal=1.6)),
        ):
            with self.subTest(wheel=wheel):
                wave = block(wheel, channel=corner, ms=200)[0]
                power = abs(np.fft.rfft(wave * np.hanning(len(wave)))) ** 2
                # Each bin spans 5 Hz. No 50 Hz band should dominate the skid.
                bands = np.convolve(power, np.ones(10), mode="valid")
                self.assertLess(bands.max(), 0.30 * power.sum())

    def test_spin_excites_the_driven_axle_and_a_locked_disc_goes_quiet(self):
        slip = replace(ROLL, longitudinal=1.6)
        self.assertGreater(block(slip, channel=2).std(), block(slip).std() * 2)
        brake = replace(ROLL, brake=0.7, longitudinal=-0.84)
        locked = replace(brake, longitudinal=-1.5)
        self.assertGreater(block(locked).std(), block(brake).std() * 2)
        self.assertFalse(block(locked, layer="brakes").any())
        rub = block(brake, layer="brakes")
        self.assertGreater(rub.std(), 0.01)
        self.assertGreater(
            block(brake, Condition(brakes=0.95), "brakes").std(), rub.std() * 1.6
        )

    def test_a_short_bump_rings_past_one_block_then_decays(self):
        synth = Chassis(11)
        block(layer="suspension", synth=synth)
        cleared = replace(ROLL, strike=0.12)
        for i in range(10):
            y = block(cleared, layer="suspension", synth=synth, ms=40 if i < 2 else 60)
            if i < 2:
                self.assertGreater(y[0].std(), 0.01)
                self.assertGreater(y[0].std(), 2 * y[1].std())
        self.assertFalse(y.any())
        self.assertFalse(synth.pending)

    def test_damage_and_suspension_load_are_axle_specific(self):
        damage = Condition(front=0.8)
        self.assertGreater(block(ROLL, damage, "suspension").std(), 0.01)
        self.assertFalse(block(ROLL, damage, "suspension", channel=2).any())
        synth = Chassis(2)
        block(layer="suspension", synth=synth)
        self.assertTrue(
            block(replace(ROLL, load=2180), layer="suspension", synth=synth).any()
        )

    def test_flat_spot_after_a_lockup_goes_away_on_fresh_rubber(self):
        synth = Chassis(2)
        for _ in range(20):
            block(replace(ROLL, brake=1, longitudinal=-1.6), synth=synth)
        # A wheel revolution lasts longer than one mixer block here.
        # Let it spin up again and listen over several complete turns.
        block(synth=synth)
        worn = np.hstack([block(synth=synth) for _ in range(15)])
        self.assertGreater(worn.std(), block().std() * 1.3)
        fitted = Condition(set_id=1)
        block(state=fitted, synth=synth)
        fresh = np.hstack([block(state=fitted, synth=synth) for _ in range(15)])
        self.assertLess(fresh.std(), worn.std() * 0.75)

    def test_puncture_has_a_single_release_and_repeating_flap_at_each_rate(self):
        for hz in (22050, 44100, 48000, 96000):
            synth = Chassis(21)
            block(channel=3, synth=synth, hz=hz)
            flat = replace(ROLL, flat=True)
            pop = block(flat, channel=3, synth=synth, hz=hz)
            flap = np.hstack(
                [block(flat, channel=3, synth=synth, hz=hz) for _ in range(16)]
            )
            self.assertGreater(pop[1].std(), flap[1].std() * 1.3)
            self.assertGreater(flap[1].std(), block(channel=3, hz=hz)[1].std() * 2)
            self.assertTrue(np.isfinite(flap).all())
            self.assertFalse(synth.pending)


class LiveTests(unittest.TestCase):
    def test_device_refills_from_a_snapshot_and_stops_on_mute(self):
        with patch.dict(os.environ, SDL_AUDIODRIVER="dummy"):
            pg.mixer.quit()
            motor = LiveAudio(Motor())
            try:
                self.assertIsNone(motor.local)
                car = Car(0, 0, 0)
                car.wheels = (replace(ROLL, brake=0.5),) * 4
                motor.update(
                    car,
                    0,
                    False,
                    listener=Listener("chase"),
                    bench=True,
                    chassis=True,
                    conditions={car: DRY},
                )
                car.wheels = (Wheel(),) * 4
                deadline = time.monotonic() + 4
                while not motor.last_block.any() and time.monotonic() < deadline:
                    time.sleep(0.01)
                first = motor.last_block
                self.assertTrue(first.any())
                time.sleep(0.15)
                self.assertFalse(np.array_equal(motor.last_block, first))
                motor.silence()
                self.assertIsNone(motor.last_block)
                self.assertFalse(any(motor.scope))
            finally:
                motor.close()
                pg.mixer.quit()
