import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.championship import Season
from downforce.commentary import Line
from downforce.draw import H, W, font, text
from downforce.period_timing import COMPUTER, RADIO, STOPWATCH, TELEMETRY, RaceTiming
from downforce.pit_wall import VIEW, PitWall
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.track import Track
from downforce.turbo_era import EraGrid

CAMPAIGN_GRID = {
    "scale": [9, 6, 4, 3, 2, 1], "owners": [0, 0, 1, 1, 2, 2],
    "nominated": [True] * 6, "batch_id": 1967, "batch_risk": 0, "safety": 1,
    "mass": 0, "grip": 0, "support": [False] * 6,
    "paint": [[15, 84, 76]] * 2 + [[175, 54, 29]] * 2 + [[33, 79, 148]] * 2,
}


class PeriodTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))
        track = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"
        cls.practice = Practice(Track(track))
        cls.practice.run()

    def wall(self, year=1967, *, career=True):
        season = Season(1967, 3, "dry", "off", career_year=year) if career else None
        if season:
            season.grid_options.update(era=EraGrid(year, False), world_setup=CAMPAIGN_GRID)
        wall = PitWall(self.practice, 3, 1967, "dry", "off", season=season)
        wall.start()
        return wall

    def test_each_equipment_renders_next_to_track_with_matching_inputs(self):
        screen = pg.Surface((W, H))
        for year, equipment in ((1967, STOPWATCH), (1977, RADIO), (1984, COMPUTER), (1991, TELEMETRY)):
            with self.subTest(year=year):
                wall = self.wall(year)
                self.assertTrue(wall.overview)
                self.assertIs(wall.timing_equipment, equipment)
                self.assertEqual(wall.key(pg.K_r), "radio" if equipment.radio else None)
                self.assertEqual(any(cmd == "radio" for cmd, *_ in wall.buttons()), equipment.radio)
                wall.gp.countdown = 0
                wall.gp.race.elapsed = 3
                with patch("downforce.pit_wall.text", wraps=text) as write:
                    wall.draw(screen, (-1, -1), True)
                captions = [call.args[1] for call in write.call_args_list]
                self.assertEqual("S1" in captions, not equipment.paper)
                self.assertEqual(any(str(item).endswith("KM/H") for item in captions), equipment.telemetry)
                self.assertNotEqual(screen.get_at(VIEW.center), screen.get_at((5, 200)))
        quick = self.wall(career=False)
        self.assertIsNone(quick.timing_equipment)
        self.assertEqual(quick.key(pg.K_r), "radio")
        self.assertFalse(quick.overview)

    def test_live_caption_keeps_reports_and_tyre_buttons_visible(self):
        dst = pg.Surface((W, H))
        for year in (1967, 1991):
            wall = self.wall(year)
            wall.gp.countdown = 0
            wall.gp.race.elapsed = 20
            wall.commentary.active = Line(
                wall.commentary.lead,
                "The leader is already coming through the traffic and the second car has fresher tyres.",
                1,
            )
            for mode in ("map", "follow", "wide"):
                with self.subTest(year=year, mode=mode):
                    if mode == "follow":
                        wall.action(wall.key(pg.K_1))
                    wall.expanded = mode == "wide"
                    caption = wall._caption_box()
                    buttons = {cmd: pg.Rect(bounds) for cmd, bounds, *_ in wall.buttons()}
                    self.assertIn("engineers", buttons)
                    self.assertIn("crew", buttons)
                    self.assertFalse([k for k, rect in buttons.items() if caption.colliderect(rect)])
                    if not wall.expanded:
                        wall.draw(dst, (-1, -1), True)
                        self.assertTrue(VIEW.contains(caption))

    def test_six_bunched_map_markers_avoid_commentary_and_controls(self):
        wall = self.wall()
        wall.gp.countdown = 0
        wall.gp.race.elapsed = 20
        wall.commentary.active = Line(wall.commentary.lead, "All six cars, nose to tail.", 1)
        dst = pg.Surface((W, H))
        covered = [wall._caption_box(), *(pg.Rect(r) for _, r, *_ in wall.buttons())]
        for location in ((11, 11), (370, 362), (730, 410), (30, 410)):
            with self.subTest(location=location), patch.object(
                type(wall.cam), "screen", return_value=pg.Vector2(location)
            ), patch("downforce.pit_wall.text", wraps=text) as write:
                wall._view(dst)
                markers = {args[1]: pg.Vector2(args[2:4]) + VIEW.topleft
                           for args, _ in write.call_args_list if args[0] is wall.screen
                           and args[1] in ("07", "08", "09", "10", "11", "12")}
                self.assertEqual(len(markers), 6)
                for number, centre in markers.items():
                    self.assertTrue(VIEW.inflate(-26, -26).collidepoint(centre))
                    self.assertFalse(any(r.inflate(26, 26).collidepoint(centre) for r in covered))
                    for other, pos in markers.items():
                        if number != other:
                            self.assertGreater(centre.distance_to(pos), 26)

    def test_board_dispatches_on_the_recipients_crossing_after_reload(self):
        wall = self.wall()
        gp = wall.gp
        self.assertEqual(wall.key(pg.K_e), "pace-0-2")
        for _ in range(gp.countdown):
            gp.step()
        wall.action("pace-0-2")
        wall.action("order-0-1")
        wall.action("mix-0-0")
        gp.set_oil_save(0, True)
        self.assertEqual((gp.pace[0], gp.tactics[0], gp.stints[0].mixture, gp.cars[0].lube.save),
                         (1, "race", 1, False))
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        copy = self.wall().gp
        restore(copy, data)
        self.assertEqual(copy.period_timing.pending, gp.period_timing.pending)
        self.assertEqual(snapshot(copy), data)
        for _ in range(15 * 120):
            copy.step()
            if not copy.period_timing.pending[0]:
                break
        self.assertFalse(copy.period_timing.pending[0])
        self.assertTrue(copy.race.timers[0].active)
        self.assertEqual((copy.pace[0], copy.tactics[0], copy.stints[0].mixture, copy.cars[0].lube.save),
                         (2, "defend", 0, True))
        self.assertTrue(any("07  Pit board read" == row[1] for row in copy.board))
        copy.set_mix(1, 0)
        copy.race.retire(1)
        self.assertEqual(snapshot(copy)["period_timing"]["pending"][1], {})

    def test_follow_two_entries_rate_controls_and_pause_on_alert(self):
        wall = self.wall()
        gp = wall.gp
        gp.countdown = 0
        motor = SimpleNamespace(silence=lambda: None)
        for key, focus in ((pg.K_1, 0), (pg.K_2, 1)):
            wall.action(wall.key(key))
            self.assertEqual(wall.focus, focus)
            self.assertFalse(wall.overview)
            self.assertEqual(wall.view_mode, 2)
        wall.action(wall.key(pg.K_TAB))
        self.assertTrue(wall.overview)
        for rate in (1, 2, 4, 8, 16):
            before = gp.steps
            self.assertEqual(wall.rate, rate)
            wall.update(.025, motor, True)
            self.assertEqual(gp.steps, before + 3 * rate)
            wall.action(wall.key(pg.K_RIGHT))
        wall.action(wall.key(pg.K_SPACE))
        before = gp.steps
        wall.update(.25, motor, True)
        self.assertEqual(gp.steps, before)
        wall.action(wall.key(pg.K_p))
        wall.action(wall.key(pg.K_f))
        self.assertTrue(gp.auto_pause)
        gp.post("Oil pressure low", "alert")
        wall.update(.25, motor, True)
        self.assertTrue(wall.paused)
        self.assertEqual(gp.steps, before + 1)
        self.assertFalse(gp.alert)
        wall.action(wall.key(pg.K_SPACE))
        wall.update(.025, motor, True)
        self.assertEqual(gp.steps, before + 1 + 48)

    def test_calls_can_be_replaced_cleared_or_sent_by_radio(self):
        gp = self.wall().gp
        gp.countdown = 0
        gp.set_pace(0, 2)
        gp.set_pace(0, 0)
        self.assertEqual(gp.period_timing.pending[0], {"pace": 0})
        gp.set_pace(0, 1)
        self.assertEqual(gp.period_timing.pending[0], {})
        later = self.wall(1977).gp
        later.countdown = 0
        later.set_pace(1, 2)
        self.assertEqual(later.pace[1], 2)
        self.assertEqual(later.period_timing.pending[1], {})

    def test_paper_rank_and_gap_use_valid_crossings(self):
        chart = RaceTiming(1967, (1, 0))
        timers = [SimpleNamespace(laps=0, elapsed=0.1, active=True, invalid=False) for _ in range(2)]
        race = SimpleNamespace(timers=timers, elapsed=0, order=[0, 1], retired=set())
        self.assertEqual(chart.order(race), [1, 0])
        race.elapsed = 80.5
        timers[0].laps = 1
        chart.at_line(race, 0, "best")
        race.elapsed = 83.0
        timers[1].laps = 1
        chart.at_line(race, 1, "lap")
        race.order.reverse()
        self.assertEqual(chart.order(race), [0, 1])
        self.assertEqual(chart.gap(race, 1, 0), "+2.5")
        race.elapsed = 95
        timers[1].invalid = True
        self.assertFalse(chart.at_line(race, 1, "invalid"))
        timers[1].invalid = False
        self.assertTrue(chart.at_line(race, 1, "invalid"))
        self.assertEqual(chart.gap(race, 1, 0), "+2.5")

    def test_legacy_and_invalid_checkpoint_period_records(self):
        gp = self.wall().gp
        cp = snapshot(gp)
        del cp["period_timing"]
        restore(gp, cp)
        self.assertTrue(all(not row for row in gp.period_timing.crossings))
        wrong = snapshot(gp)
        wrong["period_timing"]["pending"][0]["pace"] = 2
        with self.assertRaisesRegex(ValueError, "Invalid race checkpoint"):
            restore(gp, wrong)
        self.assertEqual(gp.period_timing.pending, [{}, {}])

    def test_ironman_menu_can_save_and_exit(self):
        wall = self.wall()
        wall.season.ironman = True
        wall.menu = True
        actions = {cmd for cmd, *_ in wall.buttons()}
        self.assertTrue({"save-now", "garage"} <= actions)
        self.assertNotIn("restart", actions)
        self.assertIsNone(wall.key(pg.K_r))


if __name__ == "__main__":
    unittest.main()
