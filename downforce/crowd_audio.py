"""Stereo spectator reactions, applause and open-air circuit ambience.

The slow crowd reading belongs to the race. Voice pitch, reaction time,
reflections and the wind in the canvas all run on the device's sample clock.
"""

from functools import lru_cache
from math import exp, sin, sqrt, tau
from types import SimpleNamespace

import numpy as np

from .engine_audio import Engine

LAYERS = ("crowd", "cheers", "claps", "trackside")


def _unit(x):
    return min(1.0, max(0.0, x))


@lru_cache(maxsize=24)
def _clock(n, hz):
    t = np.arange(n, dtype="f")
    return t / hz, (t + 1) / n


def _noise(rng, n, hz, width):
    k = max(1, round(width * hz))
    x = rng.standard_normal(n + k, dtype="f")
    s = x.cumsum()
    return (s[k:] - s[:-k]) / sqrt(k), x[k:]


# Many overlapping, independently pitched voices converge on broad vowel
# resonances. Interpolate the resonances from low conversation to open shouts.
@lru_cache(maxsize=8)
def _bands(hz):
    half = round(hz * 0.08)
    f = np.fft.rfftfreq(2 * half, 1 / hz).astype("f")

    def formant(centre, spread):
        return 1 / (1 + ((f - centre) / spread) ** 2)

    low = (
        0.53 * formant(152, 47)
        + formant(341, 99)
        + 0.66 * formant(545, 144)
        + 0.35 * formant(1050, 208)
        + 0.26 * formant(1730, 405)
        + 0.12 * formant(2510, 480)
    )
    high = (
        0.41 * formant(302, 84)
        + 0.86 * formant(553, 115)
        + formant(821, 169)
        + 0.67 * formant(1210, 241)
        + 0.33 * formant(1960, 390)
        + 0.21 * formant(3010, 519)
    )
    window = np.sin(np.arange(2 * half, dtype="f") * (np.pi / (2 * half)))
    # Unit RMS after the real inverse transform. Overlapping halves have
    # complementary power so the sound never pulses at the grain frequency.
    for band in (low, high):
        band *= np.minimum(1, f / 116)
        band *= half / np.linalg.norm(band)
    return low, high, window


class _Terrace:
    def __init__(self):
        self.tail = None
        self.left = 0

    def render(self, rng, n, hz):
        low, high, window = _bands(hz)
        half = len(window) // 2
        out = np.empty((4, n), dtype="f")
        offset = 0
        while offset < n:
            if not self.left:
                # Two independent ears each for speech and for the roar.
                z = rng.standard_normal((4, half + 1, 2), dtype="f").view("complex64")[
                    ..., 0
                ]
                z[:2] *= low
                z[2:] *= high
                grain = np.fft.irfft(z, axis=1) * window
                self.head = grain[:, :half]
                if self.tail is not None:
                    self.head += self.tail
                self.tail = grain[:, half:]
                self.left = half
            count = min(self.left, n - offset)
            start = half - self.left
            out[:, offset : offset + count] = self.head[:, start : start + count]
            self.left -= count
            offset += count
        return out


def _call(rng, hz, shout):
    """A nearby voice. Flutter, a pitch scoop and a changing vowel, no words."""
    duration = rng.uniform(0.34, 0.83) if shout else rng.uniform(0.19, 0.48)
    # Only the bottom few kHz carry the vocal resonances.
    t = np.arange(round(10000 * duration), dtype="f") / 10000
    u = t / duration
    f0 = rng.uniform(195, 428) if shout else rng.uniform(99, 258)
    arc = np.sin(np.pi * u ** rng.uniform(0.5, 1.3))
    flutter, air = _noise(rng, len(t), 10000, 0.012)
    bend = rng.uniform(0.28, 0.53) if shout else rng.uniform(-0.18, 0.19)
    fall = rng.uniform(0.03, 0.28) if shout else rng.uniform(-0.19, 0.23)
    freq = f0 * (1 + bend * arc - fall * u + 0.031 * flutter)
    phase = np.cumsum(freq) * (tau / 10000)
    throat = rng.uniform(0.82, 1.22)
    vowel = throat * (
        (485 + 247 * arc) if shout else (501 + 178 * np.sin(rng.uniform(9, 36) * t))
    )
    y = (0.076 if shout else 0.16) * air
    for harmonic in range(1, 8):
        f = harmonic * freq
        weight = (
            0.85 / (1 + ((f - vowel) / 185) ** 2)
            + 0.38 / (1 + ((f - 1180 * throat) / 245) ** 2)
            + 0.12 / (1 + ((f - 2490 * throat) / 375) ** 2)
        )
        y += weight * np.sin(harmonic * phase + rng.uniform(-3, 3))
    env = np.minimum(1, 12 * u) * np.minimum(1, 4 * (1 - u))
    if not shout:
        env *= 0.63 + 0.32 * np.sin(rng.uniform(14, 36) * t + rng.uniform(0, tau))
    y *= env * (0.91 + 0.08 * flutter)
    return np.interp(np.arange(round(hz * duration)) / hz, t, y).astype("f")


