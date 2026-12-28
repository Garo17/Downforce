"""Signal checks for cylinder-specific ignition failures."""

import unittest
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from downforce.audio_stream import LiveAudio
from downforce.engine_audio import Engine
from downforce.engine_specs import SPECS
from downforce.sound import Motor
from downforce.vehicle import Car


class SparkAudioTests(unittest.TestCase):
    def test_mask_uses_physical_cylinders_and_leaves_intake_and_valves(self):
        hz, frames, rpm = 44100, 256, 1200
        t = np.arange(frames) / hz
        for spec in SPECS:
            # Use the highest-numbered cylinder whose firing slot differs
            # from its physical number, including a high bit on the H16.
            slot = max(
                (i for i, cylinder in enumerate(spec.order) if cylinder != i + 1),
                key=spec.order.__getitem__,
            )
            physical = spec.order[slot] - 1
            with self.subTest(layout=spec.code, cylinder=physical + 1):
                step = spec.firing_hz(rpm) / hz
                crank = spec.angles[slot] * spec.cylinders / 720 + (
                    np.arange(frames) - 22
                ) * step

                def pulse(mask, spec=spec, crank=crank, step=step):
                    voice = Engine(9, spec)
                    voice.crank = crank[0] - step
                    voice.overrun = 1.0
                    with patch.object(voice, "rng") as rng:
                        rng.random.side_effect = np.zeros
                        rng.standard_normal.side_effect = np.zeros
                        return voice._pulses(
                            crank, np.full(frames, rpm), np.ones(frames), t,
                            hz, 0, np.ones(frames), miss_mask=mask,
                        )

                healthy = pulse(0)
                np.testing.assert_array_equal(pulse(1 << slot), healthy)
                missing = pulse(1 << physical)
                self.assertGreater(np.max(abs(healthy[:2])), 0.1)
                self.assertFalse(missing[:2].any())
                np.testing.assert_array_equal(missing[2:], healthy[2:])
                self.assertGreater(np.max(abs(missing[3])), 0.01)

    def test_recovered_cylinder_returns_on_the_same_crank_phase(self):
        healthy, troubled = Engine(41), Engine(41)
        source = SimpleNamespace(rpm=6200, gear=3, _shift_time=0.0)
        faulty = SimpleNamespace(**vars(source), ignition=SimpleNamespace())
        for mask in (1 << 6, 0, 0):
            faulty.ignition.miss_mask = mask
            clean = healthy.render(source, 0.88, 1764, 44100, pitch=0.86)
            rough = troubled.render(faulty, 0.88, 1764, 44100, pitch=0.86)
            np.testing.assert_array_equal(clean[2:], rough[2:])
            self.assertEqual(healthy.crank, troubled.crank)
            differences = np.array(clean[:2]) - np.array(rough[:2])
            if mask:
                self.assertGreater(differences.std(), 0.025)
            else:
                # Already released pulses keep ringing in the exhaust tail.
                self.assertFalse(differences[:, -256:].any())

    def test_worker_handoff_keeps_each_cars_mask_until_next_snapshot(self):
        lead, rival = Car(0, 0, 0), Car(4, 0, 0)
        for car, mask in ((lead, 0xAAA), (rival, 0x155)):
            car.rpm = 6100
            car.ignition = SimpleNamespace(miss_mask=mask)
        output = Mock()
        output.get_queue.return_value = None
        output.get_busy.return_value = False
        with (
            patch("pygame.mixer.get_init", return_value=(44100, -16, 2)),
            patch("pygame.mixer.Channel", return_value=output),
            patch("pygame.sndarray.make_sound"),
        ):
            motor = Motor()
            motor.levels.update(dict.fromkeys(motor.levels, 0.0), exhaust=1.0)
            live = LiveAudio.__new__(LiveAudio)
            live.local, live.levels, live.pipe = None, motor.levels, Mock()

            def update():
                live.update(lead, 0.84, False, traffic=[(rival, 0.75)])
                return live.pipe.send.call_args.args[0]

            sent = update()
            lead.ignition.miss_mask = rival.ignition.miss_mask = 0
            args, kwargs, _ = ForkingPickler.loads(ForkingPickler.dumps(sent))
            self.assertEqual(args[0].ignition.miss_mask, 0xAAA)
            self.assertEqual(kwargs["traffic"][0][0].ignition.miss_mask, 0x155)
            motor.update(*args, **kwargs)
            rough = motor.last_block.copy()
            motor.silence()
            args, kwargs, _ = update()
            self.assertIsNone(args[0].ignition)
            self.assertIsNone(kwargs["traffic"][0][0].ignition)
            motor.update(*args, **kwargs)
            self.assertGreater(np.std(rough.astype(float) - motor.last_block), 800)
