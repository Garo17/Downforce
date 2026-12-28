"""Check team colours on the alternative uniforms uploaded by the pit renderer."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from downforce import graphics
from downforce.adelaide_1989 import Car1989
from downforce.car_mesh import _PAINT
from downforce.constructors_1989 import GOLD, NAVY
from downforce.grand_prix import TEAMS, GrandPrix
from downforce.identity import PAINTS
from downforce.pit3d import PitBox, PitView
from downforce.practice import Practice
from downforce.stint import WET
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid

_ALTERNATIVES = ("catgirls", "schoolgirls", "maids")


class PitCrewColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )

    def setUp(self):
        self.enterContext(patch("downforce.pit_background.background", return_value=()))
        self.enterContext(patch("downforce.pit_traffic.traffic", return_value=()))
        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = lambda vertices, dynamic=False: (
            (object(), object(), Mock()) if dynamic else SimpleNamespace(vertices=vertices)
        )
        self.box = PitBox(gpu)

    def service(self, year, team, *, vintage=False):
        gp = GrandPrix(self.practice, 5, 5, era=EraGrid(year, False), teams=(team, *TEAMS[1:]))
        if vintage:
            gp.cars[0].wing = Car1989.wing
        gp.pits.schedule(0, [Stop(1, WET, 0)])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        gp.race.elapsed = ENTRY + gp.pits.visits[0].service * 0.4
        gp.pits.tick()
        return gp

    def uniform_meshes(self, gp, choice, paint, bones):
        with patch.object(graphics, "pit_crew", choice):
            view = PitView(gp, 0, paint, (914, 434))
        self.assertEqual(view.crew_variant, choice)
        self.assertEqual(view.crew89, gp.era.year == 1989)
        self.assertEqual(view.box.phase, "service")
        parts = list(self.box.parts(view, paint))
        by_id = {
            id(mesh): key[-1]
            for key, mesh in self.box.models.items()
            if isinstance(key, tuple) and len(key) == 6 and key[3] == choice and key[-1] in bones
        }
        uniform = [(by_id[id(mesh)], mesh) for mesh, _ in parts if id(mesh) in by_id]
        self.assertEqual({bone for bone, _ in uniform}, set(bones))
        return uniform

    def assert_cloth_colour(self, vertices, colour, bone, minimum=0.10):
        rgb = np.array([(colour >> shift & 255) / 255 for shift in (16, 8, 0)], np.float32)
        coverage = np.mean((vertices[:, 6:9] == rgb).all(axis=1))
        self.assertGreater(coverage, minimum, f"{bone} has too little #{colour:06x} cloth")

    def test_team_paint_reaches_uniforms_in_both_pit_layouts(self):
        paints = range(len(PAINTS))
        for year in (1967, 1989):
            for team in (TEAMS[0], "Redstone GP"):
                gp = self.service(year, team)
                for choice in _ALTERNATIVES:
                    bones = ("torso", "left_upper_arm")
                    bones += ("skirt",) if choice == "maids" else ("left_thigh", "right_thigh")
                    if choice == "catgirls":
                        bones += ("left_shin", "right_shin")
                    first_meshes = None
                    for paint in (*paints, 0):
                        with self.subTest(year=year, team=team, choice=choice, paint=paint):
                            uniform = self.uniform_meshes(gp, choice, paint, bones)
                            if paint == 0:
                                mesh_ids = [id(mesh) for _, mesh in uniform]
                                if first_meshes is None:
                                    first_meshes = mesh_ids
                                else:
                                    self.assertEqual(mesh_ids, first_meshes)
                            for bone, mesh in uniform:
                                self.assert_cloth_colour(mesh.vertices, _PAINT[paint], bone)

    def test_fixed_df89_livery_retains_navy_and_gold(self):
        gp = self.service(1989, TEAMS[0], vintage=True)
        for choice in _ALTERNATIVES:
            with self.subTest(choice=choice):
                for bone, mesh in self.uniform_meshes(gp, choice, 2, ("torso",)):
                    self.assert_cloth_colour(mesh.vertices, NAVY, bone)
                    self.assert_cloth_colour(mesh.vertices, GOLD, bone, minimum=0)
