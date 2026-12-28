"""GP control cycle plus the medical and licensing effects of its report."""

import json
import unittest
from copy import deepcopy
from dataclasses import replace

from downforce.career import Career
from downforce.grand_prix import GrandPrix
from downforce.incidents import Crash
from downforce.paddock.control import Control, Report, assessment
from downforce.paddock.entries import Invitation
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.storm import Conditions
from downforce.wheel_loss import LIFETIME, WheelLoss
from tests.campaign_fixture import ASSETS, campaign, result


def reload(c):
    return Career._decode(json.dumps(c.to_dict(), allow_nan=False))


def cases(c, levels):
    def prepare(gp):
        gp.world_setup = c.season.grid_options["world_setup"]
        gp.control = Control(reports=[Report(i, 2., 42., 1.35, "front left", level, 35)
                                      for i, level in levels.items()])
    order = tuple(sorted(range(6), key=lambda i: i in levels))
    return result(c, order=order, retired=levels, prepare=prepare)


class HospitalTests(unittest.TestCase):
    def test_severity_and_protection(self):
        def injury(speed, seed, level=1, venue=0):
            impact = Crash(0, 10.0, "wall", speed, 3., "front", "left", 1.35, 0., 0.)
            return assessment(impact, seed, level, venue).medical
        self.assertEqual({injury(v, seed) for v in range(16, 71) for seed in range(16)}, set(range(6)))
        early = [injury(54, seed) for seed in range(100)]
        late = [injury(54, seed, 5, 3) for seed in range(100)]
        self.assertGreater(sum(early), sum(late))
        self.assertIn(5, early)
        self.assertNotIn(5, late)

    def test_temporary_reserve_and_adapted_car(self):
        c = campaign()
        first = c.market.seats[0]
        cases(c, {0: 3, 1: 1})
        self.assertEqual(c.market.seats[0], first)
        self.assertNotIn(first.driver, c.season.race_options()["world_setup"]["people"])
        self.assertEqual(c.world.venues.operators["Goldstone"].incidents, 1)
        sub = c.season.register.filed.people[0]
        c = reload(c)
        scored = result(c, (0, 1, 2, 3, 4, 5))
        self.assertEqual(scored.entry.people[0], sub)
        self.assertEqual(scored.points[0], 9)
        self.assertEqual(c.season.register.filed.people[1], 1)
        table = {row.index: row for row in c.season.standings()}
        self.assertEqual((table[sub].points, table[sub].starts), (9, 1))
        self.assertEqual((table[0].points, table[0].starts), (0, 1))
        for _ in range(7):
            result(c)
        self.assertEqual(c.season.register.filed.people[0], 0)
        self.assertTrue(c.season.grid_options["world_setup"]["adapted"][0])
        self.assertIn("adapted", c.world.safety.summary(c, first.driver))
        self.assertEqual(c.world.safety.cases, reload(c).world.safety.cases)

    def test_unfit_veterans_cannot_return_after_winter(self):
        c = campaign()
        victims = [c.market.seats[i].driver for i in (0, 2, 4)]
        for _ in range(11):
            result(c)
        # The last round can be leased to a one-off, so use the permanent pair and car 11.
        cases(c, {0: 5, 2: 4, 4: 3})
        c = reload(c)
        c.advance()
        c = reload(c)
        for uid in victims[:2]:
            self.assertTrue(c.market.drivers[uid].retired)
            self.assertIsNone(c.market.seat(uid))
        self.assertFalse(c.world.safety.fit(c, victims[2]))
        self.assertFalse(set(victims) & {p.id for p in Invitation.candidates(c)})

    def test_many_temporary_vacancies_keep_six_licences(self):
        c = campaign()
        for _ in range(3):
            prior = set(c.season.race_options()["world_setup"]["people"])
            cases(c, {i: 2 for i in range(6)})
            c = reload(c)
            following = set(c.season.race_options()["world_setup"]["people"])
            self.assertFalse(prior & following)
            self.assertEqual(len(following), 6)
        self.assertGreater(c.world.safety.reinforcements, 0)

    def test_investment_and_automatic_safety_floor(self):
        c = campaign()
        initial = c.world.safety.level(c)
        c.world.safety.sponsor(c)
        with self.assertRaises(ValueError):
            c.world.safety.sponsor(c)
        c.world.safety.voted = 2
        self.assertGreater(c.world.safety.level(c), initial)
        c.market.year = 1999
        self.assertEqual(c.world.safety.level(c), 5)


