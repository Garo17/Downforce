"""Synthesise turbo sound from car telemetry or the stand's own rotor."""

from functools import lru_cache
from math import tau

import numpy as np

from .boost import LARGE, RACE, SMALL, TurboReading, TurboSpec, TurboState

# Keep the public preset imports used by the workshop and release tools.
__all__ = ["LARGE", "LAYERS", "RACE", "SMALL", "Turbo", "TurboReading", "TurboSpec"]

LAYERS = ("spool", "boost", "wastegate", "flutter")

# Relative levels at the four microphones. Shaft and discharge are heard on
# the inlet side. The short bypass pipe vents next to the exhaust outlet.
_MICS = {
    "chase": (0.94, 0.90, 1.0, 0.94),
    "cockpit": (0.90, 1.14, 0.55, 1.08),
    "broadcast": (0.80, 0.85, 0.88, 0.84),
    "trackside": (0.74, 0.67, 1.04, 0.75),
}


@lru_cache(maxsize=12)
def _ports(hz):
    """Short band-pass filters for the duct, bypass jet and compressor inlet."""
    n = np.arange(-round(hz * 0.00115), round(hz * 0.00115) + 1)
    window = np.hanning(len(n))

    def port(low, high):
        def lowpass(f):
            ratio = min(0.94, 2 * f / hz)
            return ratio * np.sinc(n * ratio)

        taps = (lowpass(high) - lowpass(low)) * window
        return taps / np.linalg.norm(taps)

    return port(520, 3340), port(740, 5000), port(420, 1980)


class Turbo(TurboState):
    """Interpolate the simulated charge between mixer blocks. When the
    engine is on the rollers or in the virtual pit lane, run a local rotor.
    Doppler affects sound frequencies only.
    """

    def __init__(self, seed, spec):
        super().__init__(spec)
        self.rng = np.random.default_rng(seed + 8719)
        self.reading = TurboReading()
        self.shaft, self.beat, self.tone = self.rng.uniform(0, tau, 3)
        self.history = None
        self.stems = None
        self.gains = None

    def _envelopes(self, revs, load, damage, hz, measured=None):
        n = len(revs)
        if measured is not None:
            start = self.speed, self.pressure, self.gate, self.surge
            self.speed = measured.rpm / self.spec.max_rpm
            self.pressure = measured.boost / self.spec.boost
            self.gate = measured.gate
            self.surge = measured.flutter
            self.reading = measured
            return np.linspace(
                start, (self.speed, self.pressure, self.gate, self.surge), n + 1
            )[1:].T
        count = max(1, (n + hz // 250 - 1) // (hz // 250))
        values = np.empty((count + 1, 4))
        values[0] = self.speed, self.pressure, self.gate, self.surge
        for j in range(count):
            i = min(n - 1, (2 * j + 1) * n // (2 * count))
            values[j + 1] = self._advance(
                float(revs[i]), float(load[i]), damage, n / (hz * count)
            )
        self.reading = self.snapshot()
        x = np.arange(1, n + 1)
        ticks = np.linspace(0, n, count + 1)
        return tuple(np.interp(x, ticks, v) for v in values.T)

    def _air(self, n, hz):
        ports = _ports(hz)
        width = len(ports[0]) - 1
        if self.history is None or self.history.shape[1] != width:
            self.history = np.zeros((3, width))
        # Draw one triplet per sample so a different mixer block size
        # cannot reshuffle the random air streams between the three ports.
        air = np.hstack((self.history, self.rng.standard_normal((n, 3)).T))
        self.history[:] = air[:, -width:]
        return tuple(
            np.convolve(a, h, "valid") for a, h in zip(air, ports, strict=True)
        )

    def render(self, revs, load, damage, pitch, crank, hz, measured=None):
        """Emit four mono stems. Return the exhaust damping and inlet gain."""
        spec = self.spec
        speed, pressure, gate, surge = self._envelopes(revs, load, damage, hz, measured)
        duct, jet, inlet = self._air(len(revs), hz)
        # Rotor imbalance and blade passage follow integrated shaft speed,
        # even as the crank slows on a shift. Fade orders before Nyquist.
        step = tau * pitch / hz
        frequency = (spec.max_rpm / 60) * speed
        shaft = self.shaft + np.cumsum(step * frequency * (1 + 0.005 * inlet))
        self.shaft = float(shaft[-1] % (16 * tau))
        angle = shaft + 0.28 * np.sin(shaft / 16 + 0.2 * inlet)
        blade = np.clip((0.47 - frequency * pitch * 5 / hz) * 12, 0, 1)
        whine = (
            np.sin(angle)
            + 0.32 * np.sin(2 * angle + 0.38)
            + 0.16 * np.sin(5 * angle) * blade
        )
        # Air rush grows with charge and continues briefly after a lift.
        strength = (spec.boost / 1.6) ** 0.43
        spool = 0.061 * speed**1.34 * (0.78 + 0.34 * load) * (whine + 0.25 * duct)
        boost = strength * pressure**0.78 * (0.052 * duct + 0.035 * inlet)
        # Unmuffled exhaust pulses leak around the turbine when the gate
        # opens. More opening increases both the rasp and the turbulent jet.
        fire = tau * crank
        spit = np.cos(fire) + 0.46 * np.sin(2 * fire + 0.83)
        wastegate = (0.124 * jet * (1 + 0.62 * spit) + 0.107 * spit) * gate * load

        # A decelerating train of pitched air bursts after a loaded lift.
        # Strong flow reversal is fast and bright, then dies back as the
        # compressor loses head. Retain both phases across mixer boundaries.
        beat = self.beat + np.cumsum(step * (5.4 + 6.9 * surge + 3.4 * speed))
        self.beat = float(beat[-1] % tau)
        valve = (0.5 + 0.5 * np.cos(beat)) ** 2
        tone = self.tone + np.cumsum(
            step * (332 + 523 * speed + 277 * valve + 49 * inlet)
        )
        self.tone = float(tone[-1] % tau)
        flutter = (
            (0.26 * inlet + 0.22 * duct + 0.26 * np.sin(tone) + 0.12 * np.sin(2 * tone))
            * (0.10 + 0.92 * valve)
            * surge
            * strength
        )
        self.stems = spool, boost, wastegate, flutter
        # The turbo absorbs exhaust energy, with a little direct sound
        # returning as the gate opens. Charge also changes induction level.
        return 0.76 + 0.14 * gate + 0.07 * pressure, 0.91 + 0.22 * pressure

    def mix(self, levels, mic):
        gains = tuple(
            levels.get(k, 1.0) * g for k, g in zip(LAYERS, _MICS[mic], strict=True)
        )
        if self.gains is not None and self.gains != gains:
            scale = np.linspace(self.gains, gains, len(self.stems[0])).T
        else:
            scale = gains
        self.gains = gains
        shaft, air, gate, surge = (
            a * b for a, b in zip(self.stems, scale, strict=True)
        )
        mono = shaft + air + gate + surge
        width = 0.09 * shaft + 0.16 * (air - gate) + 0.21 * surge
        return mono + width, mono - width
