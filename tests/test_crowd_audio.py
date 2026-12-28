"""Spectator synthesis, camera perspective and queue behaviour."""

import os
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.crowd_audio import LAYERS, CrowdAudio
from downforce.crowd_data import CrowdState
from downforce.pit_data import PitState
from downforce.sound import Motor
from downforce.vehicle import Car

QUIET = CrowdState(1.0)
FLAG = replace(QUIET, event="finish", key=91.4)


def block(
    state=QUIET,
    layer=None,
    *,
    bus=None,
    ms=40,
    hz=44100,
    mic="chase",
    pits=False,
    bench=False,
):
    bus = bus or CrowdAudio()
    bus.observe(state)
    levels = {name: float(name == layer or layer is None) for name in LAYERS}
    out = np.zeros((round(ms * hz / 1000), 2))
    bus.mix(out, levels, hz, mic, pits, bench)
    return out


def reaction(event, layer, length=28):
    bus = CrowdAudio()
    return np.concatenate(
        [
            block(replace(QUIET, event=event) if not i else QUIET, layer, bus=bus)
            for i in range(length)
        ]
    )


class CrowdTests(unittest.TestCase):
    def test_empty_stand_leaves_only_the_outdoor_track(self):
        for vacant in (replace(FLAG, occupancy=0), replace(FLAG, crowd=0)):
            track = block(vacant, "trackside", ms=375)
            self.assertTrue(track.any())
            np.testing.assert_array_equal(block(vacant, ms=375), track)

    def test_murmur_varies_with_seats_distance_and_direction(self):
        for side in (-1, 1):
            close = block(replace(QUIET, pan=side), "crowd", ms=400)
            near = int(side == 1)
            self.assertGreater(close[:, near].std(), 2 * close[:, 1 - near].std())
        baseline = block(QUIET, "crowd", ms=390).std()
        for sparse in (replace(QUIET, crowd=0.3), replace(QUIET, occupancy=0.2)):
            self.assertLess(block(sparse, "crowd", ms=390).std(), baseline * 0.5)

    def test_starts_passes_and_finishes_rouse_the_crowd(self):
        self.assertFalse(reaction("", "cheers").any())
        for trigger in ("start", "pass", "flyby", "finish"):
            cheers = reaction(trigger, "cheers")
            self.assertGreater(cheers[12000:21000].std(), cheers[:1800].std() * 2)
        self.assertGreater(
            reaction("finish", "claps").std(), reaction("flyby", "claps").std() * 2
        )

    def test_a_crash_is_not_applauded(self):
        self.assertTrue(reaction("crash", "cheers").any())
        self.assertFalse(reaction("crash", "claps").any())

    def test_applause_falls_away_if_game_sends_same_frame(self):
        bus = CrowdAudio()
        first = np.concatenate([block(FLAG, "claps", bus=bus) for _ in range(13)])
        self.assertTrue(first.any())
        # The finishing roar has the longest release. The distant rustle
        # remains under the near claps until their last reflection dies.
        for _ in range(30):
            fading = block(FLAG, "claps", bus=bus, ms=100)
        self.assertLess(fading.std(), first.std() * 0.22)
        for _ in range(55):
            end = block(FLAG, "claps", bus=bus, ms=100)
        self.assertFalse(end.any())
        later = replace(FLAG, key=117)
        self.assertTrue(any(block(later, "claps", bus=bus).any() for _ in range(13)))

    def test_driver_and_pit_box_reduce_the_outside_mix(self):
        rail = block(FLAG, ms=300, mic="trackside")
        self.assertGreater(rail.std(), 2 * block(FLAG, ms=300, mic="cockpit").std())
        self.assertGreater(rail.std(), 2 * block(FLAG, ms=300, pits=True).std())

    def test_rain_and_wind_are_independent_of_the_audience(self):
        air = block(CrowdState(), "trackside", ms=180)
        for weather in (CrowdState(rain=1), CrowdState(wind=1)):
            outside = block(weather, "trackside", ms=180)
            self.assertGreater(outside.std(), air.std() * 1.5)
            self.assertFalse(block(weather, "crowd", ms=180).any())

    def test_only_the_lab_supplies_a_passing_motor(self):
        park = CrowdState(event="flyby")
        real = block(park, "trackside", ms=390)
        lab = block(park, "trackside", ms=390, bench=True)
        self.assertGreater(lab.std(), real.std() * 1.5)
        self.assertGreater(lab[:7800, 0].std(), lab[:7800, 1].std())
        self.assertGreater(lab[-3800:, 1].std(), lab[-3800:, 0].std())

    def test_reproducible_stems_recombine(self):
        def render(layer):
            bus = CrowdAudio()
            return np.concatenate(
                [
                    block(s, layer, bus=bus, ms=100)
                    for s in (QUIET, FLAG, QUIET, QUIET, QUIET, QUIET, QUIET)
                ]
            )

        mix = render(None)
        np.testing.assert_array_equal(mix, render(None))
        np.testing.assert_allclose(mix, sum(render(k) for k in LAYERS), atol=1e-6)

    def test_variable_rate_and_block_length_keep_tail_and_voice_buffers_valid(self):
        for hz in (22050, 44100, 48000, 96000):
            bus = CrowdAudio()
            for ms in (40, 60, 100, 60, 40, 100):
                data = block(FLAG, bus=bus, hz=hz, ms=ms)
                self.assertEqual(data.shape, (round(hz * ms / 1000), 2))
                self.assertTrue(np.isfinite(data).all() and data.any())


class AudienceMixerTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        self.addCleanup(env.stop)
        pg.mixer.quit()
        self.addCleanup(pg.mixer.quit)
        self.car = Car(0, 0, 0)
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None

    def only(self, layer):
        for name in self.motor.levels:
            self.motor.levels[name] = float(layer == name)

    def sample(self, state, **kwargs):
        self.motor.update(self.car, 0, False, crowd=state, **kwargs)
        return self.motor.last_block

    def test_single_frame_reaction_survives_a_full_queue(self):
        self.only("cheers")
        self.assertFalse(self.sample(QUIET).any())
        self.motor.output.get_queue.return_value = object()
        self.assertFalse(self.sample(FLAG).any())
        self.assertFalse(self.sample(QUIET).any())
        self.motor.output.get_queue.return_value = None
        self.assertTrue(self.sample(QUIET).any())
        self.motor.silence()
        self.assertFalse(self.sample(QUIET).any())

    def test_audience_in_box_does_not_leak_into_garage(self):
        self.only("crowd")
        self.assertTrue(self.sample(QUIET, pits=(PitState("queue"),)).any())
        self.assertFalse(self.sample(None, pits=(PitState(),)).any())
        self.assertIsNone(self.motor.crowd)

    def test_race_engine_isolated_only_for_lab(self):
        self.only("exhaust")
        self.assertTrue(self.sample(QUIET).any())
        self.assertFalse(self.sample(QUIET, bench=True).any())
        self.assertFalse(self.motor.voices)
        self.assertTrue(self.sample(None).any())
        self.assertIsNone(self.motor.crowd)

    def test_live_worker_latches_finish_and_stops_on_mute(self):
        self.only("cheers")
        live = LiveAudio(self.motor)
        self.addCleanup(live.close)
        self.assertIsNone(live.local)
        for state in (FLAG, QUIET):
            live.update(self.car, 0, False, listener=Listener("broadcast"), crowd=state)
        deadline = time.monotonic() + 4
        while not live.last_block.any() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(live.last_block.any())
        live.silence()
        self.assertFalse(any(live.scope))
