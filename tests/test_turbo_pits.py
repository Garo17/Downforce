"""Exercise a turbocharged team in the virtual lane and the weekend field."""

import unittest
from dataclasses import replace
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce.engine_specs import ENGINES
from downforce.grand_prix import GrandPrix
from downforce.pit_audio import LAYERS as PIT_LAYERS
from downforce.pit_audio import PitAudio
from downforce.pit_data import PitPass, PitState, pit_states
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.race_save import snapshot
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.turbo_audio import LAYERS as TURBO_LAYERS
from downforce.turbo_audio import RACE
from downforce.weekend import Weekend

TEAM = replace(ENGINES["V6"], litres=1.5, turbo=RACE)


def lane(bus, *states, turbo=1.0, level=1.0, inside=False):
    levels = dict.fromkeys(PIT_LAYERS, 0.0)
    levels.update(dict.fromkeys(TURBO_LAYERS, turbo), lane=level)
    bus.observe(states)
    output = np.zeros((1764, 2))
    bus.mix(output, levels, 44100, inside)
    return output


class TurboPitTests(unittest.TestCase):
    def test_releasing_car_spools_independently_of_queued_team_mate(self):
        active, muted = PitAudio(), PitAudio()
        waiting = PitState("queue", number=8, team_engine=TEAM)
        for i in range(75):
            leaving = PitState("out", progress=i / 74, team_engine=TEAM)
            sound = lane(active, leaving, waiting)
            base = lane(muted, leaving, waiting, turbo=0)
        # Muting the turbo stems keeps the same pressure-coloured exhaust.
        extra = sound - base
        self.assertGreater(extra[:, 1].std(), extra[:, 0].std())
        front, rear = [v.engine.turbo for v in active.engines.values()]
        self.assertIsNot(front, rear)
        self.assertGreater(front.reading.boost, rear.reading.boost)
        lane(active, waiting, leaving, inside=True)
        self.assertIs(active.engines[(7, leaving.key)].engine.turbo, front)
        self.assertIs(active.engines[(8, waiting.key)].engine.turbo, rear)

    def test_turbo_passes_the_other_box_then_fades_with_the_car(self):
        active, muted = PitAudio(), PitAudio()
        rival = PitState("service", number=9, team_engine=TEAM)

        def difference(offset):
            passer = None if offset is None else PitPass(8, offset, 50, 9600, 4)
            state = replace(rival, passing=passer)
            return lane(active, state) - lane(muted, state, turbo=0)

        for offset in range(-60, -17, 2):
            before = difference(offset)
        self.assertGreater(before[:, 0].std(), before[:, 1].std())
        self.assertIsNone(active.engines[(9, rival.key)].engine.turbo)
        engine = active.passer[0]
        self.assertEqual(engine.spec, TEAM)
        self.assertGreater(engine.pitch, 1)
        for offset in range(-16, 21, 2):
            after = difference(offset)
        self.assertIs(active.passer[0], engine)
        self.assertLess(engine.pitch, 1)
        self.assertGreater(after[:, 1].std(), after[:, 0].std())
        self.assertTrue(difference(None).any())
        for _ in range(3):
            tail = difference(None)
        self.assertFalse(tail.any())

    def test_lane_fader_mutes_both_the_pit_exit_and_the_passing_turbo(self):
        bus = PitAudio()
        state = PitState(
            "out", 0.98, passing=PitPass(8, 0, 50, 9390, 4), team_engine=TEAM
        )
        for _ in range(25):
            self.assertFalse(lane(bus, state, level=0, inside=True).any())
        self.assertGreater(bus.passer[0].turbo.reading.boost, 0)
        self.assertTrue(lane(bus, state, inside=True).any())

    def test_racing_car_passes_a_rival_box_with_its_measured_boost_and_flutter(self):
        practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        gp = GrandPrix(practice, 5, 1981, team_engine=TEAM)
        gp.pits._arrive(2, Stop(1, 1, 0))
        car = gp.cars[1]
        gate = gp.track.gates[0]
        car.x, car.y = gate.center
        dx, dy = gate.forward
        car.vx, car.vy = 50 * dx, 50 * dy
        car.gear, car.rpm = 4, 9600
        car.turbo.step(2, 0.92, 1)
        full = pit_states(gp, 2, TEAM)
        car.turbo.step(0.1, 0.92, 0)
        lifted = pit_states(gp, 2, TEAM)
        self.assertGreater(full[0].passing.turbo_reading.boost, 1)
        self.assertGreater(lifted[0].passing.turbo_reading.flutter, 0.5)
        bus = PitAudio()
        for states in (full, lifted, lifted):
            lane(bus, *ForkingPickler.loads(ForkingPickler.dumps(states)))
            self.assertEqual(bus.passer[0].turbo.reading, states[0].passing.turbo_reading)
        self.assertEqual(car.turbo_reading, lifted[0].passing.turbo_reading)

    def test_fit_follows_driver_slots_through_timed_runs_race_and_stop(self):
        practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        gp = GrandPrix(practice, 5, 1981)
        desk = SimpleNamespace(
            phase="timed",
            gp=gp,
            track=gp.track,
            paused=False,
            menu=False,
            focus=0,
            rate=1,
            accum=0,
            classic=True,
            render3d=None,
            overview=False,
            cam=SimpleNamespace(angle=0),
        )
        desk.weekend = Weekend(desk)
        motor = Mock(team_engine=TEAM)
        for qualifying in (False, True):
            run = desk.weekend.run = TimedRun(practice, 1981, qualifying)
            # Sample the entire grid without waiting for staggered releases.
            run.active.update(range(6))
            PitWall.update(desk, 0, motor, False)
            specs = motor.update.call_args.kwargs["engines"]
            self.assertEqual(
                [specs[c].turbo for c in run.cars], [RACE, RACE] + [None] * 4
            )

        desk.phase = "live"
        PitWall.update(desk, 0, motor, False)
        specs = motor.update.call_args.kwargs["engines"]
        self.assertEqual([specs[c].turbo for c in gp.cars], [RACE, RACE] + [None] * 4)
        for i in (0, 1):
            gp.pits.schedule(i, [Stop(1, 1, 0)])
            gp.race.timers[i].laps = 1
            gp.pits.crossing(i)
        before = snapshot(gp)
        desk.focus = 1
        PitWall.update(desk, 0, motor, False)
        states = motor.update.call_args.kwargs["pits"]
        self.assertEqual(ForkingPickler.loads(ForkingPickler.dumps(states)), states)
        bus = PitAudio()
        lane(bus, *states)
        self.assertEqual([v.engine.spec for v in bus.engines.values()], [TEAM, TEAM])
        self.assertEqual(before, snapshot(gp))
