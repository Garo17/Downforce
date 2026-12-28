"""GP1 venue contracts, physical course works and reproducible race state."""

import json
import math
import unittest
from dataclasses import asdict
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as State

import numpy as np

from downforce.career import Career
from downforce.driver_learning import circuit_key
from downforce.grand_prix import GrandPrix
from downforce.neural import Road
from downforce.pack import grid
from downforce.paddock.entries import Register
from downforce.paddock.records import load
from downforce.paddock.ruleset import configure
from downforce.paddock.sheet import Sheet
from downforce.paddock.venues import Venues, action, prepare, render
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.renderer3d import _road_mask
from downforce.track import PX_PER_M, ROAD, RUNOFF, LapTimer, Track
from downforce.venue_course import APRON, CHICANE
from tests.campaign_fixture import ASSETS, campaign, result


def _board():
    cfg = configure()
    operator = Venues()
    c = State(
        year=1967, seed=1967, world=State(config=cfg, home=None, base=0, venues=operator),
        season=State(register=None, checkpoint=None), funds=100, available=100, journal=[], history=[],
    )
    _register(c)
    operator.open_season(c)
    return c, operator


def _register(c):
    cfg = c.world.config
    reg = Register(cfg.calendar.copy(), cfg.rules.points.copy(), cfg.rules.drop, [], [])
    c.season = State(register=reg, checkpoint=None, calendar=reg.calendar)


def _winter(c, ledger):
    c.history.append(State(season=c.season))
    c.year += 1
    _register(c)
    ledger.open_season(c)
    c.season.calendar = c.season.register.calendar


class ContractTests(unittest.TestCase):
    def test_post_race_accounts_and_investigation_replace_a_host(self):
        c, ledger = _board()
        old_calendar = c.season.calendar.copy()
        venue = ledger.operators["Goldstone"]
        before = venue.cash
        ledger.finish(c, None, State(track="Goldstone", weather="DRY", winner=0))
        self.assertGreater(venue.cash, before)
        received = venue.revenue
        ledger.finish(c, None, State(track="Goldstone", weather="DRY", winner=0))
        self.assertEqual(venue.revenue, received)
        ledger.investigate(c, "Goldstone", .98)
        self.assertEqual(venue.mandate, 98)
        self.assertEqual(c.season.calendar, old_calendar)
        venue.cash = 5
        _winter(c, ledger)
        self.assertEqual(c.season.calendar[0], "High_Tor")
        self.assertEqual(c.season.calendar[1:], old_calendar[1:])
        self.assertEqual(ledger.operators["High_Tor"].contract, 1968)
        self.assertEqual(ledger.operators["Goldstone"].contract, 1967)
        self.assertTrue(any("Goldstone loses" in news for news in c.journal))
        loaded = load(Venues, json.loads(json.dumps(asdict(ledger))))
        loaded.validate_career(c)
        self.assertEqual(loaded, ledger)

    def test_operator_cofunding_locks_current_season_and_records_new_layout(self):
        c = campaign()
        ledger = c.world.venues
        operator = ledger.operators["Goldstone"]
        budget, before = c.funds, operator.cash
        original = circuit_key(c.season.circuit(ASSETS))
        ledger.finance(c, "Goldstone", "Chicane")
        self.assertEqual(c.funds, budget - 18)
        self.assertEqual(operator.cash, before)
        self.assertEqual(c.season.register.layouts, {})
        with self.assertRaises(ValueError):
            ledger.finance(c, "Goldstone", "Runoff")
        for _ in range(12):
            result(c)
        c.advance()
        self.assertEqual(operator.pledged, "")
        self.assertGreater(operator.expenses, 55)
        self.assertEqual(c.season.register.layouts["Goldstone"], CHICANE)
        self.assertEqual(c.history[-1].season.register.layouts, {})
        self.assertGreater(ledger.safety(c, "Goldstone"), 0)
        loaded = Career._decode(json.dumps(c.to_dict()))
        self.assertEqual(loaded.world.venues, c.world.venues)
        self.assertEqual(circuit_key(loaded.history[-1].season.circuit(ASSETS, 0)), original)
        compiled = circuit_key(c.season.circuit(ASSETS))
        self.assertNotEqual(compiled, original)
        self.assertEqual(circuit_key(loaded.season.circuit(ASSETS)), compiled)

    def test_paddock_offers_endorsement_and_locks_contracts_during_weekend(self):
        c, ledger = _board()
        c.world.federation = State(allies=[2, 4, 5])
        b = State(career=c, assets=ASSETS, knobs={})
        s = Sheet(None, (-1, -1), c.year)
        render(b, s, "Hosting rights")
        self.assertIn("world:venue-endorse", {item[0] for item in s.items})
        action(b, "venue-select-", "Hosting rights")
        action(b, "venue-endorse", "Hosting rights")
        self.assertEqual(ledger.endorsement, "High_Tor")
        c.season.checkpoint = {"saved": True}
        with self.assertRaises(ValueError):
            action(b, "venue-endorse", "Hosting rights")
        with self.assertRaises(ValueError):
            action(b, "venue-fund-Runoff", "Circuit works")
        c.season.checkpoint = None
        _winter(c, ledger)
        self.assertEqual(ledger.operators["High_Tor"].backing, 5)
        self.assertEqual(ledger.endorsement, "")


