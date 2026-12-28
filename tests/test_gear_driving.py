"""Cross-check the driver, mixer and damage system against the fitted box."""

import unittest
from dataclasses import replace
from pathlib import Path

from downforce.audio_stream import _Reading
from downforce.gear_setup import GearSetup, factory, preset, preview
from downforce.grand_prix import GrandPrix
from downforce.neural import Driver
from downforce.practice import Practice
from downforce.track import Track
from downforce.vehicle import Car
from tests.test_drivetrain_audio import block, peak

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


class GearDriving(unittest.TestCase):
    def test_shift_window_tracks_ratio_and_prevents_hunting(self):
        for n in (4, 5, 6):
            for final in (270, 330, 460):
                car = Car(0, 0, 0)
                car.fit_gears(replace(factory(n), final=final))
                for k, speed in enumerate(car.gear_setup.speeds, 1):
                    car._shift_time = 0
                    car.vx = 0.99 * speed
                    Driver.shift_for_speed(car, car.speed)
                    self.assertEqual(car.gear, min(k + 1, n))
                    car._shift_time = 0
                    car.vx = 0.83 * speed
                    Driver.shift_for_speed(car, car.speed)
                    self.assertEqual(car.gear, min(k + 1, n))
                for k in reversed(range(1, n)):
                    car._shift_time = 0
                    car.vx = 0.6 * car.REDLINE_SPEED[k]
                    Driver.shift_for_speed(car, car.speed)
                    self.assertEqual(car.gear, k)
                self.assertEqual(car.gear_wear, 0)

    def test_late_gear_audio_uses_the_fitted_ratio_and_paddle_cut(self):
        car = Car(0, 0, 0)
        car.fit_gears(replace(factory(6), paddles=True, final=417))
        car.gear, car.vx = 6, 40
        car.rpm = car.REDLINE_RPM * car.speed / car.REDLINE_SPEED[6]
        frozen = _Reading.capture(car)
        self.assertEqual(frozen.SHIFT_TIME, 0.055)
        for source in (car, frozen):
            mesh, clutch, _ = block(source, ms=250)
            self.assertAlmostEqual(peak(mesh, 44100), car.rpm * 24 / 60, delta=5)
            self.assertFalse(clutch.any())

    def test_plotted_torque_matches_full_throttle_shaft_force(self):
        car = Car(0, 0, 0)
        setup = replace(factory(6), final=410)
        car.fit_gears(setup)
        for i, top in enumerate(setup.speeds):
            car.gear, car.rpm = i + 1, 8400
            force = car._drive(1 / 120, 0.8 * top, 1.0)
            torque, acceleration = preview(setup, i, 8400)
            self.assertAlmostEqual(force * 0.33, torque)
            self.assertAlmostEqual(
                (force - 0.52 * (0.8 * top) ** 2 - 105) / car.MASS, acceleration
            )

    def test_preset_uses_the_actual_circuit(self):
        gold = Track(ASSETS / "Goldstone.png")
        park = Track(ASSETS / "Aleph_Park.png")
        for count in (4, 5, 6):
            a, b = preset(gold, count), preset(park, count)
            self.assertEqual(len(a.ratios), count)
            self.assertGreater(a.speeds[-1], b.speeds[-1])

    def test_transmission_service_and_failure(self):
        practice = Practice(Track(ASSETS / "Goldstone.png"))
        practice.run()
        pair = factory(4), GearSetup(final=400)
        gp = GrandPrix(practice, 3, 1967, gear_setup=pair)
        car = gp.cars[0]
        car.gear_wear = 0.72
        gp.reliability.advance([0])
        self.assertTrue(gp.health[0].urgent)
        self.assertIn("Gearbox", gp.reliability.log[-1][-1])
        gp.health[0].service(car, ("Clutch",), False, 1)
        self.assertEqual(car.gear_wear, 0.72)
        gp.health[0].service(car, ("Gearbox",), False, 1)
        self.assertEqual(car.gear_wear, 0)
        self.assertEqual(car.gear_setup, pair[0])
        car.gear_wear = 1
        gp.reliability.advance([0])
        self.assertEqual(gp.reasons[0], "Gearbox failure")
        self.assertNotIn(0, gp.race.active)
        safe = GrandPrix(practice, 3, 1967, gear_setup=pair, reliability="off")
        self.assertTrue(all(not c.gear_failures for c in safe.cars))
