"""Pump, valve and fluid-line sounds from hydraulic telemetry."""

from dataclasses import dataclass
from math import sqrt, tau

import numpy as np

_VALVE_TAIL = 0.09


@dataclass(frozen=True, slots=True)
class HydraulicReading:
    """Copy the hydraulic circuits for the audio worker."""

    powered: bool
    assisted: bool
    mode: int
    pressure: float
    target: float
    fluid: float
    temperature: float
    leak: float
    rate: float
    wear: float
    accumulator: float
    reserve: float
    flow: float
    relief: float
    actuation: float
    rpm: float
    brake_leak: tuple[float, float]
    brake_pressure: tuple[float, float]

    @classmethod
    def capture(cls, car):
        state = getattr(car, "hydraulics", None)
        if state is None:
            return None
        return cls(
            state.powered, state.assisted, state.mode, state.pressure, state.target, state.fluid,
            state.temperature, state.leak, state.rate, state.wear, state.accumulator, state.reserve,
            state.flow, state.relief, state.actuation, state.rpm,
            tuple(state.brake_leak), tuple(state.brake_pressure),
        )


def _fraction(value):
    return max(0.0, min(1.0, value))


def _levels(reading, pressure, speed):
    if reading is None:
        return (0.0,) * 4

    whine = cavitation = relief = 0.0
    if speed:
        flow = max(0.0, reading.flow)
        load = flow / (3.0 + flow)
        motion = min(1.0, reading.rpm / 2000)
        aeration = _fraction((0.5 - reading.fluid) / 0.45)
        hot = _fraction((reading.temperature - 105) / 65)
        wear = _fraction((reading.wear - 0.25) / 0.75)
        whine = motion * (0.006 + 0.014 * pressure + 0.033 * load) * (1 - 0.55 * aeration)
        cavitation = 0.105 * motion * _fraction(aeration + 0.30 * wear + 0.15 * hot) * (
            0.55 + 0.45 * (1 - pressure)
        )
        relief = 0.037 * _fraction(reading.relief) * sqrt(pressure)

    rate = max(0.0, reading.rate)
    main_leak = _fraction(reading.leak) * (0.35 + 0.65 * rate / (2.0 + rate))
    brake_leak = sum(
        _fraction(leak) * sqrt(_fraction(bar / 90.0))
        for leak, bar in zip(reading.brake_leak, reading.brake_pressure, strict=True)
    )
    hiss = 0.060 * min(1.0, main_leak * sqrt(pressure) + 0.50 * brake_leak)
    return whine, cavitation, relief, hiss


def _gain(previous, level, easing):
    if previous == level:
        return level, level
    curve = level + (previous - level) * easing
    tail = float(curve[-1])
    return curve, level if abs(tail - level) < 1e-12 else tail


class HydraulicAudio:
    """Render the shaft-driven hydraulic plant and pressure transients in mono."""

    def __init__(self, seed):
        self.rng = np.random.default_rng(seed + 6197)
        self.phase = tau * self.rng.random()
        self.speed = 0.0
        self.levels = (0.0,) * 4
        self.noise_tail = np.zeros(3)
        self.actuating = False
        self.actuation = 0.0
        self.valve_age = 1.0
        self.valve_level = self.valve_hz = 0.0

    def render(self, reading, frames, hz, pitch=1.0):
        wave = np.zeros(frames)
        if not frames:
            return wave

        supply = bool(reading and reading.powered and reading.mode != 2)
        speed = 0.76 * max(0.0, reading.rpm) / 60 if supply else 0.0
        pressure = 0.0
        if reading is not None:
            rating = reading.target if reading.powered else 38.0
            pressure = _fraction(reading.pressure / max(1.0, rating))
        # An isolated pump can leave pressure in the accumulator.
        actuation = reading.actuation if reading and reading.powered and pressure > 0.05 else 0.0
        actuating = actuation > (0.12 if self.actuating else 0.24)
        if actuating and (not self.actuating or actuation > self.actuation + 0.25):
            # A depleted or worn accumulator cushions the valve strike less.
            hard = _fraction(0.65 * reading.accumulator + 0.75 * (1 - reading.reserve))
            self.valve_age = 0.0
            assist = 1.0 if reading.assisted else 0.52
            self.valve_level = (0.025 + 0.040 * hard) * sqrt(pressure) * actuation * assist
            self.valve_hz = 480 + 235 * hard
        self.actuating, self.actuation = actuating, actuation

        targets = _levels(reading, pressure, speed)
        if not (any(targets) or any(self.levels) or self.valve_age < _VALVE_TAIL):
            return wave
        flowing = any(targets[1:]) or any(self.levels[1:])
        samples = np.arange(1, frames + 1)
        easing = np.exp(samples / (-0.0025 * hz)) if self.levels != targets else None
        gains = [_gain(old, new, easing) for old, new in zip(self.levels, targets, strict=True)]
        self.levels = tuple(level for _, level in gains)
        whine, cavitation, relief, hiss = (curve for curve, _ in gains)

        # Eleven pressure pulses per shaft turn, modulated by pump rotation.
        shaft = speed or self.speed
        phase = self.phase + samples * (tau * shaft * pitch / hz)
        self.phase = float(phase[-1] % tau)
        self.speed = shaft if speed or any(self.levels[:3]) else 0.0
        teeth = 11 * phase + 0.22 * np.sin(phase)
        period = 11 * shaft * pitch / hz
        main = _fraction((0.48 - period) * 25)
        harmonic = _fraction((0.48 - 2 * period) * 25)
        wave += whine * (main * np.sin(teeth) + 0.22 * harmonic * np.sin(2 * teeth + 0.35))

        if flowing:
            noise = np.concatenate((self.noise_tail, self.rng.standard_normal(frames)))
            self.noise_tail[:] = noise[-3:]
            grain = 0.32 * (noise[3:] + noise[2:-1] - noise[1:-2] - noise[:-3])
            spray = 0.37 * (noise[3:] - noise[2:-1])
            burst = (0.55 + 0.45 * np.sin(3 * phase + 0.8)) ** 3
            wave += cavitation * burst * (grain + 0.22 * np.sin(3 * phase))
            wave += relief * (0.72 + 0.28 * np.sin(teeth)) * (0.65 * spray + 0.35 * grain)
            wave += hiss * spray
        else:
            self.noise_tail.fill(0)

        if self.valve_age < _VALVE_TAIL:
            time = self.valve_age + (samples - 1) / hz
            angle = tau * self.valve_hz * time * pitch
            ring = np.sin(angle) + 0.44 * np.sin(2.46 * angle) + 0.20 * np.sin(4.15 * angle)
            decay = np.maximum(0.0, np.exp(-180 * time) - np.exp(-180 * _VALVE_TAIL))
            wave += self.valve_level * decay * ring
            self.valve_age += frames / hz
        return wave
