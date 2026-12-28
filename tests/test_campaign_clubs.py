"""Season-opening ledgers, engineering rivals and junior careers."""
import json
import unittest
from types import SimpleNamespace

from downforce.career import Career
from downforce.driver_learning import DriverLearning
from downforce.paddock import archive_pages, desk, profiles, team
from tests.campaign_fixture import campaign, result


def resume(c):
    return Career._decode(json.dumps(c.to_dict(), allow_nan=False))


class ClubTests(unittest.TestCase):
    def test_pre_founding_rivalries_survive_and_guide_the_first_briefs(self):
        c = resume(campaign())
        past = c.world.past
        self.assertEqual(len(past.grids), 20)
        for i, grid in enumerate(past.grids):
            self.assertEqual([t.name for t in grid], past.races[2*i].teams)
            self.assertEqual([past.people[uid].name for t in grid for uid in t.members], past.races[2*i+1].names)
        left, right, _ = past.survivors()
        rivalry = past.rivalry(left.name, right.name)
        self.assertGreater(rivalry.years, 0)
        self.assertEqual(rivalry.ahead, past.rivalry(right.name, left.name).behind)
        self.assertEqual(c.world.innovation.labs[1].target, left.response(right))
        self.assertEqual(c.world.innovation.labs[2].target, right.response(left))
        self.assertTrue(any(rivalry.score in s for s in archive_pages._history(c, left.name)))
        self.assertEqual([e.owner for e in c.world.treasury.companies], [left.partner, right.partner])
        staff = archive_pages._staff_rows(c)
        closed = next(t for t in past.grids[0] if t.name not in {k.name for k in past.clubs})
        row = next(r for r in staff[closed.engineer] if r[0] == 1947 and r[2] == closed.name)
        self.assertTrue(any("folds" in msg for msg in archive_pages._history(c, closed.name)))
        b = SimpleNamespace(career=c, page="paddock", group=6, tab=3, knobs={}, confirmation="",
                            dirty=False, notice="")
        desk.action(b, row[4])
        self.assertEqual((b.tab, b.knobs["historic-race"], b.knobs["cup-entries"]), (6, 0, True))
        self.assertIn("world:cup-entries", [cmd for cmd, rect, label in desk.render(b).items])
        desk.action(b, "cup-entries")
        self.assertFalse(b.knobs["cup-entries"])

    def test_junior_champion_keeps_licence_sponsor_and_training(self):
        c = campaign()
        academy = c.world.academy
        club = academy.clubs[0]
        champion = academy.active[0]
        club.contract[0] = 3
        old_ids = [(d.id, d.name) for d in c.market.drivers]
        b = SimpleNamespace(career=c, knobs={"club": 0})
        fee = team.academy_fee(c, club)
        before = club.cash
        funds = c.funds
        team.action(b, "sponsor-junior", "Junior team")
        self.assertEqual((club.cash, c.funds), (before + fee, funds - fee))
        self.assertIn(champion.name, academy.proteges)
        history = DriverLearning()
        history.visits[1][2] = 5
        history.scores[1][2] = .33
        c.world.memories[champion.name] = history.to_dict()
        for _ in range(12):
            result(c)
        self.assertEqual(academy.grids[0][0].cash, before+fee)
        self.assertEqual(academy.grids[0][0].contract[0], 3)
        self.assertEqual(academy.races[-1].titles[0], champion.name)
        self.assertNotIn(champion, academy.active)
        self.assertEqual(champion.starts, 3)
        c.advance()
        self.assertEqual([(d.id, d.name) for d in c.market.drivers[:len(old_ids)]], old_ids)
        self.assertGreaterEqual(champion.market_id, len(old_ids))
        d = c.market.drivers[champion.market_id]
        self.assertEqual((d.name, d._pace), (champion.name, champion.skill))
        self.assertEqual(list(profiles._records(c, d)), [(academy, champion)])
        self.assertEqual(c.world.nation(c, d.id), champion.country)
        c.sign(0, d.id, d.ask, 0, 1)
        teammate = min(c.world.invitation.candidates(c), key=lambda p: p.ask)
        c.sign(1, teammate.id, teammate.ask, 0, 1)
        c.register()
        c = resume(c)
        self.assertEqual(c.world.nation(c, d.id), champion.country)
        self.assertEqual(c.season.grid_options["training"][0], history.to_dict())
        self.assertEqual(c.season.grid_options["world_setup"]["people"][0], d.id)
        self.assertIn(club.name, archive_pages._teams(c))
        self.assertEqual(archive_pages._staff_rows(c)[club.manager][0][2], club.name)
        self.assertFalse(any(p.name == champion.name for p in c.world.academy.active))

    def test_grid_membership_cannot_be_rewritten_after_classification(self):
        c = campaign()
        data = c.to_dict()
        data["campaign"]["past"]["grids"][0][0]["members"].reverse()
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(data))
