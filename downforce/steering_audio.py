"""Rack, linkage and local steering servo sounds from steering telemetry."""

from dataclasses import dataclass
from math import exp, sqrt, tau

import numpy as np

_KNOCK_TAIL = 0.072


@dataclass(frozen=True, slots=True)
class SteeringReading:
    """Copy the steering state for the audio worker."""

    wheel: float
    angle: float
    travel: float
    velocity: float
    effort: float
    assist: float
    pressure: float
    flow: float
    wear: float
    servo: float
    bent: float
    play: float
    kick: float
    mode: int

    @classmethod
    def capture(cls, car):
        rack = getattr(car, "rack", None)
        if rack is None:
            return None
        return cls(
            rack.wheel, rack.angle, rack.travel, rack.velocity, rack.effort, rack.assist,
            rack.pressure, rack.flow, rack.wear, rack.servo, rack.bent, rack.play, rack.kick,
            rack.mode,
        )


def _fraction(value):
    return max(0.0, min(1.0, value))


class SteeringAudio:
    """Render friction, linkage take-up and servo load without engine speed."""

    def __init__(self, seed):
        self.rng = np.random.default_rng(seed + 7457)
        self.phase = tau * self.rng.random(2)
        self.gains = [0.0, 0.0]
        self.frequencies = [0.0, 0.0]
        self.grain_tail = np.zeros(3)
        self.direction = 0
        self.kick = 0.0
        self.knock_age = _KNOCK_TAIL
        self.knock_level = self.knock_hz = 0.0

    def _targets(self, reading):
        if reading is None:
            self.direction = 0
            self.kick = 0.0
            return (0.0, 0.0)

        velocity = abs(reading.velocity)
        motion = max(0.0, velocity - 1.0) / (24.0 + velocity)
        load = _fraction((reading.effort - 1.0) / 15.0)
        wear = _fraction(reading.wear)
        binding = _fraction(reading.bent * reading.travel / 55.0)
        slack = max(0.60 * wear, _fraction((reading.play - 0.15) / 2.4))
        direction = (1 if reading.velocity > 0 else -1) if velocity > 3.0 else 0
        reversal = direction and self.direction and direction != self.direction
        if direction:
            self.direction = direction

        # One strike at load reversal or the rising edge of a rack kick.
        # Keep the event latched when the worker reuses the same reading.
        take_up = 0.0
        if reversal:
            take_up = _fraction((slack - 0.18) / 0.82) * (0.35 + 0.65 * motion)
        if reading.kick < 0.08:
            self.kick = 0.0
        shock = 0.0
        if reading.kick > 0.20 and (not self.kick or reading.kick > self.kick + 0.24):
            self.kick = reading.kick
            shock = reading.kick * (0.24 + 0.76 * slack)
        strike = max(take_up, shock)
        if strike:
            self.knock_age = 0.0
            self.knock_level = 0.10 * strike
            self.knock_hz = 172.0 + 61.0 * strike

        rack = motion * (0.005 + 0.014 * load + 0.016 * wear + 0.023 * binding)
        servo = 0.0
        if reading.mode and reading.assist > 0 and reading.flow > 0:
            flow = reading.flow / (1.2 + reading.flow)
            pressure = sqrt(_fraction(reading.pressure / 95.0))
            fatigue = _fraction(reading.servo)
            servo = motion * reading.assist * pressure * flow * (
                0.009 + 0.032 * load + 0.016 * fatigue
            )
            if servo:
                self.frequencies[1] = 295.0 + 185.0 * load + 115.0 * flow + 36.0 * fatigue
        if rack:
            self.frequencies[0] = velocity / 2.8
        return rack, servo

    def _tone(self, layer, target, samples, easing, hz, pitch):
        gain = self.gains[layer]
        if gain != target:
            gain = target + (gain - target) * easing
            tail = float(gain[-1])
            self.gains[layer] = target if abs(tail - target) < 1e-10 else tail
        phase = self.phase[layer] + samples * (tau * self.frequencies[layer] * pitch / hz)
        self.phase[layer] = float(phase[-1] % tau)
        return gain, phase

    def render(self, reading, frames, hz, pitch=1.0):
        wave = np.zeros(frames)
        if not frames:
            return wave
        rack, servo = self._targets(reading)
        if not (rack or servo or any(self.gains) or self.knock_age < _KNOCK_TAIL):
            return wave

        samples = np.arange(1, frames + 1)
        easing = np.exp(samples / (-0.004 * hz))
        if rack or self.gains[0]:
            gain, phase = self._tone(0, rack, samples, easing, hz, pitch)
            noise = np.concatenate((self.grain_tail, self.rng.standard_normal(frames)))
            self.grain_tail[:] = noise[-3:]
            grain = 0.32 * (noise[3:] + noise[2:-1] - noise[1:-2] - noise[:-3])
            wave += gain * ((0.76 + 0.24 * np.cos(phase)) * grain + 0.18 * np.sin(phase))
        if servo or self.gains[1]:
            gain, phase = self._tone(1, servo, samples, easing, hz, pitch)
            wave += gain * (np.sin(phase) + 0.21 * np.sin(2 * phase + 0.7))
        if self.knock_age < _KNOCK_TAIL:
            time = self.knock_age + (samples - 1) / hz
            angle = tau * self.knock_hz * time * pitch
            ring = np.sin(angle) + 0.35 * np.sin(2.29 * angle) + 0.14 * np.sin(6.17 * angle)
            decay = np.maximum(0.0, np.exp(-105 * time) - exp(-105 * _KNOCK_TAIL))
            wave += self.knock_level * decay * ring
            self.knock_age += frames / hz
        return wave
