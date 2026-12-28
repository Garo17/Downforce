"""Disc heat survives the graphics pipe without moving the contact patches."""

import os
import pickle
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
import pygame as pg

from downforce.brakes import Brakes
from downforce.damage import Health
from downforce.geometry import Geometry
from downforce.grand_prix import GrandPrix
from downforce.identity import current
from downforce.practice import Practice
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose, loaded_wheels, transforms
from downforce.scenery import Camera
from downforce.storm import Conditions
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.vehicle import Car


def loaded(pose):
    _, *wheels = transforms(pose)
    loaded_wheels(pose, wheels)
    return np.array(wheels)


class BrakeGlow(unittest.TestCase):
    def test_temperatures_override_legacy_damage_colour_and_survive_replay(self):
        car = Car(50, 40, 0)
        car.vx = 36
        health = Health()
        health.damage["Brakes"] = 0.83
        self.assertTrue(Pose.sample(0, car, health=health).brakes)
        car.brakes = Brakes()
        cold = Pose.sample(0, car, health=health)
        self.assertFalse(cold.brakes)
        self.assertEqual(cold.brake_glow, (0.0,) * 4)
        car.brakes.temperature[:] = [700, 1050, 540, 20]
        hot = Pose.sample(0, car, health=health)
        self.assertEqual(hot.brake_glow, car.brakes.glow)
        car.brakes.temperature[:] = [20.0] * 4
        self.assertGreater(hot.brake_glow[1], hot.brake_glow[0])
        self.assertGreater(hot.brake_glow[0], hot.brake_glow[2])
        self.assertGreater(hot.brake_glow[2], hot.brake_glow[3])
        self.assertEqual(pickle.loads(pickle.dumps(hot)), hot)

    def test_four_heat_levels_keep_spin_camber_wets_and_damaged_hubs(self):
        pose = replace(Pose.sample(0, Car(50, 40, 1.2)), wheel_spin=1.33)
        for cold in (
            pose,
            replace(pose, alignment=Geometry(-220, -150, 600).sample(0.15), wet=True),
            replace(pose, puncture="FL", rear=2),
        ):
            before = loaded(cold)
            np.testing.assert_array_equal(before, loaded(replace(cold, brake_glow=(0.0,) * 4)))
            hot = replace(cold, brake_glow=(1.0, 0.5, 0.0, 0.25))
            after = loaded(hot)
            np.testing.assert_array_equal(after[:, :3], before[:, :3])
            np.testing.assert_array_equal(after[:, 3, :3], before[:, 3, :3])
            packed = after[:, 3, 3]
            np.testing.assert_allclose(packed % 1, before[:, 3, 3] % 1, atol=0.00001)
            np.testing.assert_allclose(np.maximum(0, np.floor(packed) - 1) / 128, hot.brake_glow)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_one_disc_at_a_time_in_six_car_race_and_qualifying(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        renderer = CircuitRenderer(track)
        self.addCleanup(renderer.close)
        dst = pg.Surface((914, 434))
        cam = Camera(track, dst.get_size())
        cam.zoom = 62
        practice = Practice(track)

        def frame(run):
            poses = tuple(Pose.sample(i, c, renderer.terrain) for i, c in enumerate(run.cars))
            renderer.draw(dst, cam, poses, 0, 0, 0.0, current().paint, Conditions.sample(run, 0))
            return pg.surfarray.array3d(dst).astype(np.int16)

        for run in (GrandPrix(practice, 3, 34), TimedRun(practice, 34, qualifying=True)):
            self.assertTrue(all(isinstance(car.brakes, Brakes) for car in run.cars))
            brakes = run.cars[0].brakes
            baseline = frame(run)
            masks = []
            for i in range(4):
                brakes.temperature[i] = 1000.0
                delta = frame(run) - baseline
                brakes.temperature[i] = 20.0
                red = delta[:, :, 0] > 100
                self.assertGreater(red.sum(), 10)
                self.assertTrue(all(not (red & other).any() for other in masks))
                masks.append(red)
            self.assertLess(np.abs(frame(run) - baseline).mean(), 0.005)
