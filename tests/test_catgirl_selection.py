"""Opt-in selection through the shared pit choreography and export."""

import os
import unittest
from itertools import islice
from types import SimpleNamespace
from unittest.mock import ANY, Mock, patch

import numpy as np

from downforce import catgirl_rig, crew_rig, graphics
from downforce.car_1989_mesh import NAVY
from downforce.crew_mesh import ROLES
from downforce.crew_motion import WheelChange, crew
from downforce.pit3d import PitBox, PitView, Work
from downforce.pit_compact import Corner
from tests.test_crew_glb_animation import _export
from tools import animate_pit_crew
from tools.preview_catgirl_crew import lineup


class CatgirlSelectionTests(unittest.TestCase):
    def test_models_are_petite_rigid_parts_with_ears_and_mirrored_tails(self):
        for role in ROLES:
            standard = crew_rig.rig(role, NAVY, pit=True)
            tails = []
            for variant in (None, "alternate"):
                with self.subTest(role=role, variant=variant):
                    rig = catgirl_rig.rig(role, NAVY, variant=variant)
                    self.assertEqual(list(rig), list(standard))
                    self.assertIs(rig, catgirl_rig.rig(role, NAVY, variant=variant))
                    for mesh in rig.values():
                        self.assertFalse(mesh.flags.writeable)
                        self.assertEqual(mesh.shape[1], 10)
                        self.assertTrue(len(mesh) and len(mesh) % 3 == 0)
                        self.assertTrue(np.isfinite(mesh).all())
                        normals = np.linalg.norm(mesh[:, 3:6], axis=1)
                        np.testing.assert_allclose(normals, 1.0, atol=1e-5)
                    # The ears rise above the scalp on both sides. The tail
                    # curls behind the waist and reverses for the opposite bay.
                    head = rig["head"]
                    ears = head[head[:, 2] > 0.275, 0]
                    self.assertTrue((ears < -0.09).any())
                    self.assertTrue((ears > 0.09).any())
                    torso = rig["torso"]
                    shoulders = torso[(torso[:, 1] >= 0) & (torso[:, 2] > 0.32), 0]
                    self.assertLess(np.ptp(shoulders), 0.36)
                    tail = torso[torso[:, 1] < -0.18, :3]
                    self.assertGreater(abs(tail[:, 0]).max(), 0.29)
                    self.assertEqual(tail[:, 0].mean() < 0, (role == "gun") != bool(variant))
                    tails.append(tail)
            if len(tails) == 2:
                with self.subTest(role=role):
                    np.testing.assert_array_equal(
                        np.unique(tails[0], axis=0),
                        np.unique(tails[1] * (-1, 1, 1), axis=0),
                    )

    def test_option_lowers_all_workers_and_keeps_the_equipment_in_place(self):
        for phase in (-0.07, 0.31, 0.69, 1.05):
            with self.subTest(phase=phase):
                change = WheelChange(phase)
                normal = {part.name: part for part in crew(change, NAVY, True, True)}
                cats = {part.name: part for part in crew(change, NAVY, True, True, catgirls=True)}
                self.assertEqual(cats.keys(), normal.keys())
                normal_keys = {part.key for part in normal.values()}
                heads = [part for name, part in cats.items() if name.endswith("/head")]
                self.assertEqual(len(heads), 15)
                self.assertEqual({part.key[0] for part in heads}, set(ROLES))
                for part in heads:
                    expected = catgirl_rig.rig(part.key[0], NAVY, variant=part.key[-2])
                    self.assertIs(part.vertices, expected["head"])
                    self.assertLess(part.model[2, 3], normal[part.name].model[2, 3] - 0.05)
                for name, part in cats.items():
                    if "catgirls" in part.key:
                        self.assertNotIn(part.key, normal_keys)
                    else:
                        self.assertIs(part.vertices, normal[name].vertices)
                        self.assertEqual(part.key, normal[name].key)
                        if "/Hose " not in name:
                            np.testing.assert_array_equal(part.model, normal[name].model)
                trigger = "FL gun/left_hand"
                palm = cats[trigger].model[:, 3]
                forearm = cats["FL gun/left_forearm"].model
                np.testing.assert_allclose(palm, normal[trigger].model[:, 3], atol=1e-6)
                np.testing.assert_allclose(
                    forearm @ (0, crew_rig.FOREARM * catgirl_rig.SIZE.arm, 0, 1),
                    palm,
                    atol=1e-6,
                )
                inlet = "FL gun/Hose 00"
                np.testing.assert_array_equal(cats[inlet].model[:, 3], normal[inlet].model[:, 3])

    def test_compact_pit_uses_the_petite_wheel_worker(self):
        corner = Corner(0, 0.25)

        def head(crew):
            parts = corner.worker((NAVY, True, crew), None, None, None)
            return next(part for part in parts if part.name == "FL gun/head")

        normal, cat = head("standard"), head("catgirls")
        self.assertIs(cat.vertices, catgirl_rig.rig("gun", NAVY)["head"])
        self.assertLess(cat.model[2, 3], normal.model[2, 3] - 0.05)

    def test_view_selects_catgirls_only_for_the_players_cars_in_both_pit_views(self):
        gp = SimpleNamespace(
            teams=("Redstone GP", "Wren Racing", "Ecurie Nord"),
            pits=SimpleNamespace(visits=(True, True, True, True, True, True)),
        )
        size = (914, 434)
        with (
            patch.object(Work, "sample") as sample,
            patch.object(graphics, "pit_crew", None),
            patch.dict(os.environ),
        ):
            for extended in (False, True):
                sample.return_value = SimpleNamespace(extended=extended, x=0, phase="service")
                for focus in range(6):
                    with self.subTest(extended=extended, car=focus + 7):
                        player = focus < 2
                        os.environ.pop("DOWNFORCE_PIT_CREW", None)
                        self.assertFalse(PitView(gp, focus, 0, size).catgirls)
                        explicit = PitView(gp, focus, 0, size, catgirls=True)
                        self.assertEqual(explicit.catgirls, player)
                        self.assertEqual(explicit.crew89, extended)
                        os.environ["DOWNFORCE_PIT_CREW"] = "catgirls"
                        self.assertEqual(PitView(gp, focus, 0, size).catgirls, player)
                        self.assertFalse(PitView(gp, focus, 0, size, catgirls=False).catgirls)

    def test_pit_box_passes_the_views_selection_to_the_crew(self):
        car = SimpleNamespace(vintage=True, puncture=None, number=7, elapsed=0)
        view = SimpleNamespace(box=SimpleNamespace(tyre=None, car=car), catgirls=True, wren=True)
        change = WheelChange(0.5)
        box = PitBox(Mock())
        with (
            patch("downforce.pit_background.background", return_value=()),
            patch("downforce.pit_traffic.traffic", return_value=()),
            patch("downforce.pit3d.crew", return_value=()) as draw_crew,
        ):
            list(box._crew89(view, NAVY, change, [], ()))
        draw_crew.assert_called_once_with(
            change, NAVY, True, True, False, None, 7, attention=ANY, catgirls=True
        )

    def test_animated_export_saves_the_petite_head_motion(self):
        vertices = catgirl_rig.rig("chief", NAVY)["head"]
        default = next(animate_pit_crew.frames())
        stride = 8
        alternative, later = islice(animate_pit_crew.frames(catgirls=True), 0, stride + 1, stride)
        self.assertEqual(default.keys(), alternative.keys())
        self.assertIsNot(default["Chief/head"][0], vertices)
        self.assertIs(alternative["Chief/head"][0], vertices)
        self.assertLess(alternative["Chief/head"][1][2, 3], default["Chief/head"][1][2, 3] - 0.12)
        np.testing.assert_array_equal(default["Chief/Paddle"][1], alternative["Chief/Paddle"][1])

        samples = [{"Chief/head": frame["Chief/head"]} for frame in (alternative, later)]
        scene, read = _export(samples, fps=animate_pit_crew.FPS / stride)
        chief, head = scene["nodes"]
        self.assertEqual((chief["name"], head["name"]), ("Chief", "head"))
        attributes = scene["meshes"][head["mesh"]]["primitives"][0]["attributes"]
        self.assertAlmostEqual(read(attributes["POSITION"])[:, 1].max(), vertices[:, 2].max())
        clip = scene["animations"][0]
        translation = next(
            channel
            for channel in clip["channels"]
            if channel["target"] == {"node": 1, "path": "translation"}
        )
        track = clip["samplers"][translation["sampler"]]
        expected = [frame["Chief/head"][1][[0, 2, 1], 3] for frame in samples]
        np.testing.assert_allclose(read(track["output"]), expected)
        self.assertEqual(animate_pit_crew.OUTPUT.parent.name, "Pit crew v9")
        self.assertEqual(animate_pit_crew.CATGIRLS_OUTPUT.parent.name, "Catgirls")

    def test_studio_lineup_keeps_the_shorter_models_alongside_their_tools(self):
        groups = lineup()
        equipment = {
            "Wheel gunner": "Wheel gun",
            "Crew chief": "Brake board",
            "Tyre carrier": "Rear slick",
            "Front jack": "Trolley",
        }
        self.assertEqual(groups.keys(), equipment.keys())
        for role, (_, parts) in groups.items():
            with self.subTest(role=role):
                self.assertTrue(1.60 < parts["head"][:, 2].max() < 1.73)
                self.assertIn(equipment[role], parts)
                for side in ("left", "right"):
                    self.assertAlmostEqual(parts[side + "_shoe"][:, 2].min(), 0)
