"""Handover of the wheel between the 1989 handlers and gun operator."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.car_mesh import _Mesh
from downforce.crew_motion import (
    _LOOSEN,
    _TIGHTEN,
    WHEEL_NAMES,
    WheelChange,
    _at,
    _gun,
    crew,
)
from downforce.pit_apron import _wheel_station
from downforce.pit_carrier import carrier
from downforce.scene3d import tyre_half_width
from downforce.vehicle import Car


class TyreSupportTests(unittest.TestCase):
    def test_all_four_right_knees_land_on_the_ribbed_mats(self):
        for phase in (0.16, 0.84):
            frame = {part.name: part for part in crew(WheelChange(phase), NAVY, True, True)}
            for i, corner in enumerate(WHEEL_NAMES):
                station = _Mesh()
                _wheel_station(station, Car.FRONT if i < 2 else -Car.REAR, 1 if i % 2 else -1)
                vertices = station.finish()[:, :3]
                ribs = vertices[vertices[:, 2] == vertices[:, 2].max()]
                shin = frame[corner + " gun/right_shin"]
                points = shin.vertices[:, :3] @ shin.model[:3, :3].T + shin.model[:3, 3]
                knee = points[points[:, 2].argmin()]
                # The pad is centred under the knee, clear of the tread and the planted boot.
                centre = (ribs.min(axis=0) + ribs.max(axis=0)) / 2
                np.testing.assert_allclose(knee[:2], centre[:2], atol=0.025)
                self.assertLess(abs(knee[2] - centre[2]), 0.005)

    def test_opposite_handlers_steady_the_tread_through_both_gun_strokes(self):
        for i in range(4):
            width = tyre_half_width(i < 2, True)
            for fresh, strike in ((False, _LOOSEN[i]), (True, _TIGHTEN[i])):
                arm = "right_" if fresh == (i in (0, 3)) else "left_"
                for flat in (False,) if fresh else (False, True):
                    radius = (0.306 if i < 2 else 0.344) * (0.67 if flat else 1)
                    for phase in (strike, strike + 0.02):
                        local = WheelChange(phase).corner(i)
                        centre = (0, -Car.HALF_TRACK, radius + local.lift)
                        parts = carrier(i, (NAVY, True), _at(0, 0), local, flat, fresh)
                        bones = {p.name.partition("/")[2]: p for p in parts}
                        # The curled fingers touch the top of the stationary
                        # wheel, with the cuff outside the wide rear sidewall.
                        for bone in ("hand", "forearm"):
                            part = bones[arm + bone]
                            m = part.model
                            xyz = part.vertices[:, :3] @ m[:3, :3].T + m[:3, 3] - centre
                            radial = np.hypot(xyz[:, 0], xyz[:, 2]) - radius
                            gap = np.maximum(radial, abs(xyz[:, 1]) - width).min()
                            self.assertGreater(gap, -0.002)
                            if bone == "hand":
                                self.assertLess(gap, 0.002)
                                self.assertGreater(m[2, 3] - centre[2], radius * 0.85)

    def test_kneeling_gunner_makes_room_for_each_handler(self):
        for i in range(4):
            strokes = []
            for strike in (_LOOSEN[i], _TIGHTEN[i]):
                parts = _gun(i, (NAVY, True), _at(0, 0), WheelChange(strike), True, False)
                strokes.append({p.name.partition("/")[2]: p.model[:3, 3] for p in parts})
            old, new = strokes
            direction = 1 if i in (0, 3) else -1
            self.assertGreater((new["torso"][0] - old["torso"][0]) * direction, 0.07)
            for mark in ("left_shoe", "right_shin", "right_shoe", "Socket"):
                np.testing.assert_allclose(old[mark], new[mark], atol=1e-6)
