"""A deflating contact patch and the final separation of its tread."""

from dataclasses import dataclass
from math import sqrt, tau

import numpy as np

LAYERS = ("air loss", "carcass", "rim", "blowout")
CORNERS = ("FL", "FR", "RL", "RR")


def air_left(run, slow=False):
    """Estimated remaining air, using distance on the flat as the wear clock."""
    return max(0.0, 1 - run / (0.48 if slow else 0.075)) ** 2


@dataclass(frozen=True, slots=True)
class Blowout:
    corner: int
    speed: float
    left: float
    right: float
    pitch: float


def rupture(rng, corner, speed, pitch, rate):
    """Casing tears, the wheel drops and strips of tread strike the body."""
    t = np.arange(round(rate * 1.06)) * pitch / rate
    front = corner < 2
    mass = 0.88 if front else 1.10
    f = 132 if front else 91
    roll = min(1, abs(speed) / 45)
    noise = rng.standard_normal(len(t))
    rip = 0.77 * noise + 0.38 * np.sin(tau * 1460 * t + 0.5 * noise)
    wave = rip * np.exp(-82 * t)
    wave += (
        0.85 * np.sin(tau * (f * t + 0.79 * (1 - np.exp(-120 * t)))) * np.exp(-33 * t)
    )
    # Short discharges of trapped air between the plies.
    wave += 0.25 * noise * (1 - np.exp(-86 * t)) * np.exp(-6 * t)
    period = (1.92 if front else 2.16) / max(10, abs(speed))
    for k in range(6):
        start = 0.024 + period * (k + 0.064 * k**2) * rng.uniform(0.97, 1.03)
        u = np.maximum(0, t - start)
        slap = np.sin(tau * 1.36 * f * u) + 0.54 * noise * (u > 0)
        wave += roll * (0.76**k) * slap * np.exp(-92 * u)
    grate = noise + 0.55 * np.sin(tau * 2160 * t + noise)
    wave += roll * 0.21 * grate * (1 - np.exp(-23 * t)) * np.exp(-4.7 * t)
    wave *= mass * np.minimum(1, (t[-1] - t) / 0.04)
    return wave


class FlatTyre:
    """One damaged tyre follows the road mixer's continuous wheel angle."""

    def __init__(self, seed, corner, fresh):
        self.rng = np.random.default_rng(seed + 11021 + corner)
        self.corner = corner
        self.fresh = fresh
        self.age = 0.0
        self.previous = None
        self.tail = None

    def render(self, w, condition, levels, mic, pitch, rate, hub, mid, fine, noise):
        n = len(hub)
        run = condition.flat_run
        slow = condition.tyre_test == "slow"
        # A wheel-only input (the original chassis stand) has no lap counter.
        # Its pressure decays over the first few tenths of a second.
        t = np.arange(n) * pitch / rate
        age = self.age + t
        self.age += n * pitch / rate
        if run is None:
            run = min(0.45, 0.45 * self.age) if self.fresh else 0.45
        front = self.corner < 2
        if run >= 1 and condition.tyre_test:
            if self.tail is None:
                self.tail = rupture(self.rng, self.corner, w.speed, pitch, rate)
            out = np.zeros(n)
            length = min(n, len(self.tail))
            out[:length] = self.tail[:length] * levels.get("blowout", 1)
            self.tail = self.tail[length:]
            return out

        speed = abs(w.speed)
        rolling = min(1, speed / 5)
        load = min(1.5, sqrt(max(0, w.load) / 1500))
        stress = load * (1 + 0.21 * min(1, abs(w.lateral)))
        air = air_left(run, slow)
        sag = 1 - air
        inside = mic == "cockpit"
        rim = max(0, (run - 0.49) / 0.51)
        target = (
            levels.get("air loss", 1) * (0.66 if inside else 1),
            levels.get("carcass", 1) * rolling * stress * sag * (1.13 if inside else 1),
            levels.get("rim", 1) * rolling * stress * rim * (0.25 if w.grass else 1),
            air,
        )
        hiss, flex, metal, pressure = np.linspace(self.previous or target, target, n).T
        self.previous = target
        # A small hole whistles as it rotates past the listener. A sudden
        # cut has a sharp attack and a shorter pressure release.
        jet = noise - 0.48 * fine
        flutter = 0.81 + 0.19 * np.cos(hub)
        if not self.fresh:
            release = 0.0
        elif slow:
            release = 0.23 * pressure * flutter * (1 - np.exp(-18 * age))
        else:
            release = 0.74 * np.exp(-77 * age) + 0.16 * np.exp(-5.8 * age)
            release += 0.12 * pressure * flutter * np.exp(-0.56 * age)
        out = hiss * jet * release

        # A collapsing sidewall folds once a turn. As the cords fray,
        # a shorter, ragged slap follows the main contact.
        beat = np.maximum(0, np.cos(hub)) ** 10
        echo = np.maximum(0, np.cos(hub - 1.25)) ** 19
        thump = np.sin(hub * (7 if front else 5)) + 0.51 * mid
        out += flex * ((0.37 + 0.19 * run) * beat * thump + 0.31 * run * echo * fine)
        out += flex * (0.026 + 0.061 * run) * mid
        # Rim contact moves from intermittent strikes to a sustained grind.
        contact = np.maximum(0, np.cos(hub + 0.28) + rim * 0.66) ** 2
        ring = np.sin(tau * (2250 if front else 1710) * age + 0.4 * fine)
        out += metal * contact * (0.086 * ring + 0.11 * fine + 0.061 * noise)
        if not self.fresh:
            out *= np.minimum(1, age / 0.008)
        return out
