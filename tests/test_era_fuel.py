"""Historical tank limits, race-long range and tyre-only pit stops."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.draw import H, W, font
from downforce.gp_sheets import pit_report
from downforce.grand_prix import DISTANCES, GrandPrix
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.stint import CAPACITY, race_fuel
from downforce.strategy import ENTRY, EXIT, Stop, service_time, suggestions
from downforce.strategy_sheet import StrategySheet
from downforce.track import Track
from downforce.turbo_era import EraGrid


class HistoricalFuelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.display = pg.display.set_mode((W, H))
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def test_tanks_and_usable_budget_at_every_race_length(self):
        for year, turbo, litres in (
            (1984, True, 220),
            (1985, False, 220),
            (1986, True, 195),
            (1987, True, 195),
            (1987, False, 195),
            (1988, True, 150),
            (1988, False, None),
            (1989, False, None),
            (1993, False, None),
        ):
            era = EraGrid(year, turbo)
            for laps in DISTANCES:
                gp = GrandPrix(self.practice, laps, 1967, era=era)
                s = gp.stints[0]
                self.assertEqual(s.allowance.litres, litres)
                self.assertEqual(s.allowance.volume(s.fuel), litres or 100)
                for car, rows in zip(gp.stints, gp.pits.plans):
                    self.assertGreater(car.fuel / car.burn, laps)
                    self.assertTrue(all(row.fuel == 0 for row in rows))
                if year == 1988:
                    self.assertEqual(gp.stints[2].allowance.litres, 150)
                    self.assertIsNone(gp.stints[4].allowance.litres)

    def test_refuelling_on_either_side_of_the_ban_and_in_the_sandbox(self):
        for era in (None, EraGrid(1983, True), EraGrid(1994, False)):
            self.assertIsNone(race_fuel(era, 50, None))
            self.assertTrue(all(row.fuel for row in suggestions(50, era=era)[0]))
            gp = GrandPrix(self.practice, 3, 1967, era=era)
            gp.stints[0].service(None, CAPACITY, 1)
            self.assertEqual(gp.stints[0].fuel, CAPACITY)

    def test_planner_no_fuel_controls_and_rich_forecast_carries_across_stops(self):
        desk = PitWall(self.practice, 50, 1967, "dry", era=EraGrid(1988, True))
        sheet = StrategySheet(desk)
        for choice in ("preset-1", "preset-2", "preset-3", "preset-0", "add"):
            sheet.action(choice)
            for index in range(len(sheet.stops)):
                sheet.action(f"pick-{index}")
                for cmd, *_ in sheet.buttons():
                    self.assertFalse(cmd == "fill" or cmd.startswith("fuel-"))
                sheet.action("fuel-3")
                sheet.action("fill")
                self.assertEqual(sheet.selected.fuel, 0 if index else CAPACITY)
        sheet.action("mix-2")
        values, _, risks = sheet.preview()
        self.assertIn("Short by", risks[0])
        self.assertAlmostEqual(values[-1][1], CAPACITY - 50 * sheet._burn(0))
        sheet.draw(self.display, (-1, -1))
        sheet.action("mix-0")
        self.assertGreater(sheet.preview()[0][-1][1], 0)
        sheet.save()
        desk.start()
        live = StrategySheet(desk)
        live.action("now")
        self.assertEqual(live.selected.fuel, 0)
        live.save()
        self.assertEqual(desk.gp.pits.target(0), 1)
        self.assertGreaterEqual(desk.gp.pits.need(0), 50)
        live.draw(self.display, (-1, -1))

    def test_only_tyres_and_repairs_cost_time_and_fuel_cannot_be_added(self):
        gp = GrandPrix(self.practice, 3, 1967, era=EraGrid(1988, True))
        p = gp.pits
        p.schedule(0, [Stop(1, 1, CAPACITY)])
        self.assertEqual(p.plans[0][0].fuel, 0)
        s = gp.stints[0]
        s.fuel = 12.5
        gp.race.timers[0].laps = 1
        p.crossing(0)
        visit = p.visits[0]
        self.assertEqual(visit.added, 0)
        self.assertEqual(visit.service, service_time(1, 0))
        gp.race.elapsed = ENTRY + visit.service + EXIT + 1
        for j, car in enumerate(gp.cars[1:]):
            car.x, car.y = gp.track.route[120 + 10 * j]
        p.tick()
        self.assertEqual(p.history[0][0].added, 0)
        self.assertEqual(s.compound, 1)
        s.service(None, CAPACITY, 1)
        self.assertEqual(s.fuel, 12.5)
        pit_report(gp, 0)

    def test_rivals_save_instead_of_pitting_and_warnings_cover_race_distance(self):
        gp = GrandPrix(self.practice, 10, 1967, era=EraGrid(1988, True))
        gp.pits.schedule(0, [Stop(1, 1, 0)])
        for i in (0, 2):
            gp.stints[i].fuel = 5
        gp.pits.warnings()
        self.assertEqual(gp.pits.fuel_warning[0], 1)
        self.assertTrue(gp.pits.short(2))
        gp._orders()
        self.assertEqual(gp.stints[2].mixture, 0)
        self.assertEqual(gp.stints[0].mixture, 1)
        gp.race.timers[2].laps = 1
        gp.stints[2].fuel = 0.4
        gp.pits.crossing(2)
        self.assertIsNone(gp.pits.visits[2])
