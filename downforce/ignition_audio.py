"""Starter, cylinder catch, flywheel run-down and hot metal on the audio clock."""

from dataclasses import dataclass
from math import tau
from types import SimpleNamespace

import numpy as np

LAYERS = ("electrics", "starter", "firing", "rundown")
ENGAGE = 0.36
START_TIME = 2.45
CRASH_STOP_TIME = 1.25


@dataclass(frozen=True, slots=True)
class Switch:
    """Seconds since the key was turned, independent of the running tachometer."""

    age: float
    off: bool = False


def grid_starts(cars, countdown):
    """Stagger the starters within the three real-time seconds before the lights."""
    if not countdown:
        return {}
    elapsed = 3 - countdown / 120
    return {
        car: Switch(age)
        for i, car in enumerate(cars)
        if (age := elapsed - 0.085 * i) < START_TIME
    }


def crash_stops(cars, elapsed, retirements):
    """Keep a shut-down car in the mix for the flywheel rundown."""
    return {
        cars[i]: Switch(age, off=True)
        for i, stopped in retirements
        if cars[i].rpm == 0 and 0 <= (age := elapsed - stopped) < CRASH_STOP_TIME
    }


def catch_time(spec):
    return 0.91 + 0.017 * spec.cylinders + 0.055 * (spec.litres - 2)


def coast_time(spec):
    return 0.71 + 0.018 * spec.cylinders + 0.06 * (spec.litres - 2)


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def revs(spec, age, off):
    """Acoustic RPM only. Compression slows the motor before the first firing."""
    if off:
        return spec.idle * np.maximum(0, 1 - age / coast_time(spec)) ** 1.65
    u = np.maximum(0, age - ENGAGE)
    speed = 320 - 7 * spec.cylinders
    cranking = speed * (1 - np.exp(-22 * u))
    cranking *= 1 - 0.14 * np.sin(tau * speed * spec.cylinders / 120 * u)
    cranking *= 1 - 0.085 * np.sin(29 * u) - 0.04 * np.sin(15 * u)
    fire = np.maximum(0, age - catch_time(spec))
    flare = spec.idle * (1 + 0.68 * np.exp(-3.6 * np.maximum(0, fire - 0.31)))
    flare += 145 * np.sin(39 * fire) * np.exp(-2.4 * fire)
    return cranking + (flare - cranking) * _smooth(fire / 0.34)


def _ring(t, at, frequency, decay):
    """A short strike excites two inharmonic modes and a brighter attack."""
    if t[-1] < at or t[0] > at + 9 / decay:
        return 0.0
    u = t - at
    active = (u >= 0) & (u < 9 / decay)
    if not active.any():
        return 0.0
    wave = np.zeros_like(t)
    dt = u[active]
    phase = tau * frequency * dt
    wave[active] = np.exp(-decay * dt) * (
        np.sin(phase)
        + 0.46 * np.sin(2.37 * phase)
        + 0.32 * np.sin(4.21 * phase) * np.exp(-410 * dt)
    )
    return wave


