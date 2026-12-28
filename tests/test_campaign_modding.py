"""Editable GP1 data reaches the charter, the race and a reloaded career."""

import json
import unittest
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.grand_prix import GrandPrix
from downforce.paddock.profiles_portraits import portrait
from downforce.paddock.ruleset import configure
from downforce.practice import Practice
from tests.campaign_fixture import ASSETS, campaign, result

PRESET = ASSETS.parent / "examples" / "harbour-gp1.json"
COURSE = "Sable Quay"
ORDER = (0, 1, 2, 3, 4, 5)


class CampaignModTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.pack = self.home / "gp1.json"
        self.book = CareerBook(self.home, ASSETS)

    def write_pack(self, data):
        self.pack.write_text(json.dumps(data), encoding="utf-8-sig")

    def test_example_opens_the_charter_with_bundled_circuits(self):
        self.pack.write_bytes(PRESET.read_bytes())
        self.book.open()
        self.book.action("full-career")
        self.assertEqual(self.book.page, "charter")
        self.assertEqual(self.book.charter.calendar[0], "High_Tor")
        self.pack.write_text('{"rules": {"drop": true}}', encoding="utf-8")
        self.book.action("world:sign-charter")
        self.assertEqual(self.book.page, "wire")
        self.assertEqual(self.book.career.world.config.rivals, ["Cairn Racing", "Estuary GP"])

    def test_pack_merges_object_fields_and_rejects_bad_data_at_charter(self):
        self.write_pack({"engines": {"works_hp": 20}, "components": {"mass_kg": 15}, "rules": {"drop": 0}})
        config, default = configure(self.home), configure()
        self.assertEqual(config.engines, {**default.engines, "works_hp": 20})
        self.assertEqual(config.components, {**default.components, "mass_kg": 15})
        self.assertEqual(config.rules.points, default.rules.points)
        self.assertEqual(config.rules.drop, 0)

        self.book.open()
        bad = (
            [],
            {"rules": {"drop": True}},
            {"rules": {"points": [8, 4, 5, 3, 1, 0]}},
            {"calendar": default.calendar[:11] + ["Missing"]},
            {"venues": {**default.venues, "Sable Quay ": 0}},
            {"venues": {**default.venues, "Sable Quay": 24}},
            {"roster": ["Nora Fenwick"] * 12},
            {"rivals": ["Cairn Racing"]},
            {"liveries": [[256, 0, 0]] * 3},
            {"portraits": {"Nora Fenwick": "../Nora Fenwick.png"}},
            {"sponsors": [{"name": "Tern Signal", "trade": "Radio", "nation": 0,
                           "retainer": 27, "condition": "invalid"}]},
            {"engines": {"displacement": 3000}},
            {"components": {"batch_risk": -1}},
            {"technology": []},
            {"unknown": []},
        )
        for data in bad:
            with self.subTest(data=data):
                self.write_pack(data)
                with self.assertRaisesRegex(ValueError, "Invalid gp1.json"):
                    self.book.action("full-career")
                self.assertEqual(self.book.page, "found")
        for raw in ('{"rules":', '{"rules": {"drop": 0, "drop": 1}}', '[' + ' ' * 512000 + ']'):
            self.pack.write_text(raw, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid gp1.json"):
                configure(self.home)
        self.write_pack({"venues": {**default.venues, "Missing Reserve": 0}})
        with self.assertRaisesRegex(ValueError, "Missing circuit Missing Reserve"):
            self.book.action("full-career")
        self.assertEqual(self.book.page, "found")

    def test_pack_reaches_the_track_and_survives_a_save(self):
        data = json.loads(PRESET.read_text(encoding="utf-8"))
        data["countries"] = [asdict(country) for country in configure().countries]
        data["countries"][1]["name"] = "Dunmere"
        data["components"]["batch_risk"] = 100
        data["calendar"][0] = COURSE
        data["venues"][COURSE] = 1
        self.write_pack(data)
        photo = self.home / "portraits" / "Nora Fenwick.png"
        photo.parent.mkdir()
        art = pg.Surface((240, 238))
        art.fill((4, 117, 168))
        pg.image.save(art, photo)
        track = self.home / "circuits" / f"{COURSE}.json"
        track.parent.mkdir()
        track.write_text(json.dumps({"start_leg": 0, "corners": [
            {"x": x, "y": y} for x, y in ((0, 0), (350, 0), (350, 230), (0, 230))
        ]}), encoding="utf-8")

        c = campaign(self.home)
        w, s = c.world, c.season
        self.assertEqual(c.teams[1:], tuple(data["rivals"]))
        self.assertEqual([d.name for d in c.market.drivers[:12]], data["roster"])
        self.assertEqual(tuple(portrait(c, "Nora Fenwick", 21).get_at((120, 119)))[:3], (4, 117, 168))
        self.assertEqual(s.calendar, data["calendar"])
        self.assertEqual(w.venues.operators[COURSE].contract, c.year)
        self.assertEqual(w.config.countries[w.config.venues[COURSE]].name, "Dunmere")
        self.assertEqual(w.safety.level(c), 3)
        self.assertEqual(w.federation.permits(c), 6)
        self.assertFalse(c.era.rules.refuelling)

        quote = w.sponsors.quote(c, 0, 0, False, 0)
        self.assertEqual((quote.condition, quote.retainer), ("appearance", 36))
        w.sponsors.sign(c, quote)
        motor = w.motors.suppliers(c)[0]
        w.motors.install(c, "Works", motor.key)
        w.innovation.set_brief(c, 0, 2)
        name = data["technology"][0]["name"]
        w.innovation.start(c, 0, name)
        for _ in range(5):
            w.innovation.expedite(c)
        device, = w.innovation.labs[0].roster
        w.innovation.install(c, device)
        c._bind()

        course = s.circuit(ASSETS)
        self.assertEqual(course.path, track)
        practice = Practice(course)
        options = s.race_options()
        custom = options["world_setup"]
        self.assertEqual(custom["invention_ids"][0], device)
        race = GrandPrix(practice, s.laps, s.round_seed(), **options)
        options["world_setup"] = {**custom, "motor_hp": 0, "motor_wear": 100, "mass": 0, "grip": 0, "batch_risk": 0}
        reference = GrandPrix(practice, s.laps, s.round_seed(), **options)
        car, stock = race.cars[0], reference.cars[0]
        self.assertEqual(race.track.path, track)
        self.assertEqual(car.pigment, tuple(data["liveries"][0]))
        self.assertEqual(car.sponsors, ("Tern Signal", "", ""))
        self.assertEqual(s.register.colours, data["liveries"])
        self.assertAlmostEqual(car.rated_power - stock.rated_power, 18 * 745.7)
        self.assertAlmostEqual(car.base_supplier_wear / stock.base_supplier_wear, 1.08)
        self.assertAlmostEqual(car.dry_mass - stock.dry_mass, 12)
        self.assertAlmostEqual(car.chassis_grip - stock.chassis_grip, .017)
        self.assertEqual([health.fault.origin for health in race.health[:2]], ["Batch", "Batch"])

        first = result(c, ORDER)
        self.assertEqual(first.track, COURSE)
        self.assertEqual(first.points, tuple(data["rules"]["points"]))
        for _ in range(11):
            result(c, ORDER)
        winner = s.standings()[0]
        self.assertEqual((winner.points, winner.gross, len(winner.dropped)), (132, 144, 1))
        self.book.career = c
        self.book.save()
        self.pack.write_text('{"rules": {"drop": true}}', encoding="utf-8")

        self.assertEqual(Career.load(self.book.path).season.circuit(ASSETS, 0).path, track)
        reopened = CareerBook(self.home, ASSETS)
        reopened.open()
        twin = reopened.career
        self.assertIsNotNone(twin)
        self.assertEqual(twin.world.record(), w.record())
        self.assertEqual(twin.teams, c.teams)
        self.assertEqual(twin.season.calendar, s.calendar)
        self.assertEqual(twin.season.standings(), s.standings())
        self.assertEqual(twin.season.circuit(ASSETS, 0).path, track)
        self.assertEqual(portrait(twin, "Nora Fenwick", 21).get_at((120, 119)), art.get_at((120, 119)))
