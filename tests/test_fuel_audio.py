"""Fuel cuts share the crank clock, and pump noise lives in the mechanics mix."""

import unittest
from dataclasses import asdict, replace
from multiprocessing.reduction import ForkingPickler
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from downforce.audio_stream import LiveAudio
from downforce.engine_audio import Engine
from downforce.fuel_audio import FuelPumpAudio, FuelReading
from downforce.sound import Motor
from downforce.vehicle import Car

HEALTHY = FuelReading(3.5, 0, 0, False, True, 0)
STARVED = replace(HEALTHY, pressure=0.7, cavitation=0.85, starvation=0.8, cut_mask=0xFFF)
HZ, FRAMES = 44100, 1764


class FuelAudioTests(unittest.TestCase):
    def test_fuel_and_spark_cuts_combine_without_changing_crank_phase(self):
        source = SimpleNamespace(
            rpm=6400, gear=3, _shift_time=0.0, ignition=SimpleNamespace(miss_mask=0),
        )
        healthy, starved, ignition = (Engine(23) for _ in range(3))
        for fuel_mask in (0x55, 0, 0):
            source.ignition.miss_mask = 0
            source.delivery = HEALTHY
            clean = healthy.render(source, 0.86, FRAMES, HZ, pitch=0.91)
            source.ignition.miss_mask = 0x31 if fuel_mask else 0
            source.delivery = replace(STARVED, cut_mask=fuel_mask)
            rough = starved.render(source, 0.86, FRAMES, HZ, pitch=0.91)
            source.ignition.miss_mask |= fuel_mask
            source.delivery = None
            spark_only = ignition.render(source, 0.86, FRAMES, HZ, pitch=0.91)
            np.testing.assert_array_equal(rough, spark_only)
            np.testing.assert_array_equal(clean[2:], rough[2:])
            self.assertEqual(healthy.crank, starved.crank)
            difference = np.asarray(clean[:2]) - np.asarray(rough[:2])
            if fuel_mask:
                self.assertGreater(difference.std(), 0.05)
            else:
                self.assertFalse(difference[:, -256:].any())

    def test_pump_responds_to_load_backup_and_vapour(self):
        def waveform(delivery, throttle):
            pump = FuelPumpAudio(53)
            pump.render(delivery, throttle, FRAMES, HZ)
            return pump.render(delivery, throttle, 4 * FRAMES, HZ)

        def peak(wave):
            spectrum = np.abs(np.fft.rfft(wave * np.hanning(len(wave))))
            return HZ * np.argmax(spectrum) / len(wave)

        normal = waveform(HEALTHY, 0.82)
        self.assertGreater(normal.std(), 1.2 * waveform(HEALTHY, 0.1).std())
        backup = waveform(replace(HEALTHY, backup=True), 0.82)
        self.assertGreater(peak(backup), peak(normal) + 240)
        vapour = waveform(STARVED, 0.82)
        self.assertGreater(vapour.std(), 2.5 * normal.std())
        pump = FuelPumpAudio(53)
        self.assertFalse(pump.render(None, 0.82, FRAMES, HZ).any())
        pump.render(STARVED, 0.82, FRAMES, HZ)
        shutdown = pump.render(replace(STARVED, running=False), 0.82, FRAMES, HZ)
        self.assertGreater(shutdown.std(), 0.01)
        self.assertEqual(shutdown[-1], 0)
        self.assertFalse(pump.render(None, 0.82, FRAMES, HZ).any())

    def test_worker_and_mixer_use_detached_fuel_readings_for_both_cars(self):
        car, rival = Car(0, 0, 0), Car(5, 0, 0)
        car.rpm = rival.rpm = 6100
        car.delivery = SimpleNamespace(**asdict(STARVED))
        rival.delivery = SimpleNamespace(**asdict(replace(HEALTHY, backup=True)))
        channel = Mock()
        channel.get_queue.return_value = None
        channel.get_busy.return_value = False
        with (
            patch("pygame.mixer.get_init", return_value=(HZ, -16, 2)),
            patch("pygame.mixer.Channel", return_value=channel),
            patch("pygame.sndarray.make_sound"),
        ):
            motor = Motor()
            motor.levels.update(dict.fromkeys(motor.levels, 0.0))
            live = LiveAudio.__new__(LiveAudio)
            live.local, live.levels, live.pipe = None, motor.levels, Mock()
            live.update(car, 0.84, False, traffic=[(rival, 0.75)])
            sent = live.pipe.send.call_args.args[0]
            car.delivery.cut_mask = 0
            car.delivery.cavitation = 0
            rival.delivery.backup = False
            args, kwargs, _ = ForkingPickler.loads(ForkingPickler.dumps(sent))
            self.assertEqual(args[0].delivery, STARVED)
            self.assertTrue(kwargs["traffic"][0][0].delivery.backup)
            motor.update(*args, **kwargs)
            self.assertFalse(motor.last_block.any())
            motor.silence()
            motor.levels["mechanics"] = 1.0
            motor.update(*args, **kwargs)
            dry = motor.last_block.copy()
            motor.silence()
            motor.update(car, 0.84, False, traffic=[(rival, 0.75)])
            self.assertGreater((dry.astype(float) - motor.last_block).std(), 60)
            motor.silence()
            motor.levels["mechanics"] = 0.0
            motor.levels["exhaust"] = 1.0
            motor.update(*args, **kwargs)
            cut = motor.last_block.copy()
            motor.silence()
            motor.update(car, 0.84, False, traffic=[(rival, 0.75)])
            self.assertGreater((cut.astype(float) - motor.last_block).std(), 700)
