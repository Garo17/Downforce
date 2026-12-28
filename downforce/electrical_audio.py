"""Alternator, drive belt and starter sounds from electrical telemetry."""

from dataclasses import dataclass
from math import tau

import numpy as np


@dataclass(frozen=True, slots=True)
class ElectricalReading:
    voltage: float
    output: float
    slip: float
    cranking: bool
    isolated: bool
    load: float
    rpm: float

    @classmethod
    def capture(cls, car):
        state = getattr(car, "electrical", None)
        if state is None:
            return None
        return cls(
            state.voltage, state.output, state.slip, state.cranking, state.isolated, state.load, state.rpm,
        )


class _Rotor:
    def __init__(self, phase):
        self.phase = phase
        self.speed = 0.0
        self.level = 0.0

    def block(self, speed, level, frames, hz, pitch):
        if not (level or self.level):
            return None
        previous = self.speed if self.level else speed
        turn = np.linspace(previous, speed, frames + 1)[1:]
        angle = self.phase + np.cumsum(turn) * (tau * pitch / hz)
        self.phase = float(angle[-1] % tau)
        self.speed = speed
        # Ramp changes across a few milliseconds, including a broken belt.
        n = min(frames, max(1, round(hz * 0.008)))
        gain = np.full(frames, level)
        gain[:n] = np.linspace(self.level, level, n + 1)[1:]
        self.level = level
        return angle, gain


def _ring(time, frequency, decay, delay=0.0):
    t = np.maximum(0.0, time - delay)
    angle = tau * frequency * t
    return np.exp(-decay * t) * (
        np.sin(angle) + 0.46 * np.sin(2.33 * angle) + 0.22 * np.sin(4.21 * angle)
    )


class ElectricalAudio:
    def __init__(self, seed):
        rng = np.random.default_rng(seed + 3539)
        self.alternator, self.belt, self.starter = (_Rotor(phase) for phase in rng.uniform(0, tau, 3))
        self.isolated = None
        self.charging = self.cranking = False
        self.relay_age = self.solenoid_age = 1.0
        self.solenoid_weak = False

    def render(self, reading, frames, hz, pitch=1.0):
        """Generate one mono block without advancing the simulation."""
        wave = np.zeros(frames)
        if not frames:
            return wave
        if reading is None:
            self.isolated = None
            self.charging = self.cranking = False
            self.relay_age = self.solenoid_age = 1.0

        rpm = reading.rpm if reading else 0.0
        cranking = reading.cranking if reading else False
        isolated = reading.isolated if reading else None
        voltage = reading.voltage if reading else 0.0
        slip = reading.slip if reading else 1.0
        drive = bool(rpm > 0 and slip < 1 and not cranking)
        rotor_hz = 1.9 * rpm * (1 - slip) / 60 if drive else 0.0
        output = max(0.0, reading.output) if drive and not isolated else 0.0
        charge = output / (30 + output)
        demand = max(0.0, reading.load) if drive else 0.0
        motion = min(1.0, rpm / 2400)
        whine = rotor_hz * 8 * pitch / hz
        if alternator := self.alternator.block(
            rotor_hz, motion * (0.013 + 0.062 * charge) if drive else 0.0, frames, hz, pitch
        ):
            angle, gain = alternator
            ripple = 8 * angle + 0.23 * np.sin(angle)
            overtone = max(0.0, min(1.0, (0.23 - whine) * 20))
            wave += gain * (np.sin(ripple) + 0.24 * overtone * np.sin(2 * ripple + 0.18))

        if belt := self.belt.block(
            770 + 0.071 * rpm - 160 * slip,
            (0.17 + 0.17 * demand / (20 + demand)) * slip**1.28 * motion if drive else 0.0,
            frames, hz, pitch,
        ):
            angle, gain = belt
            # Rubber grabs and releases at the pulley, warbling the squeal.
            pulley = alternator[0] if alternator else 0.0
            friction = angle + 0.58 * np.sin(pulley)
            chatter = 0.73 + 0.27 * np.sin(pulley + 0.6)
            wave += gain * chatter * (np.sin(friction) + 0.25 * np.sin(2 * friction + 0.44))

        power = min(1.0, max(0.0, (voltage - 8.0) / 2.0)) if cranking else 0.0
        crank = min(rpm, 385.0) if rpm > 0 else 70 + 220 * power
        if starter := self.starter.block(crank / 60, 0.18 * power, frames, hz, pitch):
            angle, gain = starter
            compression = 6 * angle
            motor = 86 * angle + 0.78 * np.sin(compression)
            pulse = (0.55 + 0.45 * np.sin(compression)) ** 2
            wave += gain * (0.54 * np.sin(motor) + 0.19 * np.sin(2 * motor) + pulse * np.sin(23 * angle))

        charging = output > (0.65 if self.charging else 1.8)
        if self.isolated is not None and voltage > 4 and (
            charging != self.charging or isolated != self.isolated
        ):
            self.relay_age = 0.0
        if cranking and not self.cranking and voltage > 4:
            self.solenoid_age = 0.0
            self.solenoid_weak = voltage < 9.2
        self.charging, self.cranking, self.isolated = charging, cranking, isolated

        if self.relay_age < 0.05 or self.solenoid_age < 0.23:
            time = np.arange(frames) / hz
            if self.relay_age < 0.05:
                wave += 0.13 * _ring(time + self.relay_age, 1160 if charging else 830, 179)
            if self.solenoid_age < 0.23:
                start = time + self.solenoid_age
                wave += 0.23 * _ring(start, 540, 143)
                if self.solenoid_weak:
                    wave += 0.18 * _ring(start, 755, 170, delay=0.069)
                    wave += 0.15 * _ring(start, 660, 152, delay=0.168)
            self.relay_age += frames / hz
            self.solenoid_age += frames / hz
        return wave
