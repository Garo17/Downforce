"""Road dirt and the removable visor layer in the 1989 race and render paths."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.cockpit import Cockpit, panel_1989
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.scene3d import Pose
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car
from downforce.visor import CLEAR, PINCH, RELEASE, Visor
from downforce.visor_film import _peel, _sheet


class VisorFilmTests(unittest.TestCase):
    def test_exposure_and_hand_availability(self):
        track = SimpleNamespace(surface_at=lambda x, y: 1)
        for car in (Car(0, 0, 0), Car1989(0, 0, 0, number=9)):
            car.step(DT, 0, 0, 0, track)
            self.assertEqual(car.visor, CLEAR)
            car.gear, car.vx = 3, 31
            car.step(DT, 0, 0, 0, track)
            self.assertEqual(car.visor.visible, isinstance(car, Car1989))
        dry = CLEAR.advance(car, DT, 31, 100, 0, 0)
        wet = CLEAR.advance(car, DT, 31, 100, 1, 0)
        self.assertGreater(wet.dirt, dry.dirt)
        self.assertLess(wet.rubber, dry.rubber)
        car.pickup = (0.2, 0, 0, 0)
        self.assertGreater(CLEAR.advance(car, DT, 31, 100, 0, 0).rubber, dry.rubber)
        car._contacts = [(0,) * 6 + (True,)] * 4
        self.assertGreater(CLEAR.advance(car, DT, 31, 100, 0, 0).dirt, dry.dirt)
        due = Visor(0.92, 0.83)
        self.assertFalse(due.advance(car, DT, 31, 0.2, 0, 0.6).phase)
        for attr, block in (
            ("steering", -0.07),
            ("yaw_rate", 0.3),
            ("_lat_g", 1.2),
            ("lever_shift", True),
            ("_paddle_shifts", (None, True)),
            ("_shift_time", 0.05),
        ):
            old = getattr(car, attr)
            setattr(car, attr, block)
            self.assertFalse(due.advance(car, DT, 31, 0.2, 0, 0).phase, attr)
            setattr(car, attr, old)
        self.assertGreater(due.advance(car, DT, 31, 0.2, 0, 0).phase, 0)

    def test_pull_clears_only_the_visor_and_does_not_change_physics(self):
        track = SimpleNamespace(surface_at=lambda x, y: 1)
        for number in (9, 11):
            car, other = (Car1989(0, 0, 0, number=number) for _ in range(2))
            car.visor = Visor(1, 1)
            for c in (car, other):
                c.gear, c.vx = 4, 36
            seen = []
            for _ in range(160):
                for c in (car, other):
                    c.step(DT, 0.3, 0, 0, track)
                seen.append(car.visor)
            self.assertEqual(
                (car.x, car.vx, car.gear, car.grime), (other.x, other.vx, other.gear, other.grime)
            )
            self.assertTrue(all(v.dirt == v.rubber == 1 for v in seen if 0 < v.phase < RELEASE))
            self.assertTrue(any(PINCH < v.phase < RELEASE for v in seen))
            self.assertEqual((car.visor.layer, car.visor.phase), (1, 0))
            self.assertTrue(0 < car.visor.dirt < 0.02 and 0 < car.visor.rubber < 0.02)

    def test_bare_head_and_rear_camera_have_no_film(self):
        car = Car1989(0, 0, 0)
        car.visor = Visor(0.8, 0.9, 0.4)
        cam = SimpleNamespace(panel_1989=panel_1989(car, 0))
        p = Pose.sample(0, car)
        self.assertFalse(p.tearoff)
        self.assertIsNone(Cockpit(cam, [p], 0, (1280, 768)).visor)
        helmet = replace(p, sigma_helmet=True)
        self.assertEqual(Cockpit(cam, [helmet], 0, (1280, 768)).tearoff, 0.4)
        rear = Cockpit(cam, [helmet], 0, (768, 160), rear=True)
        self.assertIsNone(getattr(rear, "visor", None))
        self.assertFalse(replace(helmet, vacant=True).tearoff)

    def test_resume_between_pinch_and_release_and_load_an_older_checkpoint(self):
        practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        gp, twin = (GrandPrix(practice, 3, 9, era=EraGrid(1989, False)) for _ in range(2))
        gp.countdown = 0
        gp.cars[2].visor = Visor(0.9, 0.8, 0.45, 2)
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        restore(twin, data)
        self.assertEqual(twin.cars[2].visor, gp.cars[2].visor)
        for _ in range(32):
            gp.step()
            twin.step()
        airborne = twin.cars[2].visor
        self.assertEqual((airborne.discarded_dirt, airborne.discarded_rubber), (0.9, 0.8))
        self.assertLess(airborne.dirt, 0.01)
        restore(twin, json.loads(json.dumps(snapshot(gp))))
        for _ in range(66):
            gp.step()
            twin.step()
        self.assertEqual(twin.cars[2].visor.layer, 3)
        self.assertEqual([c.visor for c in gp.cars], [c.visor for c in twin.cars])
        before = snapshot(twin)
        data["visors"][1][2] = 1.01
        with self.assertRaises(ValueError):
            restore(twin, data)
        self.assertEqual(before, snapshot(twin))
        del data["visors"]
        restore(twin, data)
        self.assertEqual([c.visor for c in twin.cars], [CLEAR] * 6)

    def test_peeling_conserves_film_length_and_material_coordinates(self):
        for shell in range(3):
            original = _sheet(shell)
            lengths = np.linalg.norm(np.diff(original[:, :, :3], axis=1), axis=2)
            for t in np.linspace(PINCH, 0.99, 16):
                strip = _peel(shell, t)
                np.testing.assert_array_equal(strip[:, :, 3:], original[:, :, 3:])
                moved = np.linalg.norm(np.diff(strip[:, :, :3], axis=1), axis=2)
                np.testing.assert_allclose(moved, lengths, atol=0.000001)
