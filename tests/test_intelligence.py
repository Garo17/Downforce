"""Player consent, tactical decisions, strategy radio, and exact restore."""
import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from downforce import intelligence, mechanics, strategists
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.radio_clips import clip
from downforce.radio_data import RadioCall, TeamRadio
from downforce.stint import WET
from downforce.strategy import Receipt, Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.weather import Forecast


class StrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def grid(self, year=1996, auto=False):
        return GrandPrix(
            self.practice, 6, 1996, [[Stop(0, 1, 6), Stop(2, 2, 6)] for _ in range(2)],
            weather="dry", reliability="off", era=EraGrid(year, False), delegate=auto,
            mechanics_setup=mechanics.build(1967).record(), strategist_setup=strategists.build(1996).record(),
        )

    def setUp(self):
        self.gp = self.grid()
        self.wall = SimpleNamespace(gp=self.gp, phase="live")

    def running(self, lap=1):
        gp = self.gp
        gp.countdown = 0
        gp.race.elapsed = (lap - 0.25) * gp.weather.forecast.lap_seconds
        gp.race.order[:] = range(6)
        for i in range(6):
            gp.race.timers[i].laps = lap - 1
            gp.race.distance[i] = (lap - 0.25 - 0.02 * i) * gp.track.length
        gp.steps = 240

    def test_two_cars_share_a_box_and_decision_belongs_to_manager(self):
        self.running()
        gp = self.gp
        before = snapshot(gp)
        a = intelligence.read(self.wall, 1)
        self.assertEqual((a.call, a.lap, a.planned), ("EXTEND", 3, 2))
        self.assertGreater(a.gain, 3)
        self.assertEqual(a, intelligence.read(self.wall, 1))
        self.assertEqual(before, snapshot(gp))
        gp.intel.update(gp)
        self.assertEqual([gp.pits.target(i) for i in (0, 1)], [2, 2])
        self.assertEqual(gp.intel.calls[1], "EXTEND")
        self.assertTrue(intelligence.accept(self.wall, 1))
        self.assertEqual([gp.pits.target(i) for i in (0, 1)], [2, 3])
        self.assertEqual(gp.intel.calls[1], "")
        self.assertFalse(intelligence.accept(self.wall, 1))
        self.assertFalse(intelligence.accept(self.wall, 2))

    def test_undercut_does_not_inspect_rival_plan(self):
        self.running()
        gp = self.gp
        gp.race.distance[2] = gp.race.distance[0] + gp.track.length * 0.008
        gp.stints[2].wear = 0.6
        a = intelligence.analyse(gp, 0)
        self.assertEqual((a.call, a.lap), ("UNDERCUT", 1))
        gp.pits.plans[2] = [Stop(4, 0, 15)]
        self.assertEqual(a, intelligence.analyse(gp, 0))
        self.assertEqual(a.rejoin, 6)
        self.assertGreater(a.gap, 0)

    def test_overcut_uses_projected_traffic_after_rejoin(self):
        self.running(lap=2)
        gp = self.gp
        gp.pits.plans[1] = []
        pace = gp.weather.forecast.lap_seconds
        gp.race.timers[2].last = pace * 0.935
        loss = intelligence.analyse(gp, 0).loss
        drift = (pace / gp.race.timers[2].last - 1) * (0.25 * pace + loss)
        gp.race.distance[2] = gp.race.distance[0] - (loss + drift - 0.2) * gp.track.length / pace
        a = intelligence.analyse(gp, 0)
        self.assertEqual((a.call, a.lap), ("OVERCUT", 3))
        self.assertGreater(a.gain, 0)

    def test_cover_requires_observed_rival_stop(self):
        self.running(lap=2)
        gp = self.gp
        gp.pits.plans[0][0].lap = 3
        pace = gp.weather.forecast.lap_seconds
        gp.stints[0].wear = 0.4
        loss = intelligence.analyse(gp, 0).loss
        gp.race.distance[2] = gp.race.distance[0] - (loss + 0.2) * gp.track.length / pace
        self.assertNotEqual(intelligence.analyse(gp, 0).call, "COVER")
        gp.pits.history[2].append(Receipt(1, 1, 0, 0, loss, 5, 0.5))
        self.assertEqual(intelligence.analyse(gp, 0).call, "COVER")

    def test_forecast_wets_and_reserved_sets(self):
        self.running()
        gp = self.gp
        gp.weather.forecast = Forecast("rain", 1996, 6, 34)
        gp.weather.water = 0.5
        gp.pits.plans[0][0].set_id = gp.allocation.choose(0, 2, "race").code
        a = intelligence.analyse(gp, 0)
        self.assertEqual(a.call, "WET TYRES")
        self.assertFalse(a.actionable)
        self.assertFalse(intelligence.accept(self.wall, 0))
        gp.pits.plans[0][0].set_id = None
        self.assertTrue(intelligence.accept(self.wall, 0))
        self.assertEqual(gp.pits.plans[0][0].compound, WET)
        gp.weather.forecast = Forecast("dry", 1996, 6, 34)
        gp.weather.water = 0.01
        gp.stints[1].compound = WET
        self.assertEqual(intelligence.analyse(gp, 1).call, "SLICKS")

    def test_damaged_tyre_preserves_repair_settings_and_later_stops(self):
        self.running()
        gp = self.gp
        gp.stints[0].rubber.spots[0] = 0.9
        later = Stop(4, 0, 4)
        gp.pits.schedule(0, [Stop(2, 1, 5, 2, ("Brakes",)), later])
        self.assertTrue(intelligence.accept(self.wall, 0))
        stop, tail = gp.pits.plans[0]
        self.assertEqual((stop.lap, stop.setup, stop.repairs, tail), (1, 2, ("Brakes",), later))
        gp.pits._arrive(0, gp.pits.plans[0].pop(0))
        self.assertIsNone(intelligence.analyse(gp, 0))
        self.assertFalse(intelligence.accept(self.wall, 0))

    def test_weather_stop_keeps_a_necessary_fuel_booking(self):
        self.gp = gp = GrandPrix(
            self.practice, 50, 23198, weather="showers", reliability="off",
            strategist_setup=strategists.build(1967).record(),
        )
        self.running(8)
        gp.weather.water = .86
        gp.stints[0].fuel = 24
        later = Stop(29, 0, 24, 2, ("Brakes",))
        gp.pits.schedule(0, [later])
        a = intelligence.analyse(gp, 0)
        self.assertEqual((a.call, a.lap, a.insert), ("WET TYRES", 8, True))
        self.assertEqual(gp.pits.plans[0], [later])
        self.assertTrue(intelligence.accept(SimpleNamespace(gp=gp, phase="live"), 0))
        now, booked = gp.pits.plans[0]
        self.assertEqual((now.lap, now.compound, now.fuel, now.repairs), (8, WET, 0, ()))
        self.assertEqual(booked, later)
        self.assertFalse(intelligence.accept(SimpleNamespace(gp=gp, phase="live"), 0))

    def test_weather_estimate_includes_time_behind_the_other_car(self):
        self.running()
        gp = self.gp
        gp.weather.forecast = Forecast("showers", 1996, 50, 32)
        gp.race.elapsed = 222
        estimate = intelligence._Estimate(gp, None, 1)
        estimate.drift = 0
        self.assertFalse(estimate._wet(1))
        self.assertTrue(estimate._wet(1, 30))

    def test_delegation_includes_urgent_repairs_on_both_cars(self):
        for auto in (True, False):
            gp = self.grid(auto=auto)
            for i in (0, 1):
                gp.health[i].damage["Clutch"] = .82
                gp.pits.crossing(i, 1)
                if auto:
                    self.assertIn("Clutch", gp.pits.visits[i].stop.repairs)
                else:
                    self.assertIsNone(gp.pits.visits[i])
                    self.assertEqual(gp.pits.target(i), 2)

    def test_one_tank_rule_and_fuel_recovery(self):
        gp = self.grid(year=1988)
        gp.stints[0].fuel = 0.2
        self.assertTrue(gp.stints[0].allowance)
        self.assertEqual(intelligence.analyse(gp, 0).call, "SAVE FUEL")
        self.assertTrue(intelligence.accept(SimpleNamespace(gp=gp, phase="live"), 0))
        self.assertEqual((gp.stints[0].mixture, gp.pace[0]), (0, 0))
        self.assertTrue(all(stop.fuel == 0 for stop in gp.pits.plans[0]))

    def test_early_fuel_and_wear_calls_and_last_lap(self):
        self.running()
        gp = self.gp
        gp.stints[0].fuel = 0.9
        self.assertEqual(intelligence.analyse(gp, 0).lap, 1)
        gp.pits.plans[1].clear()
        gp.stints[1].wear = 0.99
        self.assertEqual(intelligence.analyse(gp, 1).call, "BOX NOW")
        self.running(6)
        gp.pits.plans[0].clear()
        self.assertFalse(intelligence.analyse(gp, 0).actionable)
        gp.race.active = (1, 2, 3, 4, 5)
        self.assertIsNone(intelligence.analyse(gp, 0))

    def test_three_independent_strategists_use_same_estimator(self):
        self.running()
        gp = self.gp
        gp.pits.plans[2] = [Stop(2, 1, 6)]
        gp.pits.plans[3] = [Stop(2, 1, 6)]
        self.assertEqual(len({s.name for s in gp.intel.team}), 3)
        expected = intelligence.analyse(gp, 3)
        self.assertEqual(expected.call, "EXTEND")
        gp.intel.update(gp)
        self.assertEqual(gp.pits.plans[3][0], expected.stop)
        self.assertEqual(gp.pits.target(1), 2)
        gp.intel.delegate = True
        gp.intel.update(gp)
        self.assertEqual(gp.pits.target(1), 3)

    def test_skills_and_era_affect_errors_and_horizon_without_rng_side_effects(self):
        low = strategists.Strategist("Novice", *([0] * 7))
        high = strategists.Strategist("Expert", *([100] * 7))
        gp = self.gp
        gp.intel.team[0] = low
        gp.intel.level = 0
        novice = intelligence.analyse(gp, 0)
        gp.intel.level = 3
        modern = intelligence.analyse(gp, 0)
        gp.intel.team[0] = high
        expert = intelligence.analyse(gp, 0)
        self.assertLess(novice.confidence, modern.confidence)
        self.assertLess(modern.confidence, expert.confidence)
        self.assertGreater(abs(novice.loss - expert.loss), abs(modern.loss - expert.loss))
        self.assertEqual([intelligence.Desk(1, low.record(), year).level for year in
                          (1975, 1976, 1985, 1986, 1993, 1994)], [0, 1, 1, 2, 2, 3])

    def test_recorded_strategy_suggestion_has_its_own_voice(self):
        self.running()
        gp = self.gp
        radio = TeamRadio()
        radio.prepare(gp)
        gp.intel.update(gp)
        call = radio.update(gp, 0.1)
        self.assertEqual(call.engineer.name, gp.intel.team[0].name)
        self.assertIn("SUGGEST STAY OUT", call.text)
        for line in intelligence.RADIO.values():
            sound = clip(RadioCall("engineer", 8, f"EIGHT, {line}", delivery="Strategy"))
            self.assertTrue(np.isfinite(sound).all() and np.max(np.abs(sound)) > 0.01)

    def test_resume_rejects_foreign_strategist_and_invalid_cues_atomically(self):
        gp = self.gp
        saved = json.loads(json.dumps(snapshot(gp)))
        for change in ({"calls": ["ATTACK", ""]}, {"level": 0}, {"acted": [7] * 6}, {"delegate": True}):
            altered = copy.deepcopy(saved)
            altered["strategy"].update(change)
            with self.assertRaises(ValueError):
                restore(gp, altered)
            self.assertEqual(snapshot(gp), saved)
        altered = copy.deepcopy(saved)
        altered["strategy"]["team"][0]["name"] = "Someone else"
        with self.assertRaises(ValueError):
            restore(gp, altered)
        del altered["strategy"]
        restore(gp, altered)
        self.assertEqual(snapshot(gp), saved)
