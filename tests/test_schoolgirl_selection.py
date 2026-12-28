"""The Wren School Motor Club is an opt-in crew and export variant."""

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, Mock, patch

import numpy as np

from downforce import crew_rig, graphics, schoolgirl_rig
from downforce.car_1989_mesh import NAVY, team_for
from downforce.crew_motion import WheelChange, crew
from downforce.pit3d import PitBox, PitView, Work
from tools import animate_pit_crew, film_pit_crew


class SchoolgirlSelectionTests(unittest.TestCase):
    def test_view_selects_schoolgirls_only_for_the_players_cars_in_both_pit_views(self):
        gp = SimpleNamespace(
            teams=("Redstone GP", "Wren Racing", "Ecurie Nord"),
            pits=SimpleNamespace(visits=(True, True, True, True, True, True)),
        )
        size = (914, 434)
        with (
            patch.object(Work, "sample") as sample,
            patch.object(graphics, "pit_crew", None),
            patch.dict(os.environ, DOWNFORCE_PIT_CREW="schoolgirls"),
        ):
            for extended in (False, True):
                sample.return_value = SimpleNamespace(extended=extended, x=0, phase="service")
                for focus in range(6):
                    with self.subTest(extended=extended, car=focus + 7):
                        player = focus < 2
                        selected = PitView(gp, focus, 0, size)
                        self.assertEqual(selected.schoolgirls, player)
                        self.assertFalse(selected.catgirls)
                        self.assertEqual(selected.crew89, extended)
                        explicit = PitView(gp, focus, 0, size, schoolgirls=True)
                        self.assertEqual(explicit.schoolgirls, player)
                        self.assertFalse(PitView(gp, focus, 0, size, schoolgirls=False).schoolgirls)
                        explicit_catgirls = PitView(gp, focus, 0, size, catgirls=True)
                        self.assertEqual(explicit_catgirls.catgirls, player)
                        self.assertFalse(explicit_catgirls.schoolgirls)

    def test_pit_box_passes_schoolgirls_to_the_crew(self):
        car = SimpleNamespace(vintage=True, puncture=None, number=7, elapsed=0)
        view = SimpleNamespace(box=SimpleNamespace(tyre=None, car=car), schoolgirls=True, wren=True)
        change = WheelChange(0.5)
        with (
            patch("downforce.pit_background.background", return_value=()),
            patch("downforce.pit_traffic.traffic", return_value=()),
            patch("downforce.pit3d.crew", return_value=()) as draw_crew,
        ):
            list(PitBox(Mock())._crew89(view, NAVY, change, [], ()))
        draw_crew.assert_called_once_with(
            change, NAVY, True, True, False, None, 7, attention=ANY, schoolgirls=True
        )

    def test_schoolgirls_keep_the_same_gaze_and_equipment_at_a_lower_height(self):
        for phase in (-0.07, 0.31, 0.69, 1.05):
            with self.subTest(phase=phase):
                change = WheelChange(phase)
                normal = {part.name: part for part in crew(change, NAVY, True, True)}
                cats = crew(change, NAVY, True, True, catgirls=True)
                school = {
                    part.name: part for part in crew(change, NAVY, True, True, schoolgirls=True)
                }
                other_keys = {part.key for part in normal.values()} | {part.key for part in cats}
                heads = [part for name, part in school.items() if name.endswith("/head")]
                self.assertEqual(len(heads), 15)
                for part in heads:
                    self.assertIn("schoolgirls", part.key)
                    self.assertNotIn(part.key, other_keys)
                    self.assertIs(
                        part.vertices,
                        schoolgirl_rig.rig(part.key[0], NAVY, variant=part.key[-2])["head"],
                    )
                    stock = normal[part.name].model
                    np.testing.assert_array_equal(part.model[:3, :3], stock[:3, :3])
                    self.assertLess(part.model[2, 3], stock[2, 3] - 0.05)
                for name in (
                    "Chief/Paddle",
                    "FL gun/Socket",
                    "Front jack/Lever",
                    "Rear jack/Lever",
                ):
                    self.assertEqual(school[name].key, normal[name].key)
                    self.assertIs(school[name].vertices, normal[name].vertices)
                    np.testing.assert_array_equal(school[name].model, normal[name].model)

    def test_shorter_limbs_reach_the_grips_and_floor(self):
        size = schoolgirl_rig.SIZE
        # Longest jack strides, kneeling, tyre exchange and sidepod support.
        for phase in (-0.083, 0.095, 0.15, 0.37, 0.61, 0.845, 0.916, 1.062):
            with self.subTest(phase=phase):
                change = WheelChange(phase)
                parts = {p.name: p for p in crew(change, NAVY, True, True, schoolgirls=True)}
                stock = {p.name: p.model for p in crew(change, NAVY, True, True)}
                for name, part in parts.items():
                    if name.endswith(("_upper_arm", "_forearm", "_thigh", "_shin")):
                        self.assertAlmostEqual(np.linalg.norm(part.model[:3, 1]), 1, delta=0.01)
                    if name.endswith("_forearm"):
                        palm = part.model @ (0, crew_rig.FOREARM * size.arm, 0, 1)
                        glove = parts[name.removesuffix("forearm") + "hand"]
                        np.testing.assert_allclose(palm, glove.model[:, 3], atol=1e-6)
                    if name.endswith("_shoe") and stock[name][2, 3] == 0:
                        np.testing.assert_array_equal(part.model, stock[name])
                contacts = [
                    "Chief/left_hand",
                    "FL gun/left_hand",
                    "Front jack/right_hand",
                    "Rear jack/left_hand",
                ]
                if phase in (0.37, 0.61):
                    job = "remover" if phase == 0.37 else "fitter"
                    contacts.extend(f"FL {job}/{side}_hand" for side in ("left", "right"))
                for name in contacts:
                    np.testing.assert_allclose(
                        parts[name].model[:, 3], stock[name][:, 3], atol=1e-6
                    )
                if phase == 0.15:
                    pad = parts["FL gun/right_shin"]
                    floor = (pad.vertices[:, :3] @ pad.model[2, :3]).min() + pad.model[2, 3]
                    self.assertTrue(0 <= floor < 0.012)
                if phase == 0.37:
                    ear = parts["Chief/head"].model @ (0.18, -0.002, 0.11, 1)
                    np.testing.assert_allclose(
                        parts["Chief/right_hand"].model[:, 3], ear, atol=1e-6
                    )
                if phase == 0.845:
                    glove = parts["FL fitter/left_hand"]
                    low = (glove.vertices[:, :3] @ glove.model[2, :3]).min() + glove.model[2, 3]
                    self.assertAlmostEqual(low, team_for(7).pods[1] + change.lift, delta=0.001)

    def test_animation_selects_schoolgirls_explicitly(self):
        head = schoolgirl_rig.rig("chief", NAVY)["head"]
        with patch.dict(os.environ, DOWNFORCE_PIT_CREW="schoolgirls"):
            standard = next(animate_pit_crew.frames())
            school = next(animate_pit_crew.frames(schoolgirls=True))
        self.assertIsNot(standard["Chief/head"][0], head)
        self.assertIs(school["Chief/head"][0], head)
        self.assertLess(school["Chief/head"][1][2, 3], standard["Chief/head"][1][2, 3] - 0.12)
        np.testing.assert_array_equal(standard["Chief/Paddle"][1], school["Chief/Paddle"][1])

    def test_command_line_options_are_exclusive_and_explicit(self):
        with patch.dict(os.environ, DOWNFORCE_PIT_CREW="schoolgirls"):
            with (
                patch.object(animate_pit_crew, "frames") as frames,
                patch.object(animate_pit_crew, "write_animation") as write,
                patch.object(Path, "mkdir"),
                patch("builtins.print"),
            ):
                for args, output in (
                    ([], animate_pit_crew.OUTPUT),
                    (["--schoolgirls"], animate_pit_crew.SCHOOLGIRLS_OUTPUT),
                ):
                    with (
                        self.subTest(script="animate", args=args),
                        patch.object(sys, "argv", ["animate", *args]),
                    ):
                        animate_pit_crew.main()
                        frames.assert_called_with(catgirls=False, schoolgirls=bool(args))
                        write.assert_called_with(output, frames.return_value, animate_pit_crew.FPS)
                self.assertEqual(animate_pit_crew.SCHOOLGIRLS_OUTPUT.parent.name, "Schoolgirls")
            with patch.object(film_pit_crew, "record") as record:
                for args, schoolgirls in (([], False), (["--schoolgirls"], True)):
                    with (
                        self.subTest(script="film", args=args),
                        patch.object(sys, "argv", ["film", "--detail", *args]),
                    ):
                        film_pit_crew.main()
                        record.assert_called_with(
                            False, True, catgirls=False, schoolgirls=schoolgirls
                        )
            for script in (animate_pit_crew, film_pit_crew):
                with (
                    self.subTest(script=script.__name__),
                    patch.object(sys, "argv", [script.__name__, "--catgirls", "--schoolgirls"]),
                    patch.object(sys, "stderr", new_callable=Mock),
                    self.assertRaises(SystemExit) as error,
                ):
                    script.main()
                self.assertEqual(error.exception.code, 2)

    def test_sample_recording_uses_the_schoolgirls_directory_and_view(self):
        gp = SimpleNamespace(race=SimpleNamespace(elapsed=0), pits=Mock())
        with (
            patch.object(film_pit_crew, "setup", return_value=gp),
            patch.object(film_pit_crew, "_GPU"),
            patch.object(film_pit_crew, "PitView") as view,
            patch.object(film_pit_crew, "detail"),
            patch.object(film_pit_crew, "title"),
            patch.object(film_pit_crew.pg.image, "save") as save,
            patch.object(Path, "mkdir"),
            patch("builtins.print"),
        ):
            film_pit_crew.record(sample=True, replay=True, schoolgirls=True)
        self.assertGreater(save.call_count, 0)
        for call in view.call_args_list:
            self.assertEqual(call.kwargs, {"catgirls": False, "schoolgirls": True})
        for call in save.call_args_list:
            self.assertEqual(call.args[1].parent, film_pit_crew.SCHOOLGIRLS_OUTPUT)
        self.assertEqual(film_pit_crew.SCHOOLGIRLS_OUTPUT.name, "Schoolgirls")

    def test_schoolgirl_film_cameras_look_level_or_down_across_all_cuts(self):
        with patch.object(film_pit_crew, "lens") as lens:
            for camera in (film_pit_crew.shot, film_pit_crew.detail):
                for t in np.arange(0, 15.001, 1 / 60):
                    view = SimpleNamespace(locations=(0.0,), origin=(0.0, 0.0), schoolgirls=True)
                    camera(view, t)
                    lens.assert_called_once()
                    _, eye, target, _ = lens.call_args.args
                    self.assertGreaterEqual(eye[2], 1.85)
                    self.assertGreaterEqual(eye[2], target[2])
                    self.assertFalse(getattr(view, "onboard", False))
                    lens.reset_mock()