class Ignition:
    def __init__(self, seed):
        self.seed = seed
        self.rng = np.random.default_rng(seed + 183)
        self.last = None
        self.end = 0.0
        self.angle = 0.0
        self.gains = None

    def _clock(self, cue, n, hz):
        # A worker may refill several blocks on one reading. Never replay a
        # contact click. Seek on a new switch edge, loop or large time jump.
        if self.last is None or self.last.off != cue.off or cue.age < self.last.age:
            self.end = cue.age
            self.angle = 0.0
        elif cue.age > self.end + 0.12:
            self.end = cue.age
        t = self.end + np.arange(n) / hz
        self.end += n / hz
        self.last = cue
        return t

    def _texture(self, n, hz):
        # Broadband motor brushes and a low band for the bell housing.
        width = max(2, round(hz / 900))
        noise = self.rng.standard_normal(n + width)
        total = np.cumsum(noise)
        low = (total[width:] - total[:-width]) / np.sqrt(width)
        edge = max(1, width // 6)
        grain = (total[-n:] - total[-n - edge : -edge]) / np.sqrt(edge)
        return low, grain

    def _start(self, spec, t, crank, low, grain):
        fire = catch_time(spec)
        relay = 0.32 * _ring(t, 0.048, 1480, 132) + 0.17 * _ring(t, 0.059, 870, 215)
        relay += 0.26 * _ring(t, ENGAGE - 0.018, 610, 96)
        relay += 0.21 * _ring(t, fire + 0.16, 1270, 124)
        # The pump comes up to speed, then settles to a faint running whine.
        u = np.maximum(0, t - 0.063)
        pump = tau * (385 + self.seed % 23) * (u - 0.044 * (1 - np.exp(-u / 0.044)))
        hum = 0.019 * np.sin(pump) + 0.009 * np.sin(2 * pump + 0.3)
        hum += 0.014 * low + 0.01 * grain
        relay += hum * _smooth(u / 0.05) * (1 - _smooth((t - 0.33) / 0.7))
        relay += 0.105 * grain * np.exp(-212 * np.abs(t - 0.051))

        load = crank * spec.cylinders / 2
        teeth = crank * (84 + 2 * spec.teeth) + 0.81 * np.sin(load)
        motor = 0.053 * np.sin(teeth) + 0.027 * np.sin(2 * teeth)
        motor += 0.031 * np.sin(crank * 11) + 0.022 * np.sin(crank * 23)
        motor += 0.034 * grain + 0.046 * low
        # Compression at every second revolution of each cylinder.
        motor *= 0.74 + 0.26 * np.sin(load + 0.9)
        motor += np.maximum(0, np.cos(load)) ** 5 * (
            0.072 * np.sin(crank * 18) + 0.074 * low + 0.026 * grain
        )
        motor *= _smooth((t - ENGAGE) / 0.08) * (1 - _smooth((t - fire) / 0.13))
        motor += 0.34 * _ring(t, ENGAGE, 190, 54)
        motor += 0.18 * _ring(t, fire + 0.1, 430, 57)
        motor += 0.13 * grain * np.exp(-81 * np.abs(t - ENGAGE - 0.012))
        return relay, motor

    def _stop(self, spec, t, crank, rpm, low, grain):
        coast = coast_time(spec)
        load = crank * spec.cylinders / 2
        # The flywheel coasts against the valves. Each compression stroke
        # gets farther apart before the last kick against the engine mounts.
        rotor = 0.017 * np.sin(spec.teeth * crank) + 0.035 * np.sin(crank * 3)
        rotor += 0.054 * low + 0.012 * grain
        rotor += np.maximum(0, np.cos(load)) ** 7 * (
            0.067 * np.sin(9 * crank) + 0.074 * low + 0.052 * grain
        )
        rotor *= _smooth(t / 0.03) * np.minimum(1, rpm / 340)
        rotor += 0.19 * _ring(t, coast * 0.73, 104, 53)
        rotor += 0.08 * _ring(t, coast * 0.78, 287, 105)
        if t[0] < coast:
            rotor += (
                (0.13 * low + 0.065 * grain)
                * np.exp(-62 * np.abs(t - coast * 0.73))
                * (t < coast)
            )
        # Contraction ticks become sparser as the pipes cool.
        for j, delay in enumerate((0.04, 0.15, 0.37, 0.71, 1.18, 1.97, 3.21, 5.37)):
            at = coast + delay
            if t[-1] < at - 0.015 or t[0] > at + 0.09:
                continue
            freq = 1580 + (self.seed + j * j * 271 + spec.cylinders * 59) % 740
            tick = 0.54 * _ring(t, at, freq, 164 + 7 * j)
            tick += 0.9 * grain * np.exp(-535 * np.abs(t - at))
            tick += 0.32 * _ring(t, at + 0.001, 687, 220)
            rotor += (0.14 - 0.011 * j) * tick
        return 0.28 * _ring(t, 0.014, 1050, 136), rotor

    def render(
        self, engine, source, gas, cue, levels, mic, n, hz, damage=0, pitch=1, lab=False
    ):
        """Keep the regular exhaust, induction and turbo on the car's own voice."""
        if cue is None:
            interrupted = self.last and (
                self.last.off or self.end < catch_time(engine.spec) + 0.2
            )
            self.last = self.gains = None
            layers = engine.render(source, gas, n, hz, damage, pitch)
            if interrupted:
                for layer in layers:
                    layer *= _smooth(np.arange(n) / (0.008 * hz))
            return layers, 0.0, 1.0

        spec = engine.spec
        t = self._clock(cue, n, hz)
        rpm = revs(spec, t, cue.off)
        crank = self.angle + np.cumsum(rpm) * (tau * pitch / (60 * hz))
        self.angle = float(crank[-1] % (2 * tau))
        target = tuple(levels.get(k, 1.0) for k in LAYERS)
        if self.gains is None:
            self.gains = target
        power, starter, firing, rundown = np.linspace(self.gains, target, n).T
        self.gains = target
        low, grain = self._texture(n, hz)

        if cue.off:
            relay, coast = self._stop(spec, t, crank, rpm, low, grain)
            effects = power * relay + rundown * coast
            spark = np.zeros(n)
            gate = 1 - _smooth(t / 0.055)
        else:
            relay, motor = self._start(spec, t, crank, low, grain)
            effects = power * relay + starter * motor
            fire = t - catch_time(spec)
            spark = np.clip(fire / 0.37, 0, 1)
            gate = _smooth(fire / 0.085)
            if not lab:
                # Return the faders to the normal driving mix before launch.
                firing += (1 - firing) * _smooth((t - START_TIME + 0.4) / 0.4)
        effects *= 1.15 if mic == "cockpit" else 0.85 if mic == "trackside" else 1
        # Below the engine filter's 600 rpm limit only the starter and
        # mechanical compression are audible. Never touch the physics car.
        proxy = SimpleNamespace(
            rpm=max(600, float(rpm[-1])),
            gear=source.gear,
            _shift_time=0,
            turbo_reading=getattr(source, "turbo_reading", None),
        )
        load = 0 if cue.off else 0.23 * (1 - _smooth((t[-1] - catch_time(spec)) / 0.65))
        layers = engine.render(proxy, load, n, hz, damage, pitch, spark=spark)
        return layers, effects, gate * firing