class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = campaign()
        cls.options = c.season.race_options()
        cls.p = Practice(c.season.circuit(ASSETS))
        cls.p.run()
        if cls.p.error:
            raise ValueError(cls.p.error)

    def gp(self):
        return GrandPrix(self.p, 1, 1234, weather="dry", **deepcopy(self.options))

    def impact(self):
        g = self.gp()
        for _ in range(490):
            g.step()
        g.reliability.incidents.crashes.append(
            Crash(2, g.race.elapsed, "wall", 47., 3., "front", "left", 1.35, 100., 25.))
        g.step()
        self.assertIn(2, g.race.retired)
        self.assertEqual(g.reasons[2], "Medical stop")
        self.assertTrue(g.control.pending and g.control.objectors and g.alert)
        return g

    def wheel_on_track(self, gp):
        gp.countdown = 0
        gp.step()
        source = gp.race.active[-1]
        gp.reasons[source] = "Loose wheel"
        gp.race.retire(source)
        x, y = map(float, gp.track.gates[1].center)
        gp.cars[source].wheel_loss = WheelLoss(
            "FR", gp.race.elapsed, x, y, gp.track.height_at(x, y), 0, 0, 0, 0, 0, False,
        )
        return source

    def test_standalone_caution_ends_when_wheel_expires(self):
        g = GrandPrix(self.p, 1, 1234, reliability="off")
        source = self.wheel_on_track(g)
        self.assertFalse(g.wheel_obstructions)
        g.step()
        self.assertEqual([wheel.source for wheel in g.wheel_obstructions], [source])
        self.assertTrue(all(g.instructions[i] == "hold" for i in g.race.active))
        self.assertTrue(all(g.effective[i] <= 0.64 for i in g.race.active))
        frame = Conditions.sample(g, g.race.active[0])
        self.assertEqual(frame.wheel_obstructions, g.wheel_obstructions)
        self.assertFalse(frame.hazards)
        g.race.elapsed += LIFETIME
        g.step()
        self.assertFalse(g.wheel_obstructions)
        self.assertIn("Green flag. Loose wheel clear.", [msg for _, msg, _ in g.board])

    def test_wheel_caution_restores_and_preserves_other_flags(self):
        g = self.gp()
        source = self.wheel_on_track(g)
        g.step()
        self.assertEqual(g.control.flag(g), "YELLOW")
        twin = self.gp()
        restore(twin, json.loads(json.dumps(snapshot(g))))
        self.assertEqual(twin.wheel_obstructions, g.wheel_obstructions)
        self.assertEqual(twin.control.flag(twin), "YELLOW")
        for _ in range(12):
            g.step()
            twin.step()
        self.assertEqual(snapshot(g), snapshot(twin))
        self.assertEqual(sum(msg == "Yellow flag. Loose wheel on track." for _, msg, _ in twin.board), 1)

        g.control.pending = True
        self.assertEqual(g.control.flag(g), "RED")
        g.control.pending = False
        g.control.caution(g, 8)
        car = g.cars[source]
        car.wheel_loss = replace(car.wheel_loss, x=-100, y=-100)
        g.step()
        self.assertFalse(g.wheel_obstructions)
        self.assertEqual(g.control.flag(g), "YELLOW")
        self.assertIn("Loose wheel clear.", [msg for _, msg, _ in g.board])
        self.assertNotIn("Green flag. Loose wheel clear.", [msg for _, msg, _ in g.board])

    def test_stoppage_and_dispute_replay(self):
        g = self.impact()
        data = json.loads(json.dumps(snapshot(g)))
        twin = self.gp()
        restore(twin, data)
        self.assertEqual(g.control, twin.control)
        self.assertTrue(twin.control.pending)
        for gp in (g, twin):
            first = gp.control.delay
            gp.control.dispute(gp)
            self.assertGreater(gp.control.delay, first)
            gp.control.release(gp)
            self.assertFalse(gp.control.boycotts)
            self.assertEqual(gp.control.flag(gp), "YELLOW")
            for _ in range(90):
                gp.step()
        self.assertEqual(snapshot(g), snapshot(twin))
        data["control"]["reports"][0]["car"] = 6
        with self.assertRaises(ValueError):
            restore(self.gp(), data)

    def test_driver_boycott_and_team_withdrawal(self):
        g = self.impact()
        g.control.release(g)
        self.assertTrue(g.control.boycotts)
        for i in g.control.boycotts:
            self.assertEqual(g.reasons[i], "Boycott")
            self.assertIn(i, g.race.retired)
        g = self.gp()
        g.control.withdraw(g)
        self.assertEqual(g.race.active, (2, 3, 4, 5))
        self.assertEqual(g.reasons[:2], ["Withdrawn", "Withdrawn"])
        twin = self.gp()
        restore(twin, json.loads(json.dumps(snapshot(g))))
        self.assertEqual(twin.race.active, g.race.active)
        self.assertEqual(twin.control.withdrawn, [0, 1])

    def test_adverse_conditions_and_rejected_protest(self):
        g = self.gp()
        g.control.dispute(g)
        self.assertFalse(g.control.pending)
        self.assertEqual(g.control.conceded, 0)
        g.weather.sectors = (.52, .89, .71)
        g.weather.rain = .9
        g.race.elapsed = 24.
        g.control.inspect(g)
        self.assertTrue(g.control.pending)
        self.assertIn("Standing water", g.control.message)
