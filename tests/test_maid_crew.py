"""Studio props and motion checks for Wren Maid Service."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from downforce import crew_rig, graphics, maid_rig
from downforce.constructors_1989 import NAVY
from downforce.crew_mesh import ROLES
from downforce.crew_motion import WheelChange, crew
from downforce.pit3d import PitView, Work
from tools.preview_maid_crew import lineup


class MaidCrewTests(unittest.TestCase):
    def test_four_roles_fit_the_shared_skeleton_with_a_separate_dress(self):
        for role in ROLES:
            expected = crew_rig.rig(role, NAVY, pit=True).keys() | {"skirt"}
            for variant in (None, "alternate"):
                with self.subTest(role=role, variant=variant):
                    rig = maid_rig.rig(role, NAVY, variant=variant)
                    self.assertIs(rig, maid_rig.rig(role, NAVY, variant=variant))
                    self.assertEqual(rig.keys(), expected)
                    for vertices in rig.values():
                        self.assertFalse(vertices.flags.writeable)
                        self.assertGreater(len(vertices), 0)
                        self.assertEqual(len(vertices) % 3, 0)
                        self.assertEqual(vertices.shape[1], 10)
                        self.assertTrue(np.isfinite(vertices).all())
                        np.testing.assert_allclose(
                            np.linalg.norm(vertices[:, 3:6], axis=1), 1, atol=1e-5
                        )

    def test_lineup_has_full_size_tools_and_the_carriers_silver_service(self):
        groups = lineup()
        self.assertEqual(len(groups), 4)
        for name, (_, parts) in groups.items():
            with self.subTest(role=name):
                self.assertTrue(1.56 < parts["head"][:, 2].max() < 1.75)
                # The lowest fold ends near the knee even when a foot is forward.
                shin = crew_rig.SHIN * maid_rig.SIZE.leg
                self.assertAlmostEqual(parts["skirt"][:, 2].min(), shin, delta=0.08)
                for side in ("left", "right"):
                    self.assertAlmostEqual(parts[side + "_shoe"][:, 2].min(), 0)
        props = groups["Tyre carrier"][1]
        self.assertGreater(np.ptp(props["Rear slick"][:, 2]), 0.65)
        self.assertGreater(props["Centre nut"][:, 2].min(), props["Silver tray"][:, 2].min())
        self.assertGreater(props["Linen napkin"][:, 2].max(), props["Silver tray"][:, 2].min())

    def test_preview_is_explicit_and_only_uses_the_players_stall(self):
        gp = SimpleNamespace(
            teams=("Wren Racing", "Redstone GP"),
            pits=SimpleNamespace(visits=(True,) * 4),
        )
        with (
            patch.object(Work, "sample") as sample,
            patch.object(graphics, "crew_choice", return_value="catgirls"),
        ):
            for extended in (False, True):
                sample.return_value = SimpleNamespace(extended=extended, x=0, phase="service")
                for focus in range(4):
                    view = PitView(gp, focus, 0, (914, 434), maids=True)
                    self.assertEqual(view.maids, focus < 2)
                    self.assertFalse(view.schoolgirls or view.catgirls)
                    self.assertEqual(view.crew89, extended)
                self.assertTrue(PitView(gp, 0, 0, (914, 434)).catgirls)

    def test_hems_follow_the_crouch_and_leave_the_grips_unchanged(self):
        for phase in (-0.09, 0.08, 0.16, 0.25, 0.42, 0.63, 0.83, 0.92, 1.05):
            with self.subTest(phase=phase):
                change = WheelChange(phase)
                existing = {p.name: p for p in crew(change, NAVY, True, True, schoolgirls=True)}
                maids = {p.name: p for p in crew(change, NAVY, True, True, maids=True)}
                dresses = {name for name in maids if name.endswith("/skirt")}
                self.assertEqual(len(dresses), 15)
                self.assertEqual(maids.keys() - dresses, existing.keys())
                for name in dresses:
                    dress = maids[name]
                    self.assertIn("maids", dress.key)
                    self.assertGreater(np.linalg.det(dress.model[:3, :3]), 0)
                    floor = dress.vertices[:, :3] @ dress.model[2, :3] + dress.model[2, 3]
                    self.assertGreater(floor.min(), 0.01)
                for name, part in existing.items():
                    if name.endswith(("_hand", "Paddle", "Socket", "Lever")):
                        np.testing.assert_array_equal(part.model, maids[name].model)
