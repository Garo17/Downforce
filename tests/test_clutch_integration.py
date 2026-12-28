"""Race saves, independent repair orders and the two-car transmission setup."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from downforce.championship import Season
from downforce.damage import PARTS, repair_time
from downforce.gear_desk import GearDesk
from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track


class TransmissionWeekend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def race(self, **options):
        return GrandPrix(self.practice, 3, 1967, **options)

    def test_f3_separate_settings_persist_through_season_and_grid(self):
        desk = GearDesk("garage", None)
        for command in ("shift-mode", "bite-up", "pick-1", "bite-down"):
            desk.select(command)
        season = Season(101)
        season.set_gear_setup(desk.pair)
        season = Season._decode(json.dumps(season.to_dict()))
        gp = self.race(gear_setup=season.gear_setup)
        self.assertEqual([(c.clutch.mode, c.clutch.bite) for c in gp.cars[:2]], [(2, 55), (1, 45)])
        self.assertEqual(len({c.clutch.seed for c in gp.cars}), 6)
        self.assertTrue(all(c.clutch.mode == 1 and c.clutch.bite == 50 for c in gp.cars[2:]))
        default = GearSetup().to_dict()
        self.assertNotIn("bite", default)
        self.assertEqual(GearSetup.from_dict(default).mode, 1)
        for style in ({"mode": 0}, {"bite": 34, "mode": 0}, {"mode": True, "bite": 50}):
            self.assertRaises(ValueError, GearSetup.from_dict, {**default, **style})

    def test_resume_false_neutral_reproduces_the_retry_and_next_ticks(self):
        gp = self.race()
        for _ in range(720):
            gp.step()
        car = gp.cars[0]
        clutch = car.clutch
        clutch.mode, clutch.seed, clutch.skill = 2, 1972, 0.1
        car.gear, car.vx, car.vy, car.rpm, car._shift_time = 1, 26, 0, 9400, 0
        car._drive(1 / 120, 26, 1)
        car.shift(1)
        self.assertEqual((car.gear, clutch.retry), (0, 2))
        car.diff_scrub = 0.62
        gp.cars[1].clutch.bite = 35
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        restored = self.race()
        restore(restored, data)
        self.assertEqual(snapshot(restored), data)
        for _ in range(145):
            restored.step()
            gp.step()
        self.assertFalse(restored.cars[0].clutch.retry)
        self.assertEqual(snapshot(restored), snapshot(gp))

    def test_old_five_part_health_keeps_clutch_and_box_wear(self):
        pair = GearSetup(), GearSetup(final=350)
        gp = self.race(gear_setup=pair)
        gp.health[0].damage["Clutch"] = 0.31
        gp.cars[0].gear_wear = 0.12
        legacy = snapshot(gp)
        # v0.14.25's Goldstone weather schedule includes the shakedown time.
        self.assertAlmostEqual(legacy["event"][9], 34.0963997073175)
        del legacy["clutches"], legacy["diff_scrub"]
        for row in legacy["health"]:
            for key in ("warned", "damage"):
                row[key] = {k: row[key][k] for k in PARTS}
        original = deepcopy(legacy)
        resumed = self.race(gear_setup=pair)
        restore(resumed, legacy)
        self.assertEqual(original, legacy)
        self.assertEqual(resumed.cars[0].clutch.wear, 0.31)
        self.assertEqual(resumed.cars[0].gear_wear, 0.12)
        self.assertEqual(resumed.health[0].damage["Gearbox"], 0.12)
        self.assertFalse(resumed.health[0].damage["Differential"])
        restore(self.race(gear_setup=pair), snapshot(resumed))

    def test_bad_clutch_data_is_rejected_before_changing_the_race(self):
        gp = self.race()
        original = snapshot(gp)
        for patch in ({"retry": 2}, {"lost": 1}, {"seed": True}, {"temperature": float("nan")}):
            data = deepcopy(original)
            data["clutches"][0].update(patch)
            self.assertRaises(ValueError, restore, gp, data)
        for missing in ("clutches", "diff_scrub"):
            data = deepcopy(original)
            del data[missing]
            self.assertRaises(ValueError, restore, gp, data)
        self.assertEqual(snapshot(gp), original)
        safe = self.race(reliability="off")
        data = snapshot(safe)
        data["clutches"][1]["shaft"] = 0.4
        self.assertRaises(ValueError, restore, safe, data)

    def test_repairs_survive_a_checkpoint_and_only_fix_requested_parts(self):
        gp = self.race()
        work = ("Gearbox", "Differential")
        self.assertEqual(repair_time(work), 30)
        gp.pits.schedule(0, [Stop(1, None, 0, 1, work)])
        car = gp.cars[0]
        car.gear_wear, car.clutch.lost, car.clutch.wear = 0.8, 2, 0.27
        car.clutch.shaft, car.clutch.differential = 0.41, 0.21
        gp.reliability.advance([0])
        other = self.race()
        restore(other, snapshot(gp))
        self.assertEqual(snapshot(other), snapshot(gp))
        car = other.cars[0]
        other.health[0].service(car, work, False, 1)
        self.assertEqual((car.gear_wear, car.clutch.lost, car.clutch.differential), (0, 0, 0))
        self.assertEqual((car.clutch.shaft, car.clutch.wear), (0.41, 0.27))
        other.health[0].service(car, ("Clutch", "Driveshaft"), False, 2, ambient=17)
        self.assertEqual((car.clutch.temperature, car.clutch.shaft, car.clutch.wear), (17, 0, 0))

    def test_practice_best_remembers_the_instructions_on_that_lap(self):
        run = TimedRun(self.practice, 1967, False)
        run.status[0] = "FLY"
        run.active.add(0)
        for mode, lap in ((0, 37.1), (2, 36.7), (1, 38.1)):
            run.cars[0].clutch.mode = mode
            run.cars[0].clutch.bite = 40 + mode * 5
            run.timers[0].last = lap
            run.timers[0].best = min(lap, run.best[0] or lap)
            run.sectors[0] = [12, 12, None]
            run._crossing(0, True)
        self.assertEqual(run.best_gears, [GearSetup(mode=2, bite=50), None])

    def test_rival_avoids_the_lost_gear_and_protects_the_box(self):
        gp = self.race()
        car = gp.cars[2]
        car.gear_wear = 0.75
        gp.reliability.advance([2])
        car.clutch.lost = 2
        gp.reliability.advance([2])
        gp.reliability.advance([2])
        alerts = [msg for _, i, msg in gp.reliability.log if i == 2 and "Gear 2 lost" in msg]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(car.clutch.mode, 0)
        car.vx = 28
        gp.pack.drivers[2].shift_for_speed(car, car.speed)
        self.assertEqual(car.gear, 3)
        car._shift_time = 0
        car.vx = 13
        gp.pack.drivers[2].shift_for_speed(car, car.speed)
        self.assertEqual(car.gear, 1)