def _whistle(rng, hz, bird=False):
    duration = rng.uniform(0.105, 0.18) if bird else rng.uniform(0.27, 0.54)
    t = np.arange(round(hz * duration), dtype="f") / hz
    u = t / duration
    breath, _ = _noise(rng, len(t), hz, 0.00044)
    if bird:
        f = rng.uniform(2150, 3260) * (0.72 + 0.4 * np.sin(np.pi * u))
    else:
        f = rng.uniform(1510, 2140) * (
            0.94 + 0.13 * np.sin(np.pi * u) + 0.018 * np.sin(78 * t)
        )
    phase = np.cumsum(f * (1 + 0.009 * breath)) * (tau / hz)
    return np.sin(np.pi * u) * (
        np.sin(phase) + 0.12 * np.sin(2 * phase) + 0.12 * breath
    )


def _clap(rng, hz):
    # Individual palm contacts flank a short, hollow resonance.
    t, _ = _clock(round(0.09 * hz), hz)
    palm, fine = _noise(rng, len(t), hz, rng.uniform(0.00014, 0.00031))
    # Remove slow membrane motion. The bright slap comes from air squeezed
    # between the hands and the fingertips contacting a moment later.
    palm -= np.roll(palm, round(hz * 0.00023))
    env = np.exp(-rng.uniform(54, 93) * t)
    for _ in range(2):
        env += rng.uniform(0.41, 0.83) * np.exp(
            -440 * abs(t - rng.uniform(0.001, 0.014))
        )
    return (
        (0.47 * palm + 0.33 * fine + 0.24 * np.sin(tau * rng.uniform(950, 1580) * t))
        * env
        * np.minimum(1, 900 * t)
    )


# Peak cheering and applause, attack and release in seconds. A collision
# draws a short collective gasp, never the applause that greets a pass.
_REACTIONS = {
    "start": (0.96, 0.57, 0.32, 1.08),
    "pass": (0.85, 0.72, 0.27, 0.78),
    "flyby": (0.42, 0.18, 0.41, 0.53),
    "finish": (1.0, 1.0, 0.31, 1.59),
    "applause": (0.17, 1.0, 0.21, 1.12),
    "crash": (0.63, 0.0, 0.14, 0.34),
}


