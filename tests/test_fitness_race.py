"""Driver state follows driver identity through timing, pit work and a race save."""

import json
import unittest
from pathlib import Path

import pygame as pg

from downforce import fitness_board, fitness_service
from downforce.engine_pool import EnginePool
from downforce.grand_prix import GrandPrix
from downforce.physiology import FRESH, STINT_TEST
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.track import Track
from downforce.turbo_era import EraGrid
from tests import test_weekend


class DriverRace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def race(self, rows=STINT_TEST):
        return GrandPrix(self.practice, 5, 40, weather="rain", engines=EnginePool(),
                         era=EraGrid(1994, False), fitness_setup=rows, order=[1, 4, 3, 2, 5, 0])

    def test_reordered_grid_does_not_exchange_drivers_or_bottles(self):
        gp = self.race(((0, *FRESH[1:]), (2, *FRESH[1:])) + (FRESH,) * 4)
        ref = self.race()
        self.assertEqual(len({id(c.physio) for c in gp.cars}), 6)
        for i, difference in enumerate((-0.4, 0.4, 0, 0, 0, 0)):
            car = gp.cars[i]
            self.assertAlmostEqual(car.MASS - ref.cars[i].MASS, difference)
            self.assertEqual(car.physio.name, gp.field[i].name)
            mass = car.MASS
            car.physio.drink()
            gp.stints[i].apply(car)
            self.assertEqual(car.MASS, mass)

    def test_restart_preserves_workload_orders_and_absorption_in_rain(self):
        gp = self.race()
        for _ in range(840):
            gp.step()
        gp.set_pace(0, 0)
        gp.cars[0].physio.drink()
        gp.cars[1].physio.auto = False
        for _ in range(52):
            gp.step()
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        self.assertEqual(len(data["physiology"]), 6)
        twin = self.race()
        restore(twin, data)
        self.assertGreater(twin.cars[0].physio.absorbing, 0)
        self.assertFalse(twin.cars[1].physio.auto)
        self.assertEqual(snapshot(twin), data)
        for _ in range(350):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(gp), snapshot(twin))

    def test_bad_last_driver_or_mismatched_equipment_rejected_atomically(self):
        gp = self.race()
        before = snapshot(gp)
        for key, bad in (("core", 99), ("name", "Spare"), ("size", 0), ("deficit", -0.1),
                         ("auto", 0), ("neck", float("inf")), ("tick", -1)):
            data = json.loads(json.dumps(before))
            data["physiology"][0]["fatigue"] = 0.1
            data["physiology"][5][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                restore(gp, data)
            self.assertEqual(before, snapshot(gp))
        with self.assertRaises(ValueError):
            restore(self.race((FRESH,) * 6), before)

    def test_pre_fitness_checkpoint_keeps_arm_load_from_steering(self):
        gp = self.race(None)
        for _ in range(680):
            gp.step()
        data = snapshot(gp)
        data.pop("physiology")
        data["racks"][0]["fatigue"] = 0.57
        old = self.race(None)
        restore(old, data)
        self.assertEqual(old.cars[0].physio.arms, 0.57)
        self.assertEqual(old.cars[1].physio.hydration, 1)
        old.step()

    def test_tired_rivals_back_off_and_parked_drivers_do_not_accumulate_g_load(self):
        gp = self.race()
        f = gp.cars[3].physio
        f.fatigue = f.neck = 0.95
        f._focus()
        gp._orders()
        self.assertEqual(gp.pace[3], 0)
        self.assertEqual(gp.cars[0].physio.tick, 0)
        gp.step()
        self.assertEqual(gp.cars[0].physio.tick, 0)
        gp.race.retire(3)
        for _ in range(500):
            gp.step()
        self.assertEqual(f.tick, 0)
        self.assertGreater(gp.cars[0].physio.tick, 0)


class DriverWeekend(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp

    def test_exhibition_is_separate_from_normal_weekends(self):
        app = self.app
        app.action("garage")
        app.key(pg.K_END)
        self.assertEqual((app.desk.era.year, app.desk.menu), (1986, "fitness"))
        # The cached first frame must use the exhibition year before any click.
        with app._programme():
            correct = fitness_board.report(app.desk)
        header = pg.Rect(907, 20, 110, 58)
        self.assertEqual(pg.image.tobytes(app.desk.conditions.subsurface(header), "RGB"),
                         pg.image.tobytes(correct.subsurface(header), "RGB"))
        self.assertTrue(fitness_service.state(app.desk, 0).impairment)
        self.assertFalse(fitness_service.state(app.desk, 1).impairment)
        app.key(pg.K_ESCAPE)
        app.action("garage")
        app.key(pg.K_RETURN)
        self.assertFalse(fitness_service.state(app.desk, 0).impairment)

    def test_grid_locks_size_and_preserves_partial_recovery_for_all_six(self):
        d = self.d
        d.classic = True
        fitness_service.order(d, 0, "large")
        fitness_service.order(d, 0, "auto")
        d.weekend.briefing(True)
        d.weekend.start()
        q = d.weekend.run
        for i, c in enumerate(q.cars):
            c.physio.neck = (i + 1) * 0.12
            c.physio.drink()
        q.active.clear()
        d.weekend._classify()
        d.entry_sheet()
        self.assertFalse(fitness_service.available(d, 0, "small"))
        d.start()
        for i, c in enumerate(d.gp.cars):
            self.assertGreater(c.physio.neck, 0)
            self.assertLess(c.physio.neck, q.cars[i].physio.neck)
            self.assertEqual(c.physio.bottle, c.physio.capacity)
        self.assertEqual(d.gp.cars[0].physio.capacity, 1.2)
        self.assertFalse(d.gp.cars[0].physio.auto)