class CourseTests(unittest.TestCase):
    def test_chicane_timing_road_mesh_learning_and_grid_share_the_same_course(self):
        source = ASSETS / "Goldstone.png"
        untouched = source.read_bytes()
        base = Track(source)
        track = Track(source)
        prepare(track, APRON | CHICANE)
        self.assertEqual(track.gates[0], base.gates[0])
        self.assertGreater(track.length, base.length + 6)
        self.assertNotEqual(circuit_key(track), circuit_key(base))
        self.assertEqual(len(grid(track)), 6)
        apex, = track.works_markers
        marker = min(range(len(track.gates)), key=lambda i: math.dist(track.gates[i].center, apex))
        self.assertLess(math.dist(apex, track.gates[marker].center), 1)
        x, y = (int(d * PX_PER_M) for d in apex)
        self.assertIsNone(track.gates[marker].crossing(*_original_crossing(base, track.gates[marker])))
        self.assertGreater(_road_mask(track)[y, x], 200)
        self.assertEqual(_road_mask(base)[y, x], 0)
        road = Road(track)
        slow = min(range(road.n), key=lambda i: math.dist(road.points[i], apex))
        self.assertLess(road.limits[slow], 18)
        self.assertTrue(all(track.surface_at(*point) == ROAD for point in track.route))
        y, x = next(zip(*np.nonzero(track.apron), strict=True))
        self.assertEqual(track.surface_at((x + .5) / PX_PER_M, (y + .5) / PX_PER_M), RUNOFF)
        self.assertAlmostEqual(track.grip_at((x + .5) / PX_PER_M, (y + .5) / PX_PER_M), 1.45)
        timer = LapTimer(track)
        points = track.route[-8:] + track.route + track.route[:8]
        for a, b in pairwise(points):
            timer.step(a, b, .04)
        self.assertEqual(timer.laps, 1)
        self.assertEqual(source.read_bytes(), untouched)

    def test_driving_trial_and_race_checkpoint_require_the_approved_route(self):
        source = ASSETS / "Goldstone.png"

        def ready(level):
            track = Track(source)
            prepare(track, level)
            return Practice(track)

        practice = ready(APRON | CHICANE)
        self.assertTrue(practice._trial(1).clean)
        gp = GrandPrix(practice, seed=1967, laps=1, reliability="off", weather="dry")
        state = snapshot(gp)
        restored = GrandPrix(ready(APRON | CHICANE), seed=1967, laps=1, reliability="off", weather="dry")
        restore(restored, state)
        wrong = GrandPrix(ready(CHICANE), seed=1967, laps=1, reliability="off", weather="dry")
        self.assertEqual(wrong.track.length, gp.track.length)
        with self.assertRaises(ValueError):
            restore(wrong, state)

    def test_authored_course_keeps_its_source_and_bridge_protection(self):
        points = ((0, 0), (350, 0), (350, 230), (0, 230))
        data = {"corners": [{"x": x, "y": y} for x, y in points], "start_leg": 0}
        scratch = Path("tmp/roadmap/venues")
        scratch.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(dir=scratch) as folder:
            custom = Path(folder) / "Club Circuit.json"
            custom.write_text(json.dumps(data), encoding="utf-8")
            before = custom.read_bytes()
            track = Track(custom)
            prepare(track, CHICANE)
            self.assertEqual(len(track.route), len(track.route_elevations))
            self.assertEqual(len(grid(track)), 6)
            self.assertEqual(before, custom.read_bytes())
        bridge = Track(ASSETS / "Sussy_Circuit_II.json")
        prepare(bridge, APRON)
        self.assertFalse((bridge.apron & (bridge.cells == ROAD)).any())
        self.assertTrue(bridge.decks)


def _original_crossing(original, gate):
    nearest = min(range(len(original.route)), key=lambda i: math.dist(original.route[i], gate.center))
    count = len(original.route)
    return original.route[(nearest - 6) % count], original.route[(nearest + 6) % count]
