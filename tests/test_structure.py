"""Loads, compliance and endurance of the four structural families."""

import json
import unittest
from dataclasses import replace
from math import isfinite

from downforce.career import Career
from downforce.geometry import Geometry
from downforce.ground_effect import Floor
from downforce.materials import Sample
from downforce.structure import FAULTS, Flex, bench
from downforce.suspension import Axle, Suspension, SuspensionState, factory

DT = 1 / 120


def run_bump(sample, sign=1, setup=None):
    flex = Flex(sample.effect())
    rig = SuspensionState(setup or factory())
    for i in range(69):
        bump = 0.035 if i >= 60 else 0
        bumps = (bump, 0, 0, 0) if sign > 0 else (0, bump, 0, 0)
        loads = rig.step(DT, 600, -0.3, sign * 1.3, 55, bumps, flex=flex)
    return flex, rig, loads


class StructureTests(unittest.TestCase):
    def test_equal_heave_does_not_twist_the_tub(self):
        flex = Flex(Sample(0, 1, 72).effect())
        for step in range(120):
            bump = 0.025 if 30 < step < 40 else 0
            flex.stock.step(DT, 600, -1.1, 0, 40, (bump, bump, 0, 0), flex=flex)
        self.assertEqual(flex.state.peak, 0)
        self.assertEqual(flex.state.side, 0)
        self.assertLess(flex.state.fore, 0)
        self.assertGreater(flex.state.front, flex.state.rear)

    def test_mirror_bump_reverses_torque_and_diagonal_load_transfer(self):
        sample = Sample(0, 0, 75)
        a, ra, left = run_bump(sample)
        b, rb, right = run_bump(sample, -1)
        self.assertAlmostEqual(a.twist, -b.twist)
        self.assertAlmostEqual(a.state.torque, -b.state.torque)
        self.assertAlmostEqual(a.state.side, -b.state.side)
        self.assertEqual(a.state.fore, b.state.fore)
        self.assertGreater(a.state.peak, 0.2)
        self.assertGreater(a.state.fatigue, 0)
        for i, load in enumerate(left):
            self.assertAlmostEqual(load, right[i ^ 1])
            self.assertAlmostEqual(ra.travel_mm[i], rb.travel_mm[i ^ 1])
        for _ in range(260):
            loads = ra.step(DT, 600, 0, 0, 0, (0,) * 4, flex=a)
        self.assertAlmostEqual(sum(loads), 600 * 9.81, places=3)
        self.assertAlmostEqual(a.twist, 0, places=6)
        self.assertAlmostEqual(a.state.velocity, 0, places=5)

    def test_coupling_changes_both_axles_and_responds_to_bar_settings(self):
        sample = Sample(0, 0, 75)
        soft, _, a = run_bump(sample)
        stiff, _, b = run_bump(Sample(3, 2, 75))
        self.assertLess(stiff.state.peak, soft.state.peak)
        self.assertNotEqual(a[0], b[0])
        self.assertNotEqual(a[2], b[2])
        setup = replace(factory(), front=replace(factory().front, bar=85))
        bar, _, _ = run_bump(sample, setup=setup)
        self.assertNotAlmostEqual(bar.twist, soft.twist)

    def test_alignment_and_tunnel_seal_change_with_torsion(self):
        flex, rig, _ = run_bump(Sample(1, 1, 75))
        angles = Geometry()
        a = angles.sample(0, rig.roll, rig.travel_mm)
        b = angles.sample(0, rig.roll, rig.travel_mm, twist=rig.twist)
        self.assertLess((a[0].camber - b[0].camber) * (a[2].camber - b[2].camber), 0)
        floor = Floor(1980, True, 1)
        tunnel = SuspensionState(factory(floor))
        before = tunnel.floor_at(floor, 48)
        tunnel.twist = rig.twist
        after = tunnel.floor_at(floor, 48, flex=flex)
        self.assertLess(after.load, before.load)
        self.assertLess(after.seal, before.seal)

    def test_extreme_settings_damp_after_kerb_for_all_shells(self):
        axle = Axle(160, 5000, 7000, 100, 12)
        for m in range(4):
            flex, rig, _ = run_bump(Sample(m, 2, 100), setup=Suspension(axle, axle))
            for _ in range(480):
                force = rig.step(DT, 550, 0, 0, 0, (0,) * 4, flex=flex)
                self.assertTrue(all(isfinite(x) and x >= 0 for x in force))
            self.assertLess(abs(flex.twist), 0.001)
            self.assertLess(abs(flex.state.velocity), 0.001)

    def test_inspection_and_sweep_are_non_destructive_and_use_the_same_spring(self):
        c = Career(331)
        lab = c.materials
        lab.test(c, 1, 1)
        lab.build(c, 0, 1, 1)
        tub = lab.fitted[0]
        new = bench(c, 0, 2400, 1000)
        tub.condition = 560
        tub.zone = 1
        data = json.dumps(c.to_dict())
        worn = bench(c, 0, 2400, 1000)
        self.assertEqual(worn.new, new.stiffness)
        self.assertLess(worn.stiffness, new.stiffness)
        self.assertGreater(worn.twist, new.twist)
        self.assertIn(FAULTS[1], worn.finding)
        self.assertIn("Cockpit", worn.finding)
        self.assertLess(bench(c, 0, -2400, 10000).projected, worn.projected)
        self.assertEqual(bench(c, 0, 0, 10000).projected, tub.condition)
        self.assertEqual(json.dumps(c.to_dict()), data)
        flex = Flex(lab.effect(0))
        for _ in range(240):
            flex.integrate(DT / 2, 2400)
        self.assertAlmostEqual(worn.twist, flex.twist)
        lab.repair(c, 0)
        self.assertEqual(bench(c, 0, 2400, 1000), new)
