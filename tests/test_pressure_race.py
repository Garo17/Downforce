"""Pressure state on the pit wall, in the lane and across championship saves."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track

TRIM = (17.5, 18.5, 16.5, 17.0)


class PressureRace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def race(self, mode="normal"):
        return GrandPrix(
            self.practice, 10, 1967, [[Stop(0, 1, 14, TRIM)], [Stop(0, 1, 14)]],
            reliability=mode,
        )

    def test_leak_warns_once_and_rivals_box_for_rubber(self):
        gp = self.race()
        gp.countdown = 0
        for i in (0, 2):
            gp.stints[i].rubber.risk[1] = 0.68
        gp.step()
        gp.pits.warnings()
        gp.pits.warnings()
        self.assertEqual(sum("FR air leak" in row[1] for row in gp.board), 1)
        self.assertEqual(gp.pits.pressure_warning, [32, 0])
        gp._orders()
        self.assertEqual(gp.pace[2], 0)
        gp.pits.plans[2] = [Stop(1, None, 14)]
        for i in (0, 2):
            gp.race.timers[i].laps = 1
            gp.pits.crossing(i)
        self.assertIsNone(gp.pits.visits[0])
        self.assertIsNotNone(gp.pits.visits[2].stop.compound)

    def test_leak_survives_fuel_and_a_new_set_restores_pressure(self):
        gp = self.race()
        gp.countdown = 0
        for i, compound in enumerate((None, 2)):
            gp.stints[i].rubber.risk[2] = 0.69
            gp.pits.schedule(i, [Stop(1, compound, 15, TRIM)])
        gp.step()
        gp.pits.warnings()
        for i in (0, 1):
            gp.race.timers[i].laps = 1
            gp.pits.crossing(i)
        twin = self.race()
        restore(twin, json.loads(json.dumps(snapshot(gp))))
        old = twin.stints[0].pressure
        old_air = old.air.copy()
        wear = twin.stints[0].tread.wear.copy()
        for _ in range(60):
            twin.step()
        self.assertNotEqual(old_air, old.air)
        self.assertEqual(wear, twin.stints[0].tread.wear)
        for visit in twin.pits.visits[:2]:
            twin.race.elapsed = visit.arrived + ENTRY + visit.wait + visit.service + 0.1
            twin.pits.tick()
            self.assertTrue(visit.fitted)
        self.assertIs(twin.stints[0].pressure, old)
        self.assertGreater(old.leak[2], 0)
        fresh = twin.stints[1].pressure
        self.assertEqual(tuple(fresh.psi), TRIM)
        self.assertFalse(any(fresh.leak))
        self.assertEqual(twin.pits.pressure_warning, [64, 0])

    def test_reliability_off_still_warms_the_gas(self):
        gp = self.race("off")
        gp.countdown = 0
        session = TimedRun(self.practice, 1967, reliability="off")
        for run in (gp, session):
            s = run.stints[0]
            s.rubber.risk[1] = 1
            for _ in range(120):
                run.step()
            self.assertGreater(s.pressure.psi[1], s.pressure.cold[1])
            self.assertFalse(any(s.pressure.leak))
            self.assertIsNone(run.cars[0].puncture)

    def test_debris_and_timed_flat_read_zero_immediately(self):
        gp = self.race()
        gp.reliability.flat(0, "RL")
        self.assertEqual(gp.stints[0].pressure.psi[2], 0)
        session = TimedRun(self.practice, 1967, qualifying=True)
        session.stints[0].rubber.risk[3] = 1
        session.step()
        self.assertEqual(session.stints[0].pressure.psi[3], 0)
        self.assertEqual(session.status[0], "STOP")

    def test_leaking_set_and_cold_plan_resume_exactly(self):
        gp = self.race()
        gp.countdown = 0
        gp.pits.schedule(1, [Stop(2, 2, 10, TRIM)])
        gp.stints[0].rubber.risk[0] = 0.68
        for _ in range(630):
            gp.step()
        gp.pits.warnings()
        twin = self.race()
        restore(twin, json.loads(json.dumps(snapshot(gp), allow_nan=False)))
        self.assertEqual(twin.pits.plans[1][0].setup, TRIM)
        self.assertEqual(twin.stints[0].pressure.cold, TRIM)
        self.assertTrue(twin.pits.pressure_warning[0])
        for _ in range(180):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(gp))

    def test_v18_estimates_internal_heat_and_keeps_flat(self):
        gp = self.race()
        gp.reliability.flat(1, "FR")
        gp.stints[1].tread.temps[:3] = [102, 98, 97]
        gp.stints[1].age = 3
        old = snapshot(gp)
        old["pits"].pop("pressure_warning")
        for row in old["stints"]:
            row.pop("pressure")
            row["setup"] = 1
        twin = self.race()
        restore(twin, old)
        self.assertEqual(twin.stints[1].tread, gp.stints[1].tread)
        p = twin.stints[1].pressure
        self.assertGreater(p.carcass[0], p.carcass[2])
        self.assertEqual(p.psi[1], 0)
        self.assertEqual(tuple(twin.stints[0].pressure.psi), (18, 18, 17, 17))

    def test_invalid_chamber_or_mixed_layout_is_atomic(self):
        gp = self.race()
        before = snapshot(gp)
        for change in (
            lambda s: s["pits"].pop("pressure_warning"),
            lambda s: s["pits"]["pressure_warning"].__setitem__(1, 256),
            lambda s: s["stints"][3].pop("pressure"),
            lambda s: s["stints"][2].update(setup=[18, 18, 17, 16.25]),
            lambda s: s["stints"][4]["pressure"]["psi"].pop(),
            lambda s: s["stints"][3]["pressure"]["psi"].__setitem__(0, 0),
            lambda s: s["stints"][5]["pressure"]["carcass"].__setitem__(2, False),
            lambda s: s["stints"][1]["pressure"]["air"].__setitem__(0, float("nan")),
            lambda s: s["stints"][0]["pressure"]["leak"].__setitem__(3, -1),
        ):
            edited = deepcopy(before)
            change(edited)
            with self.assertRaises(ValueError):
                restore(gp, edited)
            self.assertEqual(snapshot(gp), before)
