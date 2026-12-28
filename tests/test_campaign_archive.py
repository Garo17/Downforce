"""Verify archive sources against real career operations and the desk's document controls."""

import json
import unittest
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.aerodynamics import Wing
from downforce.career import Career
from downforce.paddock import archive, archive_pages, desk
from downforce.paddock.archive_photo import capture, photo
from downforce.paddock.contracts import Clauses
from downforce.paddock.entries import Invitation
from downforce.paddock.records import load
from downforce.paddock.sheet import Sheet
from downforce.track import ROAD
from tests.campaign_fixture import campaign, result


class ArchiveTest(unittest.TestCase):
    def test_first_winning_tub_keeps_customer_driver_and_serial(self):
        c = campaign()
        world = c.world
        result(c, order=(0, 3, 1, 4, 2, 5))
        winner = archive.first_win(c)
        self.assertEqual((winner.round, winner.entrant), (1, c.teams[0]))
        frame = world.chassis.frames[winner.frame]
        serial = frame.serial

        world.chassis.sell(c, 0, "Palmer Sport")
        world.chassis.overhaul(c, winner.frame)
        guest = world.invitation.candidates(c)[0]
        world.invitation = Invitation(kind="Customer", driver=guest.id, privateer="Palmer Sport")
        c._bind()
        result(c, order=(5, 3, 4, 0, 1, 2))
        reserve = world.invitation.candidates(c)[-1]
        world.invitation = Invitation(kind="Customer", driver=reserve.id, privateer="Palmer Sport")
        c._bind()

        def withdraw(gp):
            gp.reasons[5] = "Withdrawn"

        result(c, order=(3, 4, 0, 1, 2, 5), retired=(5,), prepare=withdraw)

        appearances = list(archive.starts(c, frame=winner.frame))
        self.assertEqual([(r.round, r.seat) for r in appearances], [(1, 0), (2, 5)])
        self.assertEqual((appearances[-1].entrant, appearances[-1].driver), ("Palmer Sport", guest.name))
        self.assertEqual(frame.serial, serial)
        self.assertIn(frame.alias, frame.changes[2])
        self.assertTrue(any("Rebuilt" in change for change in frame.changes))
        self.assertEqual(world.archive.race(1967, 2).engines[5], world.archive.race(1967, 1).engines[0])
        self.assertEqual(world.archive.race(1967, 1).exposures, [])

        old = c.season.records[0]
        times = list(old.finish)
        times[0] = None
        reasons = ("Disqualified", *old.reasons[1:])
        c.season.records[0] = replace(old, order=(*old.order[1:], 0), finish=tuple(times), reasons=reasons)
        self.assertIsNone(archive.first_win(c))
        self.assertEqual(next(archive.starts(c, frame=winner.frame)).result, "Disqualified")

    def test_round_and_film_records_preserve_period_across_reload(self):
        c = campaign()
        record = result(c)
        track = SimpleNamespace(cells=np.full((200, 200), ROAD, dtype=np.uint8))
        track.cells[:, :80] = 0
        cars = [SimpleNamespace(x=45.0+i*5.0, y=47.0+i*.6, heading=.4, wing=Wing(),
                                pigment=(72+i*23, 107, 192), sponsors=("", "", "")) for i in range(6)]
        exposures = capture(SimpleNamespace(track=track, cars=cars), [(1, 2, 3)] * 6)
        c.world.archive.races[0] = replace(c.world.archive.races[0], exposures=exposures)
        raw = json.loads(json.dumps(asdict(c.world.archive)))
        clean = load(archive.Archive, raw)
        clean.validate_career(c)
        early = pg.image.tobytes(photo(clean.races[0].exposures, 0, record, 1967), "RGB")
        modern = pg.image.tobytes(photo(clean.races[0].exposures, 0, record, 1999), "RGB")
        alternate = pg.image.tobytes(photo(clean.races[0].exposures, 4, record, 1967), "RGB")
        self.assertNotEqual(early, modern)
        self.assertNotEqual(early, alternate)
        # A later finisher crosses the same strip of asphalt several seconds
        # later. Its livery must not bleed into the earlier driver's print.
        overlap = list(exposures)
        overlap[1] = replace(exposures[0], y=exposures[0].y + 8, paint=[219, 14, 26])
        self.assertEqual(early, pg.image.tobytes(photo(overlap, 0, record, 1967), "RGB"))
        self.assertNotEqual(early, pg.image.tobytes(photo(overlap, 1, record, 1967), "RGB"))
        raw["races"][0]["exposures"][0]["terrain"] = "t" * 960
        with self.assertRaises(ValueError):
            load(archive.Archive, raw)

    def test_archive_links_resolve_without_changing_career(self):
        c = campaign()
        result(c, order=(0, 3, 4, 1, 2, 5))
        archive_group = next(i for i, (name, _) in enumerate(desk.GROUPS) if name == "Archives")
        b = SimpleNamespace(career=c, page="paddock", group=archive_group, tab=1, knobs={}, confirmation="",
                            dirty=False, notice="")
        before = c.world.record()
        board = desk.render(b)
        self.assertIn("world:arc-first-win", [cmd for cmd, _rect, _label in board.items])
        desk.action(b, "arc-first-win")
        self.assertEqual(b.knobs["arc-frame"], archive.first_win(c).frame)
        desk.action(b, "arc-photo:1967:1:0")
        self.assertEqual(archive.TABS[b.tab], "Photographs")
        desk.action(b, "arc-press:1967:1")
        self.assertEqual(desk.GROUPS[b.group][0], "Media")
        self.assertEqual(b.knobs["press-year"], 1967)

        pg.font.init()
        for tab in archive.TABS:
            screen = pg.Surface((1280, 768))
            archive.render(b, Sheet(screen, (-1, -1), 1999), tab)
        self.assertEqual(c.world.record(), before)

    def test_contract_desk_keeps_each_signature_with_its_own_terms(self):
        c = campaign(sign=False)
        first = Clauses(starts=6)
        renewal = Clauses(starts=9, tests=3)
        c.sign(0, 0, 30, 0, 2, clauses=first)
        c.sign(0, 0, 30, 0, 2, clauses=renewal)
        c.sign(0, 0, 34, 1, 2, clauses=renewal)
        c.sign(0, 2, 60, 0, 2)
        c.sign(1, 1, 30, 0, 2)
        c = Career._decode(json.dumps(c.to_dict()))

        rows = list(archive_pages._driver_terms(c, archive.seasons(c)[-1]))
        original = c.world.contracts.agreements[:3]
        self.assertCountEqual([r.agreement for r in rows if r.agreement in original], original)
        self.assertEqual([a.state for a in original], ["Superseded", "Superseded", "Released"])
        archive_group = next(i for i, (name, _) in enumerate(desk.GROUPS) if name == "Archives")
        b = SimpleNamespace(career=c, page="paddock", group=archive_group, tab=archive.TABS.index("Contracts"),
                            knobs={}, confirmation="", dirty=False, notice="")
        for i, row in enumerate(rows):
            if row.agreement in original:
                a = row.agreement
                with patch.object(Sheet, "write") as write:
                    board = desk.render(b)
                rendered = {call.args[0] for call in write.call_args_list}
                self.assertTrue({
                    f"£{a.salary}k a year   ·   £{a.bonus}k per win   ·   2 yr from 1967",
                    a.state, a.terms.summary(), f"Agent   /   {a.agent}     Awarded £0k",
                    f"Document {i+1} of {len(rows)}",
                }.issubset(rendered))
                self.assertIn(f"world:arc-person:{a.name}", [cmd for cmd, _, _ in board.items])
            desk.action(b, "arc-contract-leaf+")

        desk.action(b, f"arc-person:{original[0].name}")
        self.assertEqual(archive.TABS[b.tab], "Personnel")
        self.assertTrue(b.knobs["arc-person-focus"])

    def test_contract_archive_preserves_carry_over_transfer_and_older_sources(self):
        c = campaign(sign=False)
        clauses = Clauses(target=1)
        c.sign(0, 0, 30, 0, 2, clauses=clauses)
        c.sign(1, 1, 30, 0, 2)
        c.register()
        for _ in range(12):
            result(c, order=(0, 1, 2, 3, 4, 5))
        c.advance()
        agency = c.world.contracts
        bid = next(b for b in agency.bids if b.seat == 0)
        agency.answer(c, bid, "accept")
        raw = c.to_dict()
        c = Career._decode(json.dumps(raw))
        past, live = (list(archive_pages._driver_terms(c, season)) for season in archive.seasons(c))
        name = c.market.drivers[bid.driver].name
        original = next(r for r in past if r.name == name and r.agreement)
        carried = next(r for r in live if r.name == name and r.agreement)
        rival = next(r for r in live if r.name == name and r.agreement is None)
        self.assertEqual((original.agreement.state, original.agreement.award), ("Closed", 5))
        self.assertEqual((carried.agreement.state, carried.agreement.award), ("Transferred", 0))
        self.assertEqual(original.agreement.terms, carried.agreement.terms)
        self.assertIn("2 yr from 1967", original.terms)
        self.assertIn("1 yr from 1968", carried.terms)
        self.assertIn(c.teams[bid.destination//2], rival.affiliation)
        self.assertIn(f"£{bid.salary}k a year", rival.terms)

        agreements = raw["campaign"]["contracts"]["agreements"]
        agreements[:] = [a for a in agreements if a["year"] != 1967]
        legacy = Career._decode(json.dumps(raw))
        older = list(archive_pages._driver_terms(legacy, archive.seasons(legacy)[0]))
        self.assertTrue(all(r.agreement is None for r in older))
        self.assertIn("£30k a year   ·   £0k per win   ·   2 yr remaining",
                      [r.terms for r in older if r.name == name])
        self.assertIn("£30k / yr   ·   £0k / win   ·   2 yr   ·   Fees £0k",
                      [r.terms for r in older if r.name == name and "Signature journal" in r.affiliation])
