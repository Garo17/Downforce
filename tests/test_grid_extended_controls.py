"""Control effects of the five extra outputs on a DF-89 driver."""

import math
import unittest
from unittest.mock import patch

from downforce import grid_pedals
from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import GridRace
from downforce.grid_memory import Intent
from downforce.grid_policy import DT, Observation, Pilot
from downforce.grid_senses import Field
from downforce.track import Track

NEUTRAL = Intent(*([0.0] * 11))


class ExtendedControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.race = GridRace(cls.track, recurrent=False)
        cls.road = cls.race.road
        cls.car = cls.race.cars[0]

    def driver(self, **predictions):
        driver = Pilot(self.road, 0, observation_ms=100)
        driver.anticipate(NEUTRAL._replace(**predictions), 40)
        return driver

    def observed(self, station=550, speed=40, side=0):
        dx, dy = self.road.tangent[station]
        x, y = self.road.points[station]
        return Observation.capture(self.car, station, self.race.pilots[0])._replace(
            x=x,
            y=y,
            heading=math.atan2(dy, dx),
            speed=speed,
            vx=speed * dx - side * dy,
            vy=speed * dy + side * dx,
        )

    def test_turn_in_aggression_preserves_unwind_and_opposite_lock(self):
        def step(aggression, start=0, yaw=0):
            p = self.driver(steering_aggression=aggression)
            p.ticks = 1  # Between decisions, with the same target angle.
            p.steer = start
            p.command = (0, 0, 0.5)
            return p.controls(self.car, self.observed()._replace(yaw_rate=yaw))[2]

        self.assertLess(step(0), step(0.5))
        self.assertLess(step(0.5), step(1))
        self.assertAlmostEqual(step(0.5), 0.5 * self.driver().correction_rate)
        self.assertEqual(step(1, 0.8), step(0, 0.8))
        self.assertEqual(step(1, -0.1), step(0, -0.1))
        self.assertEqual(step(1, yaw=-0.5), step(0, yaw=-0.5))

    def test_throttle_recovery_only_during_post_slide_pickup(self):
        def step(recovery, side, age=1, gas=1):
            p = self.driver(throttle_recovery=recovery)
            p.inputs(self.observed(side=side))
            p.ticks = age
            p.gas = 0.5
            p.command = (gas, 0, 0)
            return p.controls(self.car, self.observed())[0]

        self.assertEqual(step(0, 0), step(1, 0))
        self.assertLess(step(0, 5), step(1, 5))
        self.assertEqual(step(0, 5, gas=0), step(1, 5, gas=0))
        expired = round(0.4 / DT) + 1
        self.assertEqual(step(0, -5, expired), step(1, -5, expired))

    def test_speed_preference_modifies_only_a_falling_approach_profile(self):
        def delta(target, station):
            p = self.driver(entry_speed=target / 80)
            return p.inputs(self.observed(station))[0][0]

        base = delta(0, 550)
        self.assertLess(delta(25, 550), base)
        self.assertGreater(delta(50, 550), base)
        self.assertLessEqual(abs(delta(80, 550) - base), 0.20001)
        self.assertEqual(delta(25, 651), delta(50, 651))

    def test_extra_reaction_margin_tapers_out_on_the_straight(self):
        def delta(delay, speed):
            p = Pilot(self.road, 0, observation_ms=delay)
            p.anticipate(NEUTRAL, 40)
            p.features = (p.features[0]._replace(speed=speed),) * self.road.n
            return p.inputs(self.observed()._replace(long_g=0))[0][0]

        self.assertAlmostEqual(delta(100, 40), 0.0)
        self.assertAlmostEqual(delta(150, 40), -0.675)
        self.assertAlmostEqual(delta(200, 40), -1.35)
        self.assertEqual(delta(100, 78), delta(200, 78))

    def test_emergency_braking_needs_closing_traffic_and_respects_a_stop(self):
        car = self.observed()

        def decision(urgency, speed, limit=None):
            p = self.driver(emergency=urgency)
            p.limit = limit
            p.observe_traffic(550, 16, car, car._replace(speed=speed), 0)
            with patch.object(grid_pedals, "predict", return_value=(0.75, 0, 0)):
                return p._decide(car, self.car)[:2]

        self.assertEqual(decision(1, 50), decision(0, 50))
        self.assertGreater(decision(0, 20)[0], 0)
        self.assertEqual(decision(1, 20), (0, 1))
        gas, brake = decision(0, 50, 0)
        self.assertEqual(gas, 0)
        self.assertGreaterEqual(brake, 0.38)

    def test_aborting_a_pass_keeps_both_lanes_until_clear_and_pauses_retry(self):
        r = GridRace(self.track, recurrent=False)
        leader, attacker = r.order[:2]
        for i in r.order[2:]:
            r.retire(i, "Withdrawn")
        for i, speed in ((leader, 55), (attacker, 58)):
            r.cars[i].heading = 0
            r.cars[i].vx = speed
        r.progress[leader], r.progress[attacker] = 2060, 2050
        r._traffic()
        self.assertEqual(r.duels, {attacker: leader})
        p = r.pilots[attacker]
        p.anticipate(NEUTRAL._replace(abandon=1), 58)
        r.progress[attacker] = 2057
        r._traffic()
        self.assertGreater(p.check, 0)
        self.assertEqual((p.lane, r.pilots[leader].lane), (1, -1))
        p.anticipate(NEUTRAL, 58)
        # A driver with a longer reaction delay can still see an overlap.
        old = Field(r.observations, r.active, r.distance)
        r.progress[attacker] = 2050
        current = Field(r.observations, r.active, r.distance)
        r.fields = [current] * len(r.cars)
        r.fields[leader] = old
        r._traffic()
        self.assertEqual(r.duels, {attacker: leader})
        r.fields[leader] = current
        r._traffic()
        self.assertFalse(r.duels)
        self.assertEqual((p.lane, r.pilots[leader].lane), (0, 0))
        p.ticks += round(0.4 / DT)
        r._traffic()
        self.assertEqual(r.duels, {attacker: leader})
