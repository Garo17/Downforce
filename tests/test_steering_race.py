"""Racks stay with their cars through impacts, pit work and race checkpoints."""

import json
import unittest
from pathlib import Path

from downforce.contact_data import Strike
from downforce.damage import repair_time
from downforce.engine_pool import EnginePool
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.steering import JOBS, Steering, stock
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid

PAIR = ((0, 2, 0.78, 0.62, -0.2), (2, 0, 0, 0, 0))


class SteeringRace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def race(self, year=1994, **options):
        return GrandPrix(self.practice, 5, 39, engines=EnginePool(), era=EraGrid(year, False), **options)

    def test_rain_restart_preserves_hands_linkage_fluid_and_rack_jobs(self):
        def start():
            return self.race(weather="rain", steering_setup=PAIR)

        gp = start()
        self.assertEqual(len({id(car.rack) for car in gp.cars}), 6)
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=JOBS)])
        for _ in range(805):
            gp.step()
        gp.cars[1].rack.select(1)
        raw = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        self.assertEqual(len(raw["racks"]), 6)
        twin = start()
        restore(twin, raw)
        self.assertEqual(snapshot(twin), raw)
        self.assertEqual(twin.cars[1].rack.mode, 1)
        self.assertEqual(twin.pits.plans[0][0].repairs, JOBS)
        for _ in range(240):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(gp))

    def test_isolating_pump_on_track_drains_assistance_and_reconnection_restores_it(self):
        gp = self.race()
        car = gp.cars[0]
        car.rack.select(2)
        for _ in range(950):
            gp.step()
        self.assertGreater(car.rack.assist, 0.4)
        car.hydraulics.select(2)
        for _ in range(1500):
            gp.step()
            if car.rack.fault == "Lost assistance" and abs(car.rack.angle) > 0.75:
                break
        self.assertEqual(car.rack.assist, 0)
        self.assertGreater(abs(car.rack.angle), 0.75)
        self.assertIn(0, gp.race.active)
        self.assertGreater(gp.cars[1].rack.assist, 0)
        car.hydraulics.select(0)
        for _ in range(360):
            gp.step()
        self.assertGreater(car.rack.assist, 0.4)
        self.assertGreater(car.rack.pressure, 100)

    def test_pre_steering_checkpoint_uses_period_equipment(self):
        for year in (1967, 1994):
            gp = self.race(year)
            for _ in range(510):
                gp.step()
            data = snapshot(gp)
            del data["racks"]
            twin = self.race(year)
            restore(twin, json.loads(json.dumps(data)))
            self.assertEqual(twin.cars[0].rack, Steering(year, *stock(year)))
            self.assertEqual(snapshot(twin), data)
            twin.step()

    def test_invalid_last_rack_cannot_change_first_car(self):
        gp = self.race(steering_setup=PAIR)
        original = snapshot(gp)
        for key, bad in (("year", 1993), ("index", 0), ("mode", 4), ("bent", -2), ("servo", 1.01)):
            data = json.loads(json.dumps(original))
            data["racks"][0]["wear"] = 0
            data["racks"][-1][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                restore(gp, data)
            self.assertEqual(original, snapshot(gp))

    def test_trial_rack_only_changes_when_pit_work_completes(self):
        gp = self.race(reliability="trial")
        rack = gp.cars[0].rack
        self.assertGreater(rack.play, 0)
        self.assertGreater(rack.bent, 0)
        self.assertEqual([repair_time((job,)) for job in JOBS], [12, 8])
        self.assertEqual(repair_time(JOBS), 20)
        rack.servo = 0.9
        gp.cars[0].hydraulics.wear = 0.8
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=JOBS)])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        gp.race.elapsed = ENTRY + visit.service - 0.1
        gp.pits.tick()
        self.assertGreater(rack.play, 0)
        gp.race.elapsed += 0.2
        gp.pits.tick()
        self.assertTrue(visit.fitted)
        self.assertEqual(rack.config, stock(1994))
        self.assertEqual(gp.cars[0].hydraulics.wear, 0.8)
        self.assertGreater(gp.cars[1].hydraulics.leak, 0)
        with self.assertRaises(ValueError):
            self.race(1967).pits.schedule(0, [Stop(1, None, 0, repairs=JOBS[1:])])

    def test_front_impact_reaches_rack_rear_does_not_and_rival_orders_repairs(self):
        gp = self.race()
        gp.reliability.impact(0, Strike("wall", 12, 0, "front", "left"))
        gp.reliability.impact(1, Strike("wall", 12, 0, "rear", "right"))
        self.assertLess(gp.cars[0].rack.bent, 0)
        self.assertEqual(gp.cars[1].rack.config, stock(1994))
        gp.cars[3].rack.wear = gp.cars[3].rack.servo = 0.8
        gp.race.timers[3].laps = 1
        gp.pits.crossing(3)
        self.assertTrue(set(JOBS) <= set(gp.pits.visits[3].stop.repairs))

    def test_broken_rack_retires_car_but_servo_failure_does_not(self):
        gp = self.race()
        gp.cars[0].rack.wear = 1
        gp.cars[1].rack.servo = 1
        for _ in range(600):
            gp.step()
        self.assertEqual(gp.reasons[0], "Rack failure")
        self.assertIn(1, gp.race.active)
        self.assertEqual(gp.cars[1].rack.fault, "Lost assistance")
