"""One charge model for the 120 Hz car simulation and the standalone test stand.

Gauge pressure is measured in bar. Shaft speed and charge are stored as
fractions of the fitted limits. Only the vehicle advances on-track state.
"""

from dataclasses import dataclass
from math import ceil, exp


def torque_factor(bar):
    """Game calibration after charge cooling and pumping losses."""
    return 1.0 + 0.30 * bar


@dataclass(frozen=True, slots=True)
class TurboSpec:
    name: str
    boost: float  # target gauge pressure, bar
    lag: float  # rotor acceleration time constant, seconds
    max_rpm: int

    def __post_init__(self):
        if not (
            0.4 <= self.boost <= 3.0
            and 0.1 <= self.lag <= 1.2
            and 0 < self.max_rpm <= 180000
        ):
            raise ValueError("Turbo settings outside workshop limits")


@dataclass(frozen=True, slots=True)
class TurboReading:
    rpm: float = 0.0
    boost: float = 0.0
    gate: float = 0.0
    flutter: float = 0.0


SMALL = TurboSpec("Small", 0.8, 0.18, 141000)
RACE = TurboSpec("Race", 1.6, 0.42, 119000)
LARGE = TurboSpec("Large", 2.4, 0.86, 98800)


class TurboState:
    """Shaft inertia, boost, wastegate and surge for a single compressor."""

    fatigue = 1.0  # The historical grid sets this once, independently of rotor state.

    def __init__(self, spec):
        self.configure(spec)
        self.reset()

    def reset(self):
        self.speed = self.pressure = self.gate = 0.0
        self.surge = self.pedal = self.stress = 0.0

    @property
    def boost(self):
        return self.pressure * self.spec.boost

    @property
    def rpm(self):
        return self.speed * self.spec.max_rpm

    @property
    def load(self):
        return self.pedal

    @property
    def flutter(self):
        return self.surge

    def snapshot(self):
        return TurboReading(self.rpm, self.boost, self.gate, self.surge)

    def configure(self, spec):
        """Retune a running compressor without restarting its rotor."""
        self.spec = spec
        # A lower pressure setting cracks the wastegate earlier on the
        # compressor map, at a lower shaft speed. The map is calibrated for the game.
        self.head_factor = (3.0 / spec.boost) ** 0.35

    def _advance(self, rpm, throttle, damage, seconds, limit=1.0):
        # The bypass bleeds turbine drive near the pressure setting. Its
        # actuator takes time to move and the rotor coasts when the fuel cuts.
        flow = max(0.0, (rpm - 0.08) / 0.92) ** 0.82
        drive = flow * throttle**0.76 * (1 - 0.58 * damage)
        command = min(1.0, max(0.0, (self.pressure / limit - 0.89) * 7.4))
        self.gate += (command - self.gate) * (1 - exp(-seconds / 0.035))
        target = 0.055 + 1.48 * drive * (1 - 0.68 * self.gate)
        inertia = self.spec.lag if target > self.speed else 0.15 + self.spec.lag * 0.47
        self.speed += (target - self.speed) * (1 - exp(-seconds / inertia))
        self.speed = min(1.0, self.speed)

        # Sudden closure traps charge. Only a loaded compressor produces
        # successive reversals of flow. Opening the throttle damps them.
        drop = max(0.0, self.pedal - throttle)
        self.pedal = throttle
        self.surge *= exp(-seconds * (3.25 + 15 * throttle))
        self.surge = min(1.0, self.surge + 1.45 * drop * max(0, self.pressure - 0.10))
        head = min(1.0, self.head_factor * max(0.0, (self.speed**2 - 0.04) / 0.96))
        supply = min(limit, head) * (0.10 + 0.90 * throttle) * (1 - 0.42 * self.surge)
        self.pressure += (supply - self.pressure) * (1 - exp(-seconds / 0.052))
        return self.speed, self.pressure, self.gate, self.surge

    def step(self, dt, revs, throttle, damage=0.0, limit=1.0):
        # Resolve the short wastegate and charge time constants independently
        # of frame rate. The mixer uses the same integrator on the test stand.
        count = max(1, ceil(dt / 0.004))
        for _ in range(count):
            self._advance(revs, throttle, damage, dt / count, limit)
        # Thermal load outlasts a gear cut. Keep a short average in bar so
        # that the 10 Hz wear clock cannot miss every brief burst of boost.
        self.stress += (self.boost * throttle - self.stress) * (1 - exp(-dt / 1.6))
