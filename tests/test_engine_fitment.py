"""Verify the issued serial actually drives the simulation and checkpoint."""

import json
import unittest
from pathlib import Path

from downforce.career import Career
from downforce.engine_pool import EnginePool
from downforce.engine_tuning import Tune
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.timed_runs import TimedRun
from downforce.track import Track
from tests.test_career import register


class FitmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def setUp(self):
        c = self.c = Career(77)
        c.sign_supplier("hartwell")
        self.tune = Tune(1, 1, 0)
        c.commission_engine(c.test_engine(self.tune))
        c.fit_spec(0, 0, 1)
        register(c)

    def race(self):
        s = self.c.season
        return GrandPrix(self.practice, 3, s.round_seed(), engines=s.engine_allocation(), **s.race_options())

    def test_pulls_at_equal_load_match_the_spec_in_each_session(self):
        s = self.c.season
        for run in (self.race(), *(TimedRun(self.practice, s.round_seed(), q,
                                           engines=s.engine_allocation(), **s.race_options())
                                   for q in (True, False))):
            b, a = run.cars[:2]
            self.assertEqual(b.engine_tune, self.tune)
            self.assertEqual(a.engine_tune, Tune())
            for i, car in enumerate([b, a]):
                car.gear, car.clutch = 4, None
                run.stints[i].apply(car)
            rev = 0.91
            speed = b.REDLINE_SPEED[4] * rev
            self.assertAlmostEqual(b._drive(1 / 120, speed, 1) / a._drive(1 / 120, speed, 1),
                                   self.tune.torque(rev))
            self.assertAlmostEqual(b.supplier_wear / a.supplier_wear, self.tune.wear)
            self.assertAlmostEqual(b.tune_heat / a.tune_heat, self.tune.heat)
            self.assertAlmostEqual(run.stints[0].burn / run.stints[1].burn, self.tune.fuel)
            run.engines.install(0, b)
            self.assertAlmostEqual(b.supplier_wear, self.c.supplier.wear * self.tune.wear)
            run.engines.work(0, 1, "Fit")
            run.engines.install(0, b)
            self.assertEqual(b.engine_tune, Tune())
            self.assertEqual(b.supplier_wear, self.c.supplier.wear)

    def test_rebuild_at_either_factory_retains_serial_drawing(self):
        c = self.c
        pool = c.stock.pool
        for _ in range(2):
            pool.current(0).block = 0.4
            pool.work(0, 0, "Engine")
            self.assertEqual(pool.current(0).tune, self.tune)
        c.exchange_engines(0, 0, 1)
        pool.units[1][1].block = 0.35
        c.order_engine(1, 1, "Rebuild")
        c.stock.advance(pool.copy(), 1, c.era.contracts)
        u = c.stock.pool.units[1][1]
        self.assertEqual((u.serial, u.tune, u.revision, u.block), ("07-1", self.tune, 1, 0))

    def test_legacy_stock_and_missing_or_replaced_specification(self):
        data = EnginePool().to_dict()
        self.assertNotIn("revision", data["units"][0][0])
        self.assertEqual(EnginePool.from_dict(data).current(0).tune, Tune())
        gp = self.race()
        for _ in range(480):
            gp.step()
        for edit in (lambda d: d.pop("engine_pool"),
                     lambda d: d["engine_pool"]["units"][0][0]["tune"].update(cam=-1)):
            raw = json.loads(json.dumps(snapshot(gp)))
            edit(raw)
            other = self.race()
            before = snapshot(other)
            with self.assertRaises(ValueError):
                restore(other, raw)
            self.assertEqual(snapshot(other), before)

    def test_reload_preserves_mechanical_effects(self):
        gp = self.race()
        for _ in range(800):
            gp.step()
        other = self.race()
        restore(other, json.loads(json.dumps(snapshot(gp))))
        self.assertEqual(other.cars[0].engine_tune, self.tune)
        for _ in range(120):
            other.step()
            gp.step()
        self.assertEqual(snapshot(other), snapshot(gp))
