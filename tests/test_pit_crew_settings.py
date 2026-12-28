"""The garage crew preference reaches the pit view and survives restarts."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import catgirl_rig, graphics, maid_rig, schoolgirl_rig
from downforce.app import App
from downforce.draw import H, W, font
from downforce.grand_prix import TEAMS, GrandPrix
from downforce.identity import PAINTS, identity
from downforce.pit3d import PitBox, PitView, Work
from downforce.practice import Practice
from downforce.stint import CAPACITY, WET
from downforce.strategy import ENTRY, Stop, tyre_seconds
from downforce.track import Track
from downforce.turbo_era import EraGrid


class PitCrewSettingsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(graphics, "selected", graphics.HIGH))
        self.enterContext(patch.object(graphics, "pit_crew", None))
        self.enterContext(patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"))
        os.environ.pop("DOWNFORCE_PIT_CREW", None)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.crew_path = self.home / "pit_crew.txt"
        pg.init()
        self.addCleanup(pg.quit)
        self.addCleanup(font.cache_clear)
        self.window = pg.display.set_mode((W, H))

    def new_app(self):
        app = App(self.window, self.home)
        self.addCleanup(app.action, "quit")
        return app

    def test_garage_portraits_follow_the_active_team_paint(self):
        app = self.new_app()
        app.key(pg.K_F10)
        portraits = {choice: set() for choice in graphics.PIT_CREWS}
        for paint in range(len(PAINTS)):
            with identity(paint=paint):
                app.draw()
                for cmd, rect, *_ in app.buttons():
                    if cmd.startswith("crew-"):
                        # Count changes in the actual portrait, independent of the label.
                        x, y, _, h = rect
                        card = app.canvas.subsurface((x + 1, y + 1, 78, h - 2))
                        portraits[cmd.removeprefix("crew-")].add(pg.image.tobytes(card, "RGB"))
        self.assertEqual(len(portraits["standard"]), 1)
        for choice in ("catgirls", "schoolgirls", "maids"):
            self.assertEqual(len(portraits[choice]), len(PAINTS))
        self.assertEqual(len(set().union(*portraits.values())), 1 + 3 * len(PAINTS))

    def test_garage_keys_and_buttons_keep_quality_and_crew_independent(self):
        app = self.new_app()
        app.key(pg.K_F10)
        self.assertEqual(app.state, "graphics")
        app.draw()

        app.key(pg.K_3)
        for choice in ("catgirls", "schoolgirls", "maids", "standard"):
            with self.subTest(button=choice):
                rect = next(rect for cmd, rect, *_ in app.buttons() if cmd == f"crew-{choice}")
                app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=pg.Rect(rect).center, button=1))
                self.assertEqual(graphics.crew_choice(), choice)
                self.assertIs(graphics.selected, graphics.ULTRA)

        for key, choice in (
            (pg.K_5, "catgirls"),
            (pg.K_4, "standard"),
            (pg.K_6, "schoolgirls"),
            (pg.K_7, "maids"),
        ):
            with self.subTest(key=key):
                app.key(key)
                self.assertEqual(graphics.crew_choice(), choice)
                self.assertIs(graphics.selected, graphics.ULTRA)

        for key, quality in (
            (pg.K_1, graphics.STANDARD),
            (pg.K_2, graphics.HIGH),
            (pg.K_3, graphics.ULTRA),
        ):
            with self.subTest(key=key):
                app.key(key)
                self.assertIs(graphics.selected, quality)
                self.assertEqual(graphics.crew_choice(), "maids")
        app.key(pg.K_ESCAPE)
        self.assertEqual(app.state, "garage")

    def test_pit_view_uses_environment_until_the_garage_choice_is_saved(self):
        os.environ["DOWNFORCE_PIT_CREW"] = "maids"
        gp = SimpleNamespace(teams=("Redstone GP",), pits=SimpleNamespace(visits=(True, True)))
        sample = self.enterContext(patch.object(Work, "sample"))

        def check_flags(expected):
            for extended in (False, True):
                sample.return_value = SimpleNamespace(extended=extended, x=0, phase="service")
                for focus in (0, 1):
                    with self.subTest(extended=extended, car=focus + 7):
                        view = PitView(gp, focus, 0, (914, 434))
                        self.assertEqual((view.catgirls, view.schoolgirls, view.maids), expected)

        app = self.new_app()
        self.assertIsNone(graphics.pit_crew)
        check_flags((False, False, True))
        for key, choice, expected in (
            (pg.K_5, "catgirls", (True, False, False)),
            (pg.K_6, "schoolgirls", (False, True, False)),
            (pg.K_7, "maids", (False, False, True)),
            (pg.K_4, "standard", (False, False, False)),
        ):
            with self.subTest(choice=choice):
                app.key(pg.K_F10)
                app.key(key)
                self.assertEqual(self.crew_path.read_text("utf8").strip(), choice)
                check_flags(expected)
                app.action("quit")
                graphics.pit_crew = None
                app = self.new_app()
                self.assertEqual(graphics.pit_crew, choice)
                check_flags(expected)

    def test_missing_and_invalid_preference_clear_a_previous_selection(self):
        quality_path = self.home / "graphics.txt"
        quality_path.write_text("Ultra\n", encoding="utf8")
        for data in (None, b"unknown", b"\xff"):
            with self.subTest(data=data):
                if data is not None:
                    self.crew_path.write_bytes(data)
                graphics.pit_crew = "catgirls"
                graphics.load(quality_path)
                self.assertIsNone(graphics.pit_crew)
                self.assertEqual(graphics.crew_choice(), "standard")
                self.assertIs(graphics.selected, graphics.ULTRA)

    def test_save_failure_applies_crew_for_the_session_with_a_notice(self):
        app = self.new_app()
        self.crew_path.mkdir()
        app.key(pg.K_F10)
        app.key(pg.K_6)
        self.assertEqual(graphics.crew_choice(), "schoolgirls")
        self.assertIn("session", app.notice.lower())
        self.assertGreater(app.ttl, 0)
        app.action("quit")
        self.new_app()
        self.assertEqual(graphics.crew_choice(), "standard")


class CompactPitCrewTests(unittest.TestCase):
    def test_saved_alternatives_render_in_the_compact_stall_across_eras(self):
        practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        with (
            patch("downforce.pit_background.background", return_value=()) as background,
            patch("downforce.pit_traffic.traffic", return_value=()) as traffic,
        ):
            for year, turbo, focus in (
                (1967, False, 0),
                (1986, True, 1),
                (1999, False, 0),
            ):
                with self.subTest(year=year, car=focus + 7):
                    self.check_stop(practice, year, turbo, focus)
        background.assert_not_called()
        traffic.assert_not_called()

    def check_stop(self, practice, year, turbo, focus):
        teams = ("Redstone GP", *TEAMS[1:]) if year == 1986 else TEAMS
        gp = GrandPrix(practice, 5, 5, era=EraGrid(year, turbo), teams=teams)
        gp.pits.schedule(focus, [Stop(1, WET, CAPACITY)])
        gp.race.timers[focus].laps = 1
        gp.pits.crossing(focus)
        visit = gp.pits.visits[focus]
        refuelling = year != 1986
        self.assertEqual(visit.added > 0, refuelling)
        split = tyre_seconds(WET, refuelling)

        def upload(vertices, dynamic=False):
            if dynamic:
                return object(), object(), Mock()
            return SimpleNamespace(vertices=vertices)

        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = upload
        box = PitBox(gpu)
        ages = [split * 0.4]
        if refuelling:
            ages.append((split + visit.service) / 2)
        for age in ages:
            gp.race.elapsed = ENTRY + age
            gp.pits.tick()
            self.check_crews(box, gp, focus, refuelling, age > split)

    def check_crews(self, box, gp, focus, refuelling, pumping):
        variants = (
            ("catgirls", catgirl_rig.rig),
            ("schoolgirls", schoolgirl_rig.rig),
            ("maids", maid_rig.rig),
        )

        def mesh_id(mesh):
            # The renderer can return a pair of main and shadow meshes.
            return id(mesh[0] if isinstance(mesh, tuple) else mesh)

        with patch.object(graphics, "pit_crew", "standard"):
            standard = PitView(gp, focus, 0, (914, 434))
        self.assertFalse(standard.crew89)
        self.assertEqual(standard.box.phase, "service")
        if pumping:
            self.assertTrue(0 < standard.box.fuel < 1)
        ordinary = list(box.parts(standard, 0))
        workers = {
            mesh_id(mesh)
            for key, mesh in box.models.items()
            if isinstance(key, tuple) and len(key) == 7 and key[0] == "compact"
        }
        fixed = [(mesh_id(mesh), m) for mesh, m in ordinary if mesh_id(mesh) not in workers]
        fixed_ids = {key for key, _ in fixed}
        self.assertEqual(len(ordinary) - len(fixed), 6 * 14)
        spares = {
            mesh_id(mesh)
            for key, mesh in box.models.items()
            if isinstance(key, tuple) and key[0] == "compact tyre"
        }
        self.assertEqual(sum(key in spares for key, _ in fixed), 4)
        nozzle = box.models.get(("compact", "Nozzle"))
        self.assertEqual(sum(key == mesh_id(nozzle) for key, _ in fixed), int(refuelling))
        # When the crew stands up after the change, the free wrenches and
        # their hose ends come back to a carry height specific to the rig.
        carried = {
            mesh_id(box.models[(key,)])
            for key in ("compact wrench", "compact socket", "compact air line")
        }

        for choice, rig in variants:
            with self.subTest(choice=choice, pumping=pumping):
                with patch.object(graphics, "pit_crew", choice):
                    view = PitView(gp, focus, 0, (914, 434))
                self.assertFalse(view.crew89)
                self.assertEqual(view.box, standard.box)
                self.assertEqual(view.locations, standard.locations)
                parts = list(box.parts(view, 0))
                self.assertIs(parts[0][0], ordinary[0][0])
                self.assertFalse(any(mesh_id(mesh) in workers for mesh, _ in parts))
                unchanged = [(mesh_id(mesh), m) for mesh, m in parts if mesh_id(mesh) in fixed_ids]
                self.assertEqual(len(unchanged), len(fixed))
                for actual, expected in zip(unchanged, fixed, strict=True):
                    self.assertEqual(actual[0], expected[0])
                    if pumping and actual[0] in carried:
                        np.testing.assert_allclose(actual[1][:2, 3], expected[1][:2, 3], atol=1e-6)
                    else:
                        np.testing.assert_array_equal(actual[1], expected[1])
                self.assert_alternative_heads(box, parts, choice, rig)

    def assert_alternative_heads(self, box, parts, choice, rig):
        heads = {}
        for key, mesh in box.models.items():
            if isinstance(key, tuple) and len(key) == 6 and key[3] == choice and key[-1] == "head":
                role, colour, branded, _, variant, bone = key
                self.assertIs(mesh.vertices, rig(role, colour, branded, variant=variant)[bone])
                heads[id(mesh)] = role
        self.assertCountEqual(
            [heads[id(mesh)] for mesh, _ in parts if id(mesh) in heads],
            ["gun", "gun", "jack", "jack", "carrier", "chief"],
        )
