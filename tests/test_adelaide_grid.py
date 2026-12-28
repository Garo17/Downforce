"""Traffic decisions, independent of spectator controls and rendering."""

import math
import unittest
from itertools import pairwise
from unittest.mock import patch

import numpy as np

from downforce import grid_pedals, grid_racecraft, neural
from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import DT, ENTRIES, GridRace
from downforce.grid_policy import DECISION_TICKS
from downforce.grid_senses import INPUTS
from downforce.track import Track


class GridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def setUp(self):
        self.race = GridRace(self.track)

    def test_engine_follows_the_entry_number_instead_of_start_position(self):
        specs = [car.engine_spec for car in self.race.cars]
        self.assertEqual(specs[::2], specs[1::2])
        self.assertEqual(len(set(specs)), 13)
        self.assertEqual(
            [s.cylinders for s in specs[::2]], [10, 12, *([8] * 9), 12, 10]
        )
        self.assertTrue(
            all(s.voice_1989 and s.litres == 3.5 and s.turbo is None for s in specs)
        )

    def test_green_lights(self):
        race = self.race
        self.assertEqual(sorted(race.order), list(range(26)))
        self.assertEqual(race.order[13], 0)
        self.assertTrue(all(c.clear_of_barriers(self.track) for c in race.cars))
        self.assertLess(max(race.progress), -2.4)
        for _ in range(240):
            race.step()
        self.assertTrue(all(c.speed > 0 for c in race.cars))
        self.assertGreater(max(race.progress), 0)
        self.assertLess(min(race.progress), 0)
        self.assertFalse(race.passes or race.contacts or race.invalid)

    def test_networks_drive_the_field_without_reading_solo_plans(self):
        with patch(
            "downforce.adelaide_driver.AdelaideDriver.__init__",
            side_effect=AssertionError,
        ):
            race = GridRace(self.track)
            with (
                patch.object(
                    grid_pedals, "predict", return_value=(0.7, 0.21, 1)
                ) as pedals,
                patch.object(neural, "predict", return_value=(0, 0, -0.52)) as wheel,
                patch.object(
                    grid_racecraft, "challenges", wraps=grid_racecraft.challenges
                ) as pairs,
            ):
                for _ in range(4):
                    race.step()
                self.assertEqual(
                    (pedals.call_count, wheel.call_count, pairs.call_count), (26, 26, 1)
                )
                for pilot, car in zip(race.pilots, race.cars):
                    self.assertEqual(pilot.command, (0.7, 0.21, -0.52))
                    self.assertEqual(car.gear, 2)
                    self.assertGreater(pilot.gas, 0)
                    self.assertGreater(pilot.brake, 0)
                    self.assertLess(pilot.steer, 0)

    def test_restart_preserves_the_model_and_resets_each_car(self):
        second = GridRace(self.track)
        self.assertIs(second.pilots[0].net, self.race.pilots[0].net)
        self.assertIsNot(second._history, self.race._history)
        self.assertIs(second.pilots[0].features, self.race.pilots[0].features)
        for race in (self.race, second):
            for _ in range(60):
                race.step()
        self.assertEqual(self.race.progress, second.progress)
        self.assertEqual(
            [p.command for p in self.race.pilots], [p.command for p in second.pilots]
        )

    def test_numbered_drivers_have_independent_control_networks(self):
        pilots = self.race.pilots
        for key in ("pedals", "steering"):
            nets = [getattr(p.net, key) for p in pilots]
            self.assertEqual(len({net[-2].tobytes() for net in nets}), 26)
            for a, b in pairwise(nets):
                for x, y in zip(a, b, strict=True):
                    self.assertFalse(x.flags.writeable)
                    self.assertFalse(np.shares_memory(x, y))
        # Drivers 07 and 13 started from the same profile.
        inputs = (0.15, 0.2, -0.1, 0, 0.5, 0.03)
        self.assertNotEqual(
            neural.predict(inputs, params=pilots[0].net.steering)[2],
            neural.predict(inputs, params=pilots[6].net.steering)[2],
        )
        with patch("downforce.adelaide_grid.ENTRIES", ENTRIES[::-1]):
            reversed_grid = GridRace(self.track)
        self.assertNotEqual(reversed_grid.order, self.race.order)
        for i, pilot in enumerate(pilots):
            self.assertIs(reversed_grid.pilots[i].net, pilot.net)

    def test_practice_uses_shared_controller_and_current_observations(self):
        race = GridRace(self.track, observation_ms=0, personal=False)
        self.assertIs(race.pilots[0].net.steering, neural.weights())
        self.assertIs(race.pilots[0].net.pedals, grid_pedals.weights())
        for _ in range(DECISION_TICKS):
            race.step()
        race.cars[0].yaw_rate = 0.35
        race.step()
        self.assertEqual(race.observations[0].yaw_rate, 0.35)
        self.assertEqual(race.observations[0].progress, race.progress[0])

    def test_each_driver_uses_one_delayed_instant_for_controls_traffic_and_memory(self):
        race = self.race
        delays = [p.delay_ticks for p in race.pilots]
        self.assertGreater(len(set(delays)), 2)
        self.assertTrue(all(0.140 <= d * DT <= 0.200 for d in delays))
        self.assertTrue(any(d % DECISION_TICKS for d in delays))
        lead, follower = next(
            (a, b) for a, b in pairwise(race.order) if delays[a] != delays[b]
        )
        pilot = race.pilots[follower]
        with (
            patch.object(pilot, "inputs", wraps=pilot.inputs) as controls,
            patch.object(pilot, "observe_traffic", wraps=pilot.observe_traffic) as traffic,
            patch.object(race.memory, "step", wraps=race.memory.step) as memory,
        ):
            # Stamp every physics tick, including those between decisions.
            for tick in range(41):
                for car in race.cars:
                    car._long_g = tick / 100
                race.step()
                decision = tick - tick % DECISION_TICKS
                rows = memory.call_args.args[0]
                for i, delay in enumerate(delays):
                    stamp = max(0, decision - delay) / 100
                    self.assertEqual(race.observations[i].long_g, stamp)
                    self.assertEqual(rows[i][INPUTS.index("long_g")], stamp / 2)
                    self.assertEqual(race.pilots[i].delay, delay * DT)
                _, _, own, ahead, _ = traffic.call_args.args
                self.assertIs(own, race.observations[follower])
                self.assertIs(own, controls.call_args.args[0])
                self.assertIs(ahead, race.fields[follower].cars[lead])
                self.assertEqual(ahead.long_g, own.long_g)
                self.assertEqual(
                    rows[follower][INPUTS.index("front_deceleration")], -own.long_g / 2
                )

    def test_ego_traffic_and_gear_are_delayed_together(self):
        race = GridRace(self.track, observation_ms=100)
        lead, follower = race.order[:2]
        pilot = race.pilots[follower]
        with (
            patch.object(grid_pedals, "predict", return_value=(0.0, 0.0, 1)) as pedals,
            patch.object(
                pilot, "observe_traffic", wraps=pilot.observe_traffic
            ) as traffic,
            patch.object(grid_racecraft, "challenges", return_value=[0] * 26) as pairs,
        ):
            race.step()
            initial = traffic.call_args.args
            self.assertEqual(initial[2].gear, 1)
            self.assertEqual(race.cars[follower].gear, 2)
            for _ in range(3):
                race.step()
            car = race.cars[lead]
            car.vx, car.vy = 12 * math.cos(car.heading), 12 * math.sin(car.heading)
            car._long_g = -0.8
            car.x += math.cos(car.heading)
            car.y += math.sin(car.heading)
            race.step()
            live_gap = race.progress[lead] - race.progress[follower]
            self.assertGreater(live_gap, initial[1] + 0.9)
            while race.ticks < 16:
                race.step()
            self.assertEqual(traffic.call_args.args, initial)
            self.assertEqual(pairs.call_args.args, pairs.call_args_list[0].args)
            self.assertEqual(race.cars[follower].gear, 2)
            self.assertEqual(pedals.call_args_list[-26 + follower].args[2], 1)
            race.step()
            _, gap, own, ahead, _ = traffic.call_args.args
            self.assertAlmostEqual(gap, live_gap)
            self.assertEqual((own.gear, ahead.long_g), (2, -0.8))
            self.assertAlmostEqual(ahead.speed, 12)
            self.assertNotEqual(pairs.call_args.args, pairs.call_args_list[0].args)
            self.assertEqual(pedals.call_args_list[-26 + follower].args[2], 2)
            self.assertEqual(race.cars[follower].gear, 3)

    def test_side_by_side_does_not_count_as_a_pass(self):
        race = self.race
        a, b = race.order[:2]
        race.progress[a] = 100
        for gap in (1, -1, 3):
            race.progress[b] = 100 + gap
            race._classify()
            self.assertFalse(race.passes)
        race.progress[b] = 105
        race._classify()
        race._classify()
        self.assertEqual(len(race.passes), 1)
        self.assertEqual((race.passes[0].driver, race.passes[0].rival), (b, a))
        race.finish[b] = 260.0
        race.progress[a] = 110
        race._classify()
        self.assertEqual(race.order[0], b)
        self.assertEqual(len(race.passes), 1)

    def test_attack_driver_clips_the_chicane_and_catches_a_slide(self):
        # Run a clear lap as far as East Terrace on the actual tyre model.
        pilot = self.race.pilots[0]
        car = self.race.cars[0]
        for i in self.race.active[1:]:
            self.race.retire(i, "Withdrawn")
        kerb = False
        slide = False
        for _ in range(35 * 120):
            self.race.step()
            self.assertFalse(car.contact)
            if pilot.index is None:
                continue
            if 175 < pilot.index < 250:
                # Kerb lips are at least 16 mm. Road seams are at most 8 mm.
                kerb |= any(w[5] > 0.012 and w[6] for w in car._contacts)
            if 640 < pilot.index < 850:
                side = car.vy * math.cos(car.heading) - car.vx * math.sin(car.heading)
                slide |= abs(side) > 0.105 * car.speed
            if 860 < pilot.index < 900:
                break
        self.assertTrue(kerb)
        self.assertTrue(slide)
        self.assertTrue(860 < pilot.index < 900)
        self.assertGreater(car.speed, 20)

    def test_polesitter_clears_wakefield_with_room_to_accelerate(self):
        # A stalled leader here blocks the entire field on the first lap.
        i = self.race.order[0]
        for j in self.race.order[1:]:
            self.race.retire(j, "Withdrawn")
        pilot, car = self.race.pilots[i], self.race.cars[i]
        for _ in range(30 * 120):
            self.race.step()
            self.assertFalse(car.contact)
            if 740 < pilot.index < 760:
                break
        self.assertTrue(740 < pilot.index < 760)
        self.assertGreater(car.speed, 20)

    def test_two_lanes_only_and_clear_before_merging(self):
        race = self.race
        a, b, c = race.order[:3]
        for k, i in enumerate((a, b, c)):
            race.progress[i] = 2070 - 10 * k
            race.cars[i].heading = 0
            race.cars[i].vx = 62 + k * 3
        race._traffic()
        self.assertEqual(race.duels, {b: a})
        self.assertEqual([race.pilots[i].lane for i in (a, b, c)], [-1, 1, 0])
        self.assertGreater(race.pilots[c].check, 0)
        race.progress[b] = 2072
        race._traffic()
        self.assertEqual(race.duels, {b: a})
        race.progress[b] = 2110
        race.progress[c] = 1950
        race._traffic()
        self.assertFalse(race.duels)
        self.assertTrue(all(p.lane == 0 for p in race.pilots))

    def test_attack_requires_a_run_and_room_in_the_city(self):
        pilot = self.race.pilots[0]
        for s, gap, closing, mode in (
            (550, 10, 4, 1),
            (1322, 15, 2.5, 2),
            (3360, 12, 3, 4),
        ):
            with self.subTest(station=s):
                self.assertEqual(pilot.challenge(s, gap, closing, 35), mode)
                self.assertIsNone(pilot.challenge(s, gap, 0, 35))
                self.assertIsNone(pilot.challenge(s, 23, closing, 35))
                if mode != 4:
                    self.assertIsNone(pilot.challenge(s, gap, closing, 8))
        self.assertIsNone(pilot.challenge(200, 9, 4, 30))
        # Late closing under brakes should not trigger a dive at Turn 9.
        self.assertIsNone(pilot.challenge(1322, 14, 6, 30))
        self.assertIsNone(pilot.challenge(1380, 14, 2.5, 30))
        steady = self.race.pilots[2]
        self.assertIsNone(steady.challenge(550, 10, 4, 35))
        self.assertIsNotNone(steady.challenge(2000, 15, 2, 35))

    def test_keep_inside_line_when_the_lead_changes(self):
        race = self.race
        leader, attacker = race.order[:2]
        for i, s, speed in ((leader, 555, 48), (attacker, 545, 52)):
            race.cars[i].heading = 0
            race.cars[i].vx = speed
            race.progress[i] = s
        race._traffic()
        self.assertEqual(race.duels, {attacker: leader})
        race.progress[leader], race.progress[attacker] = 660, 662
        race._traffic()
        a, b = race.pilots[attacker], race.pilots[leader]
        self.assertEqual((a.lane, b.lane), (1, -1))
        # Opposite learned steering targets stay separated through the apex.
        self.assertGreater(
            a.features[660].line(a.lane, a.queue)
            - b.features[660].line(b.lane, b.queue),
            4,
        )
        self.assertGreater(b.check, 0)
        self.assertEqual(a.check, 0)
        race.progress[attacker] = 672
        race._traffic()
        self.assertFalse(race.duels)
        self.assertEqual((a.lane, b.lane), (0, 0))

    def test_contact_counts_once_per_incident(self):
        race = self.race
        a, b = [race.cars[i] for i in race.order[:2]]
        for race.elapsed in (1, 1.05, 1.1, 2):
            b.x, b.y, b.heading = a.x, a.y, a.heading
            race._collisions()
        self.assertEqual(race.contacts, 2)
