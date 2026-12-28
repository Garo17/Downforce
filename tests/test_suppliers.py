"""Offer eligibility, supplier effects on all six cars and saved-grid identity."""

import json
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from downforce import engine_life
from downforce.engine_pool import EnginePool
from downforce.engine_specs import ENGINES, race_engines
from downforce.engineering import Design
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.suppliers import lookup, offers, rivals
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.turbo_era import EraGrid, rules


class SupplierTests(unittest.TestCase):
    def test_every_year_has_legal_pairs_and_reproducible_rival_contracts(self):
        for year in range(1967, 2000):
            keys = rivals(year, 271)
            self.assertEqual(keys, rivals(year, 271))
            for turbo in (True, False):
                packages = offers(year, turbo)
                law = rules(year)
                self.assertEqual(bool(packages), law.allowed if turbo else not law.mandatory)
                self.assertEqual(len({offer.key for offer in packages}), len(packages))
                for offer, works in zip(packages[::2], packages[1::2], strict=True):
                    self.assertIs(lookup(year, offer.key), offer)
                    self.assertFalse(offer.works)
                    self.assertTrue(works.works)
                    self.assertEqual((works.name, works.layout), (offer.name, offer.layout))
                    self.assertGreater(works.fee, offer.fee)
                    self.assertGreater(works.power, offer.power)
                    self.assertGreater(works.wear, offer.wear)
                    self.assertLess(works.days, offer.days)
                    self.assertLess(works.price, offer.price)
                    grid = EraGrid(year, turbo, (offer.key, *keys))
                    for deal, spec in zip(grid.contracts, grid.engines, strict=True):
                        self.assertEqual(spec.code, deal.layout)
                        self.assertEqual(spec.angles, ENGINES[deal.layout].angles)
                        self.assertEqual(bool(spec.turbo), deal.turbo)
                        self.assertEqual(spec.litres, 1.5 if spec.turbo else law.na_litres)
                        if law.boost_cap and spec.turbo:
                            self.assertLessEqual(spec.turbo.boost, law.boost_cap)

    def test_historical_availability_and_bad_keys(self):
        self.assertEqual(lookup(1967, "adler").layout, "F12")
        self.assertEqual(lookup(1967, "westbrook").layout, "H16")
        self.assertEqual(lookup(1977, "durand").layout, "V6")
        self.assertEqual(lookup(1982, "kessler-w").layout, "I4")
        self.assertEqual(lookup(1989, "lenoir").layout, "V10")
        for year, key in ((1970, "westbrook"), (1986, "hartwell"), (1989, "durand"), (1999, "")):
            with self.assertRaises(ValueError):
                lookup(year, key)
        with self.assertRaises(FrozenInstanceError):
            lookup(1967, "hartwell").fee = 0
        for bad in ((), (None, None), (None, {}, None), ("hartwell", "adler", None),
                    ("durand", None, None), ("unknown", None, None)):
            with self.assertRaises(ValueError):
                EraGrid(1982, False, bad)


class SupplierGridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        )

    def test_layout_power_and_mixer_follow_constructors_in_all_sessions(self):
        era = EraGrid(1988, True, ("kessler-w", "durand", "hartwell"))
        designs = tuple(Design(i, i, i) for i in range(3))
        options = {"era": era, "designs": designs, "engines": EnginePool()}
        for run in (TimedRun(self.practice, 84, **options),
                    TimedRun(self.practice, 84, qualifying=True, **options),
                    GrandPrix(self.practice, 3, 84, order=list(reversed(range(6))), **options)):
            voices = race_engines(run.cars, range(6), era=era)
            for i, car in enumerate(run.cars):
                team = i // 2
                contract = era.contracts[team]
                baseline = EraGrid(1988, True).power_factor(team)
                self.assertEqual(voices[car].code, contract.layout)
                self.assertEqual(car.engine_spec, voices[car])
                self.assertEqual(car.wear_factor, designs[team].wear)
                self.assertEqual(car.supplier_wear, contract.wear)
                power = designs[team].hp * 745.7 * baseline * contract.power
                self.assertAlmostEqual(car.rated_power, power)
                self.assertAlmostEqual(car.POWER, power)

    def test_only_powerplant_wear_changes_for_the_same_duty_cycle(self):
        def sample(key):
            era = EraGrid(1967, False, (key, None, None))
            gp = GrandPrix(self.practice, 3, 1967, era=era, engines=EnginePool())
            c = gp.cars[0]
            c.vx, c.rpm, c.clutch.throttle = 50, 8000, 0.8
            gp._temperature()
            gp.reliability._wear(0)
            run = TimedRun(self.practice, 1967, era=era, engines=EnginePool())
            run.cars[0].vx = 50
            engine_life.sample(run, 0, 0.1, True, False)
            return gp.health[0].damage["Clutch"], (
                c.internals.wear["Valves"], c.lube.pump_wear, c.lube.bearing_wear,
                gp.health[0].damage["Engine"], run.cars[0].engine_unit.block,
            )

        chassis, stock = sample(None)
        for key in ("hartwell", "bellini-w"):
            clutch, wear = sample(key)
            self.assertEqual(chassis, clutch)
            for actual, base in zip(wear, stock, strict=True):
                self.assertGreater(base, 0)
                self.assertAlmostEqual(actual / base, lookup(1967, key).wear)

    def test_saved_race_rejects_changed_supplier_without_changing_legacy_key(self):
        def race(key):
            era = EraGrid(1967, False, (key, None, None))
            return GrandPrix(self.practice, 3, 22, era=era, engines=EnginePool())

        self.assertEqual(snapshot(race(None))["event"][-1], {"year": 1967, "turbo": False})
        gp = race("adler")
        for _ in range(20):
            gp.step()
        data = json.loads(json.dumps(snapshot(gp)))
        twin = race("adler")
        restore(twin, data)
        self.assertEqual(snapshot(twin), data)
        with self.assertRaises(ValueError):
            restore(race("adler-w"), data)
