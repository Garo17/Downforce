"""Fuel pump pressure and inlet cavitation on the car's own audio clock."""

from dataclasses import dataclass
from math import tau

import numpy as np


@dataclass(frozen=True, slots=True)
class FuelReading:
    pressure: float
    starvation: float
    cavitation: float
    backup: bool
    running: bool
    cut_mask: int

    @classmethod
    def capture(cls, car):
        delivery = getattr(car, "delivery", None)
        if delivery is None:
            return None
        return cls(
            delivery.pressure, delivery.starvation, delivery.cavitation,
            delivery.backup, delivery.running, delivery.cut_mask,
        )


class FuelPumpAudio:
    """Keep electric pump rotation independent of crank angle and spark."""

    def __init__(self, seed):
        self.rng = np.random.default_rng(seed + 4317)
        self.phase = tau * self.rng.random()
        self.speed = None
        self.level = self.cavitation = 0.0
        self.noise_tail = np.zeros(2)

    def render(self, delivery, throttle, frames, hz, pitch=1.0):
        if delivery is not None and delivery.running:
            pressure = max(0.0, delivery.pressure)
            load = 0.7 * pressure / (pressure + 3.0) + 0.3 * throttle
            cavitation = delivery.cavitation
            speed = (320 if delivery.backup else 265) - 38 * load + 14 * cavitation
            level = 0.012 + 0.033 * load
        else:
            speed = 0.60 * (self.speed or 0.0)
            level = cavitation = 0.0
            if self.level == 0:
                return np.zeros(frames)

        previous = speed if self.speed is None else self.speed
        rotation = np.linspace(previous, speed, frames + 1)[1:]
        phase = self.phase + np.cumsum(rotation) * (tau * pitch / hz)
        self.phase = float(phase[-1] % tau)
        self.speed = speed if level else None
        amplitude = np.linspace(self.level, level, frames + 1)[1:]
        rattle = np.linspace(self.cavitation, cavitation, frames + 1)[1:]
        self.level, self.cavitation = level, cavitation

        commutator = 5 * phase + 0.31 * np.sin(phase)
        signal = amplitude * (0.62 * np.sin(phase) + np.sin(commutator))
        if rattle.any():
            # Vapour bubbles collapse in short bursts at the pump inlet.
            noise = np.concatenate((self.noise_tail, self.rng.standard_normal(frames)))
            self.noise_tail[:] = noise[-2:]
            grain = noise[2:] - 0.52 * noise[1:-1] - 0.48 * noise[:-2]
            bursts = (0.5 + 0.5 * np.sin(2 * phase + 0.8)) ** 3
            signal += rattle * (0.22 * grain * bursts + 0.027 * np.sin(3 * phase))
        else:
            self.noise_tail.fill(0)
        return signal
