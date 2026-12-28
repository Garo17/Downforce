"""Crankpin impacts and oil pump roughness in the engine's mechanics stem."""

from dataclasses import dataclass
from math import tau

import numpy as np


@dataclass(frozen=True, slots=True)
class OilReading:
    """Keep the worker independent of subsequent physical wear and repairs."""

    pressure: float
    required: float
    starvation: float
    bearing_wear: float
    pump_wear: float
    failure: str

    @classmethod
    def capture(cls, car):
        oil = getattr(car, "lube", None)
        if oil is None:
            return None
        return cls(oil.pressure, oil.required, oil.starvation, oil.bearing_wear, oil.pump_wear, oil.failure)


def _above(value, onset):
    return max(0.0, min(1.0, (value - onset) / (1 - onset)))


def distress(oil):
    """Separate reversible loss of oil film from permanent surface damage."""
    if oil is None:
        return 0.0, 0.0
    deficit = _above(1 - oil.pressure / oil.required, 0.15) if oil.required > 0 else 0.0
    dry = _above(oil.starvation, 0.12)
    bearing = max(_above(oil.bearing_wear, 0.10), 0.74 * dry, 0.36 * deficit)
    pump = max(_above(oil.pump_wear, 0.18), 0.45 * dry, 0.32 * deficit)
    return bearing, pump


class OilAudio:
    """Allocate only for a distressed engine. Never advance its combustion RNG."""

    def __init__(self, seed, spec):
        self.rng = np.random.default_rng(seed + 1929)
        self.slot = seed % spec.cylinders
        self.strokes = ()
        self.resonance = 213 * (3 / spec.litres) ** 0.32
        self.tail = np.empty(0)
        self.pump = 0.0

    def mix(self, case, phase, load, pitch, hz, bearing, pump):
        """Ring the block at the actual firing angles, including uneven engines."""
        frames = len(case)
        width = round(hz * 0.032)
        signal = np.zeros(frames + width)
        signal[: len(self.tail)] = self.tail
        if bearing:
            samples = np.arange(width)
            for stroke in self.strokes:
                i = max(0, int(stroke))
                t = np.maximum(0, samples + i - stroke) * pitch[i] / hz
                # First the rod hammers the shell, then the crankcase rings.
                # The metal click is strongest with substantial clearance.
                angle = tau * self.resonance * t
                body = np.sin(angle) + 0.52 * np.sin(2.46 * angle)
                click = np.sin(6.73 * angle) + 0.46 * np.sin(12.3 * angle)
                hit = body * np.exp(-221 * t) + (0.44 + bearing) * click * np.exp(-720 * t)
                strike = bearing * (0.38 + 1.52 * load[i]) * self.rng.uniform(0.78, 1.2)
                signal[i : i + width] += strike * hit
        case += signal[:frames]
        self.tail = signal[frames:].copy()
        if pump or self.pump:
            # A ten-tooth rotor at half crank speed. Aerated oil produces
            # bursts of broadband chatter during each inlet pulse.
            rotor = phase * 0.5
            mesh = 10 * rotor + 0.52 * np.sin(rotor)
            chatter = self.rng.standard_normal(frames) * (0.5 + 0.5 * np.sin(mesh)) ** 3
            case += np.linspace(self.pump, pump, frames) * (
                0.16 * np.sin(mesh) + 0.073 * np.sin(2 * mesh) + 0.18 * chatter
            )
            self.pump = pump
        return bool(bearing or pump or self.tail.any())
