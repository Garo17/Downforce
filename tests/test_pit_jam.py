"""The two pit layouts share the same failed socket and tool hand-off."""

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from downforce import pit_jam, wheel_jam
from downforce.adelaide_1989 import Car1989
from downforce.grand_prix import GrandPrix
from downforce.pit3d import PitBox, PitView
from downforce.practice import Practice
from downforce.scene3d import WHEEL_NAMES
from downforce.stint import WET
from downforce.strategy import Stop, Visit
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car


class JamVisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def prepare(self, year):
        self.gp = GrandPrix(self.practice, 5, 1967, era=EraGrid(year, False), weather="dry")
        if year == 1989:
            self.gp.cars[0].wing = Car1989.wing
        self.job = Visit(Stop(1, WET, 0), 0, 0, 7, 0, 0, 0, 0, phase="service",
                         progress=wheel_jam.LOOSEN_FRACTION)
        self.gp.pits.visits[0] = self.job
        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = lambda data, dynamic=False: (
            (object(), object(), Mock()) if dynamic else object()
        )
        self.box = PitBox(gpu)

    def view(self, corner, phase, progress, **options):
        reading = wheel_jam.Reading(corner, phase, progress, True)
        with patch.object(wheel_jam, "reading", return_value=reading):
            return PitView(self.gp, 0, 0, (914, 434), **options)

    def sample(self, view):
        with patch.object(self.box, "_draw_part", wraps=self.box._draw_part) as draw:
            parts = list(self.box.parts(view, 0))
        self.hubs = np.array([model[:3, 3] for _, model in parts[2:6]])
        np.testing.assert_allclose(self.hubs[:, 0], [Car.FRONT]*2 + [-Car.REAR]*2, atol=1e-5)
        np.testing.assert_allclose(abs(self.hubs[:, 1]), Car.HALF_TRACK, atol=1e-5)
        return {p.name: p.model for call in draw.call_args_list for p in call.args}

    def test_retry_only_moves_the_failed_corner_and_never_unseats_the_nut(self):
        for year in (1967, 1989):
            self.prepare(year)
            for corner in WHEEL_NAMES:
                with self.subTest(year=year, corner=corner):
                    a = self.sample(self.view(corner, "retry", 0.25))
                    b = self.sample(self.view(corner, "retry", 0.73))
                    for label in WHEEL_NAMES:
                        key = label + " gun/Socket"
                        travel = np.linalg.norm(a[key][:3, 3] - b[key][:3, 3])
                        if label == corner:
                            self.assertGreater(travel, 0.25)
                        else:
                            self.assertAlmostEqual(travel, 0)
                    if year == 1989:
                        nut = corner + " centre lock"
                        np.testing.assert_allclose(a[nut], b[nut])

    def test_both_wrenches_exchange_hands_at_the_same_point_after_seek(self):
        for year in (1967, 1989):
            self.prepare(year)
            for corner, option in zip(WHEEL_NAMES, ({}, {"maids": True}, {"catgirls": True},
                                                     {"schoolgirls": True}), strict=True):
                with self.subTest(year=year, corner=corner):
                    gun, runner = corner + " gun/", corner + " runner/"
                    after = self.sample(self.view(corner, "fetch", 0.86, **option))
                    before = self.sample(self.view(corner, "fetch", 0.82, **option))
                    np.testing.assert_allclose(before[runner + "Backup sleeve"],
                                               after[gun + "Backup sleeve"], atol=1e-6)
                    np.testing.assert_allclose(before[gun + "Socket"],
                                               after[runner + "Wrench"], atol=1e-6)
                    for hand in ("left_hand", "right_hand"):
                        for role in (gun, runner):
                            np.testing.assert_allclose(before[role + hand][:3, 3],
                                                       after[role + hand][:3, 3], atol=1e-6)
                    resumed = self.sample(self.view(corner, "fetch", 0.86, **option))
                    np.testing.assert_array_equal(after[runner + "torso"], resumed[runner + "torso"])

    def test_runner_reaches_every_corner_from_behind_the_tool_wall(self):
        for year in (1967, 1989):
            self.prepare(year)
            for corner in WHEEL_NAMES:
                for t in np.linspace(0, 1, 21):
                    view = self.view(corner, "fetch", t)
                    frame, _, _ = pit_jam._route(view, t)
                    if not t:
                        self.assertLess(frame[1, 3], -8)
                    clip = view.matrix @ frame @ (0, 0, 1, 1)
                    self.assertLess(max(abs(clip[:2])), 1, (year, corner, t))

    def test_release_lowers_jacks_and_does_not_draw_the_ordered_set(self):
        for year in (1967, 1989):
            self.prepare(year)
            self.job.jam = wheel_jam.Jam("FR", True, decision="release")
            self.job.progress = 0.95
            for t in (0.0, 0.5, 1.0):
                view = self.view("FR", "release", t)
                self.assertFalse(view.box.car.wet)
                self.assertIsNone(view.box.tyre)
                self.sample(view)
                self.assertFalse(any(k[0] in ("spare", "compact tyre") for k in self.box.models))
                if not t:
                    start = self.hubs.copy()
            # Transferring the weight to the tyres also compresses the contact patch.
            drop = 0.055 + np.array(view.box.car.deflection)
            np.testing.assert_allclose(start[:, 2] - self.hubs[:, 2], drop, atol=1e-5)
