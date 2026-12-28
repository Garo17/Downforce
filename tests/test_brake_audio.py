"""Use the race mixer with only the brake fader open."""

import unittest
from dataclasses import replace
from math import tau
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace

import numpy as np

from downforce.brakes import Brakes
from downforce.damage import Health
from downforce.road_audio import Chassis
from downforce.vehicle import Car
from downforce.wheel_data import Condition, Wheel, conditions, driving_conditions

STOP = Wheel(speed=32, brake=0.72, longitudinal=-0.8)
LEVELS = {"tyres": 0, "brakes": 1, "suspension": 0}


def render(state, wheels=(STOP,) * 4, hz=44100, voice=None, levels=LEVELS):
    return (voice or Chassis(11)).render(
        wheels, state, levels, "cockpit", 1, hz // 5, hz
    )


class BrakeAudioTests(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)
        self.car.brakes = Brakes()

    def snapshot(self):
        return driving_conditions((self.car,))[self.car]

    def test_timed_drive_and_gp_snapshots_survive_repairs_and_worker_transfer(self):
        car, other = self.car, Car(1, 0, 0)
        run = SimpleNamespace(cars=[car, other])
        car.brakes.temperature[2] = 730
        car.brakes.crack[2] = 0.65
        car.brakes.refresh()
        timed = conditions(run, [0, 1])
        self.assertEqual(timed, driving_conditions(run.cars))
        self.assertEqual(timed[other], Condition())
        run.health = [Health(), Health()]
        run.health[0].damage["Brakes"] = car.brakes.damage
        state = conditions(run, [0])[car]
        self.assertEqual(state, timed[car])  # no second, car-wide crack
        packed = ForkingPickler.dumps(state)
        run.health[0].service(car, ["Brakes"], False, 1)
        self.assertEqual(ForkingPickler.loads(packed), state)
        self.assertEqual(state.rotors.crack[2], 0.65)
        self.assertGreater(state.rotors.fade[2], 0)
        self.assertEqual(conditions(run, [0])[car].rotors.crack[2], 0)
        run.health[0].damage["Brakes"] = 0.72
        self.assertEqual(conditions(run, [0])[car].brakes, 0.72)

    def test_material_heat_and_disc_thinning_change_the_resonant_frequency(self):
        def pitch(material, heat=30, wear=0.0):
            self.car.brakes = Brakes(material)
            self.car.brakes.temperature[0] = heat
            self.car.brakes.disc_wear[0] = wear
            self.car.brakes.refresh()
            left, _ = render(self.snapshot(), (STOP,) + (Wheel(),) * 3)
            return np.argmax(abs(np.fft.rfft(left * np.hanning(len(left))))) * 5

        iron = pitch("Iron")
        self.assertLess(iron, pitch("Steel"))
        self.assertLess(pitch("Steel"), pitch("Carbon"))
        self.assertLess(pitch("Iron", heat=540), iron - 50)
        self.assertLess(pitch("Iron", wear=0.8), iron - 100)

    def test_each_brake_reading_affects_only_its_own_side(self):
        base = render(self.snapshot())
        changes = {
            "temperature": 725,
            "rim": 160,
            "disc_wear": 0.8,
            "pad_wear": 0.8,
            "crack": 0.8,
            "fade": 0.6,
        }
        for i in range(4):
            for field, value in changes.items():
                with self.subTest(corner=i, field=field):
                    self.car.brakes = Brakes()
                    getattr(self.car.brakes, field)[i] = value
                    change = render(self.snapshot()) - base
                    self.assertGreater(change[i % 2].std(), 0.01)
                    np.testing.assert_allclose(
                        change[1 - i % 2], 0.32 * change[i % 2], atol=1e-7
                    )

    def test_crack_strikes_once_per_turn_across_blocks(self):
        clean = self.snapshot()
        self.car.brakes.crack[0] = 0.9
        cracked = self.snapshot()
        for turns in (10, 20):
            wheels = (replace(STOP, speed=tau * 0.306 * turns),) * 4
            a, b = Chassis(7), Chassis(7)
            strikes = np.hstack(
                [
                    render(cracked, wheels, voice=a) - render(clean, wheels, voice=b)
                    for _ in range(5)
                ]
            )[0]
            power = abs(np.fft.rfft(strikes**2))
            self.assertEqual(np.argmax(power[1:]) + 1, turns)

    def test_locked_stationary_released_and_muted_brakes_are_quiet(self):
        self.car.brakes.crack[1] = 0.9
        self.car.brakes.pad_wear[1] = 0.9
        state = self.snapshot()
        for hz in (22050, 44100, 48000, 96000):
            self.assertTrue(render(state, hz=hz).any())
            self.assertFalse(render(state, hz=hz, levels=dict(LEVELS, brakes=0)).any())
            for wheel in (
                replace(STOP, speed=0),
                replace(STOP, brake=0),
                replace(STOP, longitudinal=-1.5),
            ):
                self.assertFalse(render(state, (wheel,) * 4, hz).any())
