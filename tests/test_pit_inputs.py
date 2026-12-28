"""Test pit audio snapshots against the actual pit lane and race clock."""

import unittest
from dataclasses import FrozenInstanceError
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from downforce.acoustics import Listener
from downforce.damage import REPAIR_TIME
from downforce.engine_specs import ENGINES
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.pit_data import PitPass, PitState, pit_states
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import WET
from downforce.strategy import ENTRY, EXIT, Stop
from downforce.track import Gate, Track


class PitInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"
        cls.practice = Practice(Track(path))

    def setUp(self):
        self.gp = GrandPrix(self.practice, 5, 1967, weather="rain")

    def arrive(self, i, stop, when=0.0):
        gp = self.gp
        gp.pits.schedule(i, [stop])
        gp.race.elapsed = when
        gp.race.timers[i].laps = stop.lap
        gp.pits.crossing(i)
        return gp.pits.visits[i]

    def at(self, age, i=0):
        self.gp.race.elapsed = ENTRY + age
        self.gp.pits.tick()
        return pit_states(self.gp, i)[0]

    def test_repairs_then_tyres_then_fuel_follow_the_service_clock(self):
        stop = Stop(1, WET, 24, repairs=("Rear", "Clutch"))
        visit = self.arrive(0, stop)
        self.assertEqual(
            self.at(-ENTRY / 2), PitState("in", 0.5, 7, 0, 0, added=visit.added)
        )
        self.assertEqual(self.at(1).repair, "Rear")
        job = self.at(REPAIR_TIME["Rear"] + 1.5)
        self.assertEqual((job.repair, job.tyre, job.fuel), ("Clutch", 0, 0))
        self.assertAlmostEqual(job.repair_age, 1.5)
        # A combined stop allocates half of the 1.5 s overhead to each task.
        wheels = 5.5 + 0.75
        job = self.at(visit.repair_seconds + wheels / 2)
        self.assertIsNone(job.repair)
        self.assertAlmostEqual(job.tyre, 0.5)
        self.assertEqual(job.fuel, 0)
        job = self.at(visit.repair_seconds + wheels + (visit.added * 0.19 + 0.75) / 2)
        self.assertEqual(job.tyre, 1)
        self.assertAlmostEqual(job.fuel, 0.5)
        job = self.at(visit.service + EXIT / 2)
        self.assertEqual((job.phase, job.tyre, job.fuel), ("out", 1, 1))
        self.assertAlmostEqual(job.progress, 0.5)

    def test_requested_fuel_below_the_load_does_not_start_pumping(self):
        visit = self.arrive(0, Stop(1, 0, 1))
        self.assertGreater(visit.old_fuel, 1)
        job = self.at(3.5)
        self.assertEqual((job.tyre, job.fuel, job.added), (0.5, None, 0))

    def test_repair_only_omits_both_wheels_and_fuel(self):
        self.arrive(0, Stop(1, None, 0, repairs=("Front",)))
        job = self.at(2)
        self.assertEqual((job.repair, job.tyre, job.fuel), ("Front", None, None))
        self.assertIsNone(self.at(REPAIR_TIME["Front"] + 0.5).repair)

    def test_double_stack_shares_one_crew_and_survives_a_checkpoint(self):
        first = self.arrive(0, Stop(1, WET, 0))
        second = self.arrive(1, Stop(1, None, 25), 0.5)
        self.at(2)
        gp = self.gp
        before = snapshot(gp)
        states = pit_states(gp, 1)
        self.assertEqual(states, pit_states(gp, 0)[::-1])
        queued, working = states
        self.assertEqual((queued.phase, queued.number, queued.key), ("queue", 8, 0.5))
        self.assertAlmostEqual(queued.wait, first.service - 0.5)
        self.assertEqual((queued.tyre, queued.fuel, queued.service_age), (None, 0, -1))
        self.assertEqual((working.phase, working.number), ("service", 7))
        self.assertEqual(snapshot(gp), before)
        self.assertEqual(ForkingPickler.loads(ForkingPickler.dumps(states)), states)
        with self.assertRaises(FrozenInstanceError):
            queued.phase = "out"
        resumed = GrandPrix(self.practice, 5, 1967, weather="rain")
        restore(resumed, before)
        self.assertEqual(pit_states(resumed, 1), states)
        self.at(first.service + second.service / 2, 1)
        filling, leaving = pit_states(gp, 1)
        self.assertEqual((filling.phase, leaving.phase), ("service", "out"))
        self.assertIsNone(filling.tyre)
        self.assertAlmostEqual(filling.fuel, 0.5)
        self.assertEqual(queued.phase, "queue")

    def test_nearest_passing_engine_is_attached_once_on_either_camera(self):
        self.arrive(0, Stop(1, WET, 0))
        self.arrive(1, Stop(1, WET, 0), 0.5)
        gp = self.gp
        self.at(1)
        x, y = gp.track.gates[0].center
        # Both cars in the virtual lane retain their frozen road velocity.
        # Neither should supply a passing engine.
        for i, offset in enumerate((0, 0, -20, 40)):
            c = gp.cars[i]
            c.x, c.y = x + offset, y
            c.vx, c.vy, c.gear, c.rpm = 29 + i, 0, 2, 7100 + i
        before = snapshot(gp)
        for i in (0, 1):
            focus, mate = pit_states(gp, i)
            self.assertEqual(focus.passing, PitPass(9, -20, 31, 7102, 2))
            self.assertIsNone(mate.passing)
        self.assertEqual(snapshot(gp), before)
        gp.cars[2].x = x + 9
        self.assertEqual(pit_states(gp, 1)[0].passing.offset, 9)
        gp.race.retire(2)
        self.assertEqual(pit_states(gp, 1)[0].passing, PitPass(10, 40, 32, 7103, 2))

    def test_passing_engine_follows_gate_direction_and_rejects_other_roads(self):
        self.arrive(0, Stop(1, WET, 0))
        gp = self.gp
        gate = Gate((80, 90), (0, -1), (75, 90), (88, 90))
        gp.track = SimpleNamespace(gates=[gate])
        car = gp.cars[2]
        car.x, car.y = 82, 105
        car.vx, car.vy = 1, -40
        passing = pit_states(gp, 0)[0].passing
        self.assertEqual((passing.offset, passing.speed), (-15, 40))
        for x, y, vx, vy, height in (
            (82, 166, 1, -40, 0),  # Beyond the audible stretch.
            (91, 91, 1, -40, 0),  # A parallel lane.
            (81, 91, 40, -12, 0),  # Crossing the road.
            (81, 91, 1, 40, 0),  # Opposite traffic.
            (81, 91, 1, -40, 4),  # Another deck.
            (81, 91, 0, 0, 0),  # At rest.
        ):
            car.x, car.y, car.vx, car.vy, car.road_height = x, y, vx, vy, height
            self.assertIsNone(pit_states(gp, 0)[0].passing)
        # A standalone service snapshot needs no race or circuit.
        self.assertIsNone(pit_states(SimpleNamespace(pits=gp.pits), 0)[0].passing)

    def test_pit_wall_switch_mute_pause_hold_and_release(self):
        gp = self.gp
        visit = self.arrive(0, Stop(1, 1, 0))
        desk = SimpleNamespace(
            gp=gp,
            phase="live",
            paused=False,
            menu=False,
            focus=0,
            rate=8,
            accum=0,
            track=gp.track,
            render3d=None,
            classic=True,
            overview=False,
            cam=SimpleNamespace(angle=0),
        )
        motor = Mock()

        def update(muted=False):
            motor.reset_mock()
            PitWall.update(desk, 0, motor, muted)
            return motor.update.call_args

        self.at(1)
        args, opts = update()
        self.assertEqual(args, (gp.cars[0], 0.0, False))
        self.assertEqual(opts["pits"], pit_states(gp, 0))
        self.assertEqual(opts["listener"], Listener("chase"))
        self.assertNotIn("traffic", opts)
        self.assertGreater(opts["rain"], 0)
        self.assertTrue(opts["fast"])
        motor.team_engine = ENGINES["F12"]
        pit = update().kwargs["pits"]
        self.assertEqual(pit[0].team_engine, motor.team_engine)
        self.assertEqual(ForkingPickler.loads(ForkingPickler.dumps(pit)), pit)
        self.assertIsNone(update(True))
        desk.paused = True
        self.assertIsNone(update())
        desk.paused = False
        desk.focus = 1
        self.assertEqual(pit_states(gp, 1), ())
        self.assertNotIn("pits", update().kwargs)
        desk.focus = 0
        for j in range(1, 6):
            gp.cars[j].x, gp.cars[j].y = gp.track.route[100 + j * 10]
        gp.cars[2].x, gp.cars[2].y = gp.cars[0].x, gp.cars[0].y
        self.at(visit.service + EXIT + DT)
        self.assertEqual(update().kwargs["pits"][0].phase, "merge")
        gp.cars[2].x, gp.cars[2].y = gp.track.route[120]
        gp.race.elapsed += DT
        gp.pits.tick()
        self.assertEqual(pit_states(gp, 0), ())
        road = update().kwargs
        self.assertNotIn("pits", road)
        self.assertEqual(
            [road["engines"][c].code for c in gp.cars],
            ["F12", "F12", "V8", "V8", "I6", "I6"],
        )
