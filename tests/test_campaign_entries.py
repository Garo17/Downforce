"""Number 12 runs the car filed by its entrant in every session."""

import json
import unittest

from downforce.career import Career
from downforce.grand_prix import GrandPrix
from downforce.paddock import archive
from downforce.paddock.coachworks import BUYERS
from downforce.paddock.entries import Invitation
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.timed_runs import TimedRun
from tests.campaign_fixture import ASSETS, campaign, result


def file_entry(c, kind, driver=None, buyer=BUYERS[0], omitted=5):
    if driver is None:
        driver = c.world.invitation.candidates(c)[0].id
    c.world.invitation = Invitation(kind, driver, omitted, buyer)
    c._bind()


def sessions(c):
    season = c.season
    practice = Practice(season.circuit(ASSETS))
    options = season.race_options()
    options["engines"] = season.engine_allocation()
    seed = season.round_seed()
    return (TimedRun(practice, seed, False, **options), TimedRun(practice, seed, True, **options),
            GrandPrix(practice, season.laps, seed, **options))


def reload(c):
    return Career._decode(json.dumps(c.to_dict(), allow_nan=False))


def register(c):
    for seat in range(2):
        if c.market.seats[seat] is None:
            driver = c.world.invitation.candidates(c)[0]
            c.sign(seat, driver.id, max(30, driver.ask), 0, 1)
    c.register()


class CampaignEntries(unittest.TestCase):
    def test_unaffiliated_customer_reuses_the_rival_chassis_and_engine(self):
        c = campaign()
        w = c.world
        file_entry(c, "Customer")
        for run in sessions(c):
            entrant, donor = run.cars[5], run.cars[4]
            self.assertEqual(entrant.engine_spec, donor.engine_spec)
            self.assertEqual(entrant.rated_power, donor.rated_power)
            self.assertEqual(entrant.base_supplier_wear, donor.base_supplier_wear)
        result(c)
        idx = w.chassis.delivered[BUYERS[0]]
        frame = w.chassis.frames[idx]
        self.assertEqual(frame.factory, c.teams[2])
        self.assertEqual(frame.engine.source, 2)
        donor_name = w.archive.race(c.year, 1).engines[4]
        c = reload(c)
        file_entry(c, "Customer")
        for run in sessions(c):
            car = run.cars[5]
            self.assertEqual(car.engine_spec, frame.engine.engine(c.era))
            self.assertAlmostEqual(car.rated_power / 745.7, frame.power)
            self.assertAlmostEqual(car.base_supplier_wear, frame.engine.wear)
            self.assertAlmostEqual(car.wear_factor, frame.wear/100 * (1 + (100-frame.condition)*.002))
        result(c)
        self.assertEqual([row.frame for row in archive.starts(c, frame=idx)], [idx, idx])
        self.assertEqual([row.entrant for row in archive.starts(c, frame=idx)], [BUYERS[0]] * 2)
        self.assertEqual([row.engines[5] for row in c.world.archive.races], [donor_name] * 2)

        while not c.season.complete:
            result(c)
        c.world.treasury.companies[1].capital = -100
        c.advance()
        register(c)
        self.assertNotIn(frame.factory, c.teams)
        file_entry(c, "Customer")
        result(c)
        self.assertEqual(c.world.chassis.starts[-1][5], idx)
        self.assertEqual(c.world.archive.race(c.year, 1).engines[5], donor_name)

    def test_purchase_keeps_the_sold_engine_and_works_tune(self):
        c = campaign()
        w = c.world
        w.motors.install(c, "In-house")
        w.chassis.sell(c, 0, BUYERS[0])
        idx = w.chassis.delivered[BUYERS[0]]
        unit = w.chassis.frames[idx].engine
        w.motors.tune(c)
        file_entry(c, "Customer")
        c = reload(c)
        frame = c.world.chassis.frames[idx]
        practice, qualifying, gp = sessions(c)
        for run in (practice, qualifying, gp):
            car = run.cars[5]
            self.assertEqual(car.engine_spec, unit.engine(c.era))
            self.assertEqual(car.ignition.count, unit.engine(c.era).cylinders)
            self.assertAlmostEqual(car.rated_power / 745.7, frame.power)
            self.assertAlmostEqual(car.base_supplier_wear, unit.wear)
            self.assertGreater(run.cars[0].rated_power, car.rated_power)
            self.assertLess(run.cars[0].base_supplier_wear, car.base_supplier_wear)
        restore(sessions(c)[-1], json.loads(json.dumps(snapshot(gp))))
        result(c)
        self.assertEqual(c.world.archive.race(c.year, 1).engines[5], unit.name)

        while not c.season.complete:
            result(c)
        c.advance()
        c.world.motors.install(c, "Buy", "hartwell")
        register(c)
        file_entry(c, "Customer")
        for run in sessions(c):
            self.assertEqual(run.cars[0].engine_spec.code, "V8")
            self.assertEqual(run.cars[5].engine_spec, unit.engine(c.era))
            self.assertEqual(run.cars[5].ignition.count, 12)
            self.assertAlmostEqual(run.cars[5].base_supplier_wear, unit.wear)
        result(c)
        self.assertEqual(c.world.archive.race(c.year, 1).engines[5], unit.name)
        self.assertEqual(c.world.chassis.starts[-1][5], idx)

    def test_additional_works_cars_use_their_own_constructor_hardware(self):
        c = campaign()
        w = c.world
        w.motors.install(c, "In-house")
        for kind, team, omitted in (("Guest", 0, 1), ("Factory", 1, 5)):
            with self.subTest(kind=kind):
                file_entry(c, kind, omitted=omitted)
                for run in sessions(c):
                    extra, works = run.cars[5], run.cars[2*team]
                    self.assertEqual(run.world_setup["owners"][5], team)
                    self.assertEqual(extra.engine_spec, works.engine_spec)
                    self.assertAlmostEqual(extra.rated_power, works.rated_power)
                    self.assertAlmostEqual(extra.base_supplier_wear, works.base_supplier_wear)
                    self.assertEqual(run.build_sheets[5], run.build_sheets[2*team])
                record = result(c)
                self.assertFalse(record.entry.nominated[omitted])
                self.assertEqual(record.entry.owners[5], team)
                self.assertEqual(record.points[5], 9)
                self.assertEqual(w.chassis.frames[w.chassis.starts[-1][5]].factory, c.teams[team])

    def test_local_driver_must_represent_the_host(self):
        c = campaign(seed=1)
        w = c.world
        host = w.config.venues[c.season.calendar[0]]
        local = next(p for p in w.invitation.candidates(c) if w.nation(c, p.id) == host)
        visitor = next(p for p in w.invitation.candidates(c) if w.nation(c, p.id) != host)
        with self.assertRaisesRegex(ValueError, "host club"):
            file_entry(c, "Local", visitor.id)
        file_entry(c, "Local", local.id)
        self.assertTrue(c.season.grid_options["world_setup"]["support"][5])
        record = result(c)
        self.assertEqual(record.entry.kind, "Local")
        self.assertEqual(c.season.register.drivers[record.entry.people[5]], local.id)