class CrowdAudio:
    """The sound of one circuit at the current microphone."""

    def __init__(self):
        self.last = None
        self.pending = {}
        self.reactions = {}
        self.rng = np.random.default_rng(196708)
        self.terrace = _Terrace()
        self.elapsed = 0.0
        self.tails = []
        self.gains = None
        self.echo = None
        self.bird = 0.58
        self.flag = 0.22
        self.talk = 0.12
        self.shout = 0.0
        self.hands = [0.06, 0.18, 0.04, 0.22, 0.13]
        self.demo_engine = None

    def observe(self, state):
        if state.event in _REACTIONS and (
            self.last is None
            or (state.event, state.key) != (self.last.event, self.last.key)
        ):
            self.pending[state.event] = state.pan
        self.last = state

    def _add(self, layer, data, pan, gain, delay, hz):
        pan = max(-0.95, min(0.95, pan))
        self.tails.append(
            (layer, data, gain * sqrt(1 - pan), gain * sqrt(1 + pan), round(hz * delay))
        )

    def _reaction(self, dt, hz):
        rng = self.rng
        for event, pan in self.pending.items():
            if event == "crash":
                self.reactions.clear()
            self.reactions[event] = self.elapsed
            if event in ("start", "finish", "pass"):
                self._add(
                    1,
                    _whistle(rng, hz),
                    pan + rng.uniform(-0.7, 0.7),
                    0.165,
                    rng.uniform(0.25, 0.69),
                    hz,
                )
            if event == "finish":
                self._add(1, _whistle(rng, hz), -0.64, 0.16, 0.94, hz)
        self.pending.clear()
        cheer = applause = rush = 0.0
        for event, start in tuple(self.reactions.items()):
            voice, hands, rise, fall = _REACTIONS[event]
            age = self.elapsed + dt / 2 - start
            if age > rise + 5 * fall:
                del self.reactions[event]
                continue
            swell = _unit(age / rise) * exp(-max(0, age - rise) / fall)
            cheer = max(cheer, voice * swell)
            applause = max(applause, hands * swell)
            if event == "flyby":
                rush = exp(-7 * abs(age - 0.26))
        return cheer, applause, rush

    def _people(self, hz, dt, cheer, applause):
        rng = self.rng
        # Independent conversations and shouted replies at the near rail.
        while self.talk < self.elapsed + dt:
            self._add(
                0,
                _call(rng, hz, False),
                rng.uniform(-0.89, 0.89),
                rng.uniform(0.18, 0.49),
                max(0, self.talk - self.elapsed),
                hz,
            )
            self.talk += rng.uniform(0.08, 0.54)
        if cheer > 0.2 and "crash" not in self.reactions:
            self.shout = max(self.shout, self.elapsed)
            while self.shout < self.elapsed + dt:
                self._add(
                    1,
                    _call(rng, hz, True),
                    rng.uniform(-0.91, 0.91),
                    rng.uniform(0.39, 0.87),
                    self.shout - self.elapsed,
                    hz,
                )
                self.shout += rng.uniform(0.079, 0.23) / max(0.42, cheer)
        # Five close spectators clap at their own speeds and positions.
        for i, following in enumerate(self.hands):
            if applause < 0.058 + i * 0.065:
                continue
            while following < dt:
                self._add(
                    2,
                    _clap(rng, hz),
                    -0.85 + i * 0.42,
                    rng.uniform(0.41, 0.92),
                    following,
                    hz,
                )
                following += (0.31 - 0.021 * i) * rng.uniform(0.83, 1.17)
            self.hands[i] = following - dt

    def _applause(self, stereo, hz, applause):
        # Hundreds more hands in the distant rows. Combine their impacts
        # into a dense rustle with a new pattern of sharp peaks each block.
        if applause < 0.012:
            return
        n = stereo.shape[1]
        for ear in stereo:
            mid, high = _noise(self.rng, n, hz, 0.00021)
            mid -= np.roll(mid, round(hz * 0.00033))
            hits = self.rng.poisson(0.33, size=round(1000 * n / hz) + 12)
            tails = np.convolve(hits, np.exp(-0.31 * np.arange(12)), "valid")
            level = np.interp(np.arange(n) * (1000 / hz), np.arange(len(tails)), tails)
            ear += (0.117 * mid + 0.088 * high) * level * min(1, 2.5 * applause)

    def _outside(self, n, hz, wind, rain, rush, distant):
        rng = self.rng
        dt = n / hz
        air = np.empty((2, n), dtype="f")
        gust = wind * (0.84 + 0.16 * sin(self.elapsed * 2.31))
        for ear in range(2):
            leaves, fine = _noise(rng, n, hz, 0.0035)
            awning, _ = _noise(rng, n, hz, 0.00048)
            air[ear] = (0.33 + 0.81 * gust + 2.1 * rush) * leaves
            air[ear] += (0.14 + 0.21 * gust + 1.18 * rain + 1.44 * rush) * awning
            air[ear] += (0.035 + 0.44 * rain) * fine
            if rain > 0:
                # Scattered rain impacts on the canvas above the back rows.
                drops = rng.random(n, dtype="f") < 360 * rain / hz
                air[ear] += 4.9 * drops * fine
        if self.bird < self.elapsed + dt:
            if rain < 0.16 and self.last.excitement < 0.13:
                pan = rng.uniform(-0.85, 0.85)
                for i in range(2):
                    # A distant pack is audible before the local crowd reacts.
                    level = 0.12 if distant else 0.48
                    self._add(3, _whistle(rng, hz, bird=True), pan, level, 0.23 * i, hz)
            self.bird = self.elapsed + rng.uniform(3.4, 8.6)
        if self.flag < self.elapsed + dt:
            # Wind catches a loose canvas panel. Several folds pull taut in succession.
            for i in range(rng.integers(2, 6)):
                t, _ = _clock(round(hz * 0.16), hz)
                cloth, snap = _noise(rng, len(t), hz, rng.uniform(0.0014, 0.0037))
                flap = (cloth + 0.41 * snap) * np.exp(-32 * t) * np.minimum(1, 165 * t)
                self._add(
                    3,
                    flap,
                    -0.61,
                    (0.26 + gust + rush) * rng.uniform(0.85, 2.7),
                    i * rng.uniform(0.042, 0.128),
                    hz,
                )
            self.flag = self.elapsed + rng.uniform(0.84, 2.25) / (0.5 + gust)
        return air

    def _play(self, layers, n):
        keep = []
        for layer, y, left, right, delay in self.tails:
            if delay >= n:
                keep.append((layer, y, left, right, delay - n))
                continue
            count = min(n - delay, len(y))
            layers[layer, 0, delay : delay + count] += y[:count] * left
            layers[layer, 1, delay : delay + count] += y[:count] * right
            if count < len(y):
                keep.append((layer, y[count:], left, right, 0))
        self.tails = keep

    def _flyby(self, n, hz):
        """In the isolated lab there is no race car to pass the microphone."""
        age = self.elapsed - self.reactions["flyby"]
        if not self.demo_engine or age == 0:
            self.demo_engine = Engine(628)
        t, _ = _clock(n, hz)
        x = 66 * (age + t - 0.24)
        pan = x / np.sqrt(9**2 + x * x)
        car = SimpleNamespace(gear=4, rpm=8730, _shift_time=0)
        a, b, _, _ = self.demo_engine.render(
            car, 0.94, n, hz, pitch=343 / (343 + 66 * float(pan[-1]))
        )
        gain = np.minimum(1, 15 * (age + t)) * np.clip((1.3 - age - t) * 4, 0, 1)
        engine = 11 * (a + b) * gain / (1 + (x / 16) ** 2)
        return engine * np.array((1 - pan, 1 + pan))

    def mix(self, output, levels, hz, mic="chase", pits=False, bench=False, *, distant=False):
        s = self.last
        if s is None:
            return
        n = len(output)
        dt = n / hz
        _, fade = _clock(n, hz)
        cheer, applause, rush = self._reaction(dt, hz)
        excitement = _unit(s.excitement)
        power = _unit(cheer + (1 - cheer) * excitement * 0.48)
        self._people(hz, dt, power, applause)
        layers = np.zeros((4, 2, n), dtype="f")
        layers[:2] = self.terrace.render(self.rng, n, hz).reshape(2, 2, n)
        self._applause(layers[2], hz, applause)
        layers[3] = self._outside(n, hz, s.wind, s.rain, rush, distant)
        if bench and self.elapsed - self.reactions.get("flyby", -2) < 1.3:
            layers[3] += self._flyby(n, hz)
        self._play(layers, n)
        # The listener moves between exposed grass banks and the covered
        # section. The wind stays in the landscape as the stand passes by.
        audience = (
            sqrt(_unit(s.occupancy)) * _unit(s.crowd) * (1 - 0.28 * _unit(s.rain))
        )
        pan = max(-0.93, min(0.93, s.pan))
        nearby = np.array([sqrt(1 - pan), sqrt(1 + pan)], dtype="f")
        gains = np.empty((4, 2), dtype="f")
        gains[0] = nearby * audience * (0.076 + 0.021 * excitement) * levels["crowd"]
        gains[1] = nearby * audience * power * 0.238 * levels["cheers"]
        gains[2] = nearby * audience * (0.016 + 0.224 * applause) * levels["claps"]
        gains[3] = 0.037 * levels["trackside"]
        gains[:3] *= 0.90  # Spectators only, leaving trackside ambience unchanged.
        gains *= (
            0.39
            if pits
            else {"cockpit": 0.37, "broadcast": 0.84, "trackside": 1.13}.get(mic, 1.0)
        )
        if self.gains is None:
            self.gains = gains
        mix = (
            layers * (self.gains[..., None] + (gains - self.gains)[..., None] * fade)
        ).sum(axis=0)
        self.gains = gains
        # Concrete terrace, opposite wall and the roof over the back rows.
        size = round(hz * 0.17)
        if self.echo is None:
            self.echo = np.zeros((2, size), dtype="f")
        history = np.concatenate((self.echo, mix), axis=1)
        self.echo = history[:, -size:].copy()
        for seconds, amount in (
            (0.029, 0.24),
            (0.071, 0.18),
            (0.111, 0.12),
            (0.159, 0.08),
        ):
            start = size - round(seconds * hz)
            mix += amount * audience * history[::-1, start : start + n]
        output += mix.T
        self.elapsed += dt
