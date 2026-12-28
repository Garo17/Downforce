"""Procedural contact pressure, tearing metal, sliding friction and fragments.

The simulation reports strikes at 120 Hz. The mixer owns its own clock so
a rebound can ring out after separation, a puncture or even a retirement.
"""

from functools import lru_cache
from math import sqrt, tau

import numpy as np

LAYERS = ("impact", "crumple", "scrape", "debris")


def _unit(x):
    return min(1.0, max(0.0, x))


def _bands(rng, frames, hz):
    """Three scales of fresh excitation for a short mechanical stroke."""
    width = max(2, round(hz * 0.0041))
    noise = rng.standard_normal(frames + width, dtype=np.float32)
    total = noise.cumsum()

    def band(n):
        return (total[width:] - total[width - n : -n]) / sqrt(n)

    low = band(width)
    mid = band(max(1, round(hz * 0.00046)))
    return low, mid - 0.33 * low, noise[width:] - 0.26 * mid


@lru_cache(maxsize=96)
def _chip(hz, size):
    """Bending and torsional modes of a fragment. Larger pieces ring lower."""
    t = np.arange(round(hz * 0.047), dtype=np.float32) / hz
    fundamental = 3100 * 0.848**size
    return (
        0.56 * np.sin(tau * fundamental * t) * np.exp(-(224 - 9 * size) * t)
        + 0.37 * np.sin(tau * 1.73 * fundamental * t) * np.exp(-275 * t)
        + 0.24 * np.sin(tau * 2.41 * fundamental * t) * np.exp(-411 * t)
    )


def _blow(rng, hit, hz, pitch, inside, masked):
    """The first sharp contact and the slower recoil through the chassis."""
    wall = hit.kind == "wall"
    bend = _unit(hit.speed / 25)
    shock = 0 if masked else _unit((hit.speed - 6) / 25)
    t = np.arange(round(hz * (0.21 + 0.46 * shock)), dtype=np.float32) / hz
    bass, mid, grit = _bands(rng, len(t), hz)
    # A shorter nose rings higher than the engine and gearbox at the rear.
    p = pitch * {"front": 1.12, "side": 1.0, "rear": 0.83}[hit.end]
    p *= rng.uniform(0.94, 1.06)
    knock = (88 if wall else 109) * p
    body = (
        0.97 * np.sin(tau * (knock * t + 0.79 * (1 - np.exp(-86 * t))))
        + 0.50 * np.sin(tau * 1.86 * knock * t)
        + 0.62 * bass
    ) * np.exp(-(31 - 13 * bend) * t)
    if shock:
        # The chassis kicks back after peak compression. Low modes decay
        # more slowly than the initial strike, especially along a steel rail.
        tail = np.maximum(t - 0.045, 0)
        body += (
            shock
            * (1 - np.exp(-75 * tail))
            * np.exp(-8.8 * tail)
            * (
                0.79 * bass
                + 0.59 * np.sin(tau * (53 * tail + 0.32 * (1 - np.exp(-67 * tail))) * p)
                + 0.25 * np.sin(tau * 131 * p * tail + 0.45 * bass)
            )
        )
    # The rail flexes and rings. Tyres and uprights deaden car-to-car hits.
    ring = (368 if wall else 263) * p
    shell = (
        0.48 * np.sin(tau * ring * t) * np.exp(-(32 if wall else 69) * t)
        + 0.31 * np.sin(2.37 * tau * ring * t) * np.exp(-76 * t)
        + 0.38 * mid * np.exp(-42 * t)
    )
    edge = (1.14 * mid + 0.75 * grit) * np.exp(-185 * t)
    edge += 0.6 * grit * np.exp(-210 * abs(t - 0.011))
    if wall and not masked:
        shell += (
            bend
            * np.exp(-14 * t)
            * (
                0.29 * np.sin(tau * ring * 0.72 * t + 0.36 * bass)
                + 0.19 * np.sin(tau * ring * 1.92 * t + 0.3 * mid)
            )
        )
    strength = min(1.26, 0.14 * hit.speed**0.76)
    return strength * (
        (1.21 if inside else 0.9) * body + shell + (0.73 if inside else 1) * edge
    )


def _folds(rng, hit, hz, pitch, masked):
    """Successive buckles, rips and releases in sheet metal and mountings."""
    crush = _unit((hit.speed - 4.0) / 23)
    length = 0.17 if masked else 0.17 + 0.47 * crush
    y = np.zeros(round(hz * length), dtype=np.float32)
    bass, mid, grit = _bands(rng, len(y), hz)
    t = np.arange(round(0.078 * hz), dtype=np.float32) / hz
    count = 4 if masked else 4 + round(15 * crush)
    for _ in range(count):
        # Front-loaded arrival times leave isolated snaps as the load falls.
        offset = rng.random() ** 1.68
        start = round((0.005 + offset * (length - 0.087)) * hz)
        part = slice(start, start + len(t))
        f = rng.uniform(280, 1620) * pitch
        snap = np.sin(tau * f * t + 0.63 * bass[part]) * np.exp(-68 * t)
        tear = 0.45 * bass[part] + 0.73 * mid[part] + 0.40 * grit[part]
        strain = rng.uniform(0.32, 0.83) * (1 - 0.7 * offset)
        y[part] += strain * (0.73 * snap + tear * np.exp(-rng.uniform(38, 135) * t))
    # A panel sings briefly under load between the individual fractures.
    u = np.arange(len(y), dtype=np.float32) / len(y)
    pull = np.sin(tau * pitch * length * (570 * u - 116 * u**2) + 0.82 * bass)
    y += 0.32 * crush * (pull + 0.66 * mid) * np.sin(np.pi * u) * (1 - u)
    return y * (0.92 * sqrt(crush))


def _grind(rng, hit, hz, pitch, frames, joint, first):
    """Overlapping strokes let a glancing hit trail off or sustain a grind."""
    motion = _unit(hit.slide / 38)
    wall = hit.kind == "wall"
    t = np.arange(frames + round(0.105 * hz), dtype=np.float32) / hz
    bass, mid, grit = _bands(rng, len(t), hz)
    # The rail snags repeatedly. Rubber rubbing against bodywork is duller.
    phase = tau * pitch * (19 + 2.4 * hit.slide) * t
    catch = np.maximum(0, np.sin(phase + 0.72 * bass))
    tone = (895 if wall else 435) + motion * (510 if wall else 290)
    rasp = np.sin(tau * pitch * tone * t + 0.65 * bass + 0.39 * mid)
    texture = 0.46 * bass + 0.61 * mid + (0.34 if wall else 0.16) * grit + 0.54 * rasp
    if wall:
        # Wheel and bodywork run over successive panel joints. The rhythm
        # follows distance along the barrier rather than audio block size.
        seam = np.maximum(0, np.cos(tau * (joint + hit.slide * t / 2.4))) ** 8
        texture += seam * (1.04 * bass + 0.73 * mid + 0.51 * rasp)
    envelope = np.minimum(1, 330 * t) * np.exp(-34 * np.maximum(0, t - frames / hz))
    wave = texture * (0.48 + catch) * envelope * (0.215 * sqrt(motion))
    if first and not wall and hit.end == "side":
        # Exposed tyres grab, flex and slip against one another. The pitch
        # falls quickly as the rubber lets go.
        flex = tau * pitch * ((332 + 158 * motion) * t + 14 * (1 - np.exp(-24 * t)))
        squeak = np.sin(flex + 0.67 * bass) + 0.4 * np.sin(2.04 * flex + 0.4 * mid)
        wave += (
            (0.25 + 0.2 * motion)
            * squeak
            * np.sin(np.pi * np.minimum(1, t / 0.122)) ** 2
        )
    return wave


class Crashes:
    """Schedule one-shot events and mix their four independently adjustable layers."""

    def __init__(self):
        self.rng = np.random.default_rng(67129)
        self.waiting = {}
        self.recent = {}
        self.pending = []
        self.time = 0.0
        self.gains = None

    def submit(self, source, strikes, position, mic, stereo):
        """Latch the strongest reading per surface until SDL has a free slot."""
        left, right, pitch = position
        if max(left, right) < 0.008:
            return
        for hit in strikes:
            key = source, hit.kind
            previous = self.waiting.get(key)
            if previous and previous[0].speed > hit.speed:
                continue
            local = mic != "trackside"
            side = {"left": -1, "right": 1, "centre": 0}[hit.side]
            pan = side * (0.53 if mic == "cockpit" else 0.32) if stereo else 0
            # Both vehicles transmit the same collision through their own
            # frames. Leave the distant one quieter than the local shock.
            gain = 0.66 if not local and hit.kind == "car" else 1.0
            self.waiting[key] = hit, left * gain, right * gain, pitch, pan, mic

    def _schedule(self, layer, wave, left, right, pan, delay=0):
        self.pending.append((layer, delay, wave, left * (1 - pan), right * (1 + pan)))

    def _scatter(self, hit, hz, left, right, pan, inside, masked):
        """Ballistic hops and skitter, or a tyre throwing debris at the floor."""
        pickup = hit.kind == "debris"
        power = _unit(hit.speed / (58 if pickup else 28))
        rng = self.rng
        count = 5 if masked else 6 + round((8 if pickup else 17) * power)
        t = np.arange(round(0.015 * hz), dtype=np.float32) / hz
        if pickup:
            # A brief crunch at the contact patch, then fragments strike
            # the underside. Tyre deflation is handled by the road mixer.
            u = np.arange(round(0.18 * hz), dtype=np.float32) / hz
            low, mid, fine = _bands(rng, len(u), hz)
            crunch = (0.89 * low + 0.85 * mid + 0.54 * fine) * np.exp(-35 * u)
            self._schedule(3, crunch * (0.38 + 0.47 * power), left, right, pan)
        for i in range(count):
            size = int(rng.integers(0, 14))
            tap = _chip(hz, size)
            # The road and panel add a short aperiodic tick to each mode.
            chip = tap.copy()
            chip[: len(t)] += rng.standard_normal(len(t), dtype=np.float32) * np.exp(
                -405 * t
            )
            loud = (0.19 + 0.43 * power) * rng.uniform(0.45, 1.13)
            if pickup:
                # The front tyre flicks pieces up. The next cluster arrives
                # as they reach the rear axle, one wheelbase downstream.
                delay = (0 if i % 2 else 2.45 / max(4, hit.speed)) + rng.uniform(
                    0, 0.042
                )
                loud *= 1.32 if inside else 1.09
            else:
                delay = rng.uniform(0.03, 0.19) + rng.random() ** 2 * (
                    0.23 + 0.34 * power
                )
                loud *= 0.83
            interval = rng.uniform(0.062, 0.31) * (0.82 + 0.79 * power)
            bounce = rng.uniform(0.49, 0.74)
            spread = rng.uniform(-0.65, 0.65)
            for _ in range(5):
                side = min(0.88, max(-0.88, pan + spread * delay)) if inside else pan
                self._schedule(
                    3, chip, left * loud, right * loud, side, round(delay * hz)
                )
                delay += interval
                interval *= bounce
                loud *= bounce
                if interval < 0.020 or loud < 0.032:
                    break

    def _trigger(self, hz, frames):
        # At a pileup, overlapping tails mask quieter sources. Keep the
        # strongest full-length hit and each car's own attack and position.
        def strength(key):
            hit, left, right, *_ = self.waiting[key]
            return max(left, right) * min(25, hit.speed)

        lead = max(self.waiting, key=strength) if len(self.waiting) > 2 else None
        for key, (hit, left, right, pitch, pan, mic) in self.waiting.items():
            inside = mic == "cockpit"
            pickup = hit.kind == "debris"
            masked = lead is not None and lead != key and mic == "trackside"
            previous = self.recent.get(key)
            # Adjacent 120 Hz contacts describe a single shove. Allow a
            # stronger second collision immediately, or a rebound after a gap.
            if pickup or previous is None or hit.speed > previous[1] * 1.6 + 1.0:
                if not pickup and hit.speed > 0.4:
                    wave = _blow(self.rng, hit, hz, pitch, inside, masked)
                    self._schedule(0, wave, left, right, pan)
                    if hit.speed > 4.0:
                        wave = _folds(self.rng, hit, hz, pitch, masked)
                        self._schedule(1, wave, left, right, pan)
                if pickup or hit.speed >= 8:
                    self._scatter(hit, hz, left, right, pan, inside, masked)
            joint = previous[2] if previous else 0.0
            if not pickup and hit.slide > 1.5:
                wave = _grind(self.rng, hit, hz, pitch, frames, joint, previous is None)
                self._schedule(2, wave, left, right, pan)
                joint = (joint + frames * hit.slide / (2.4 * hz)) % 1
            self.recent[key] = (
                self.time,
                max(hit.speed, previous[1] if previous else 0),
                joint,
            )
        self.waiting.clear()

    def mix(self, output, levels, hz):
        frames = len(output)
        if self.waiting:
            self._trigger(hz, frames)
        self.time += frames / hz
        if self.recent:
            self.recent = {
                k: v for k, v in self.recent.items() if self.time - v[0] < 0.12
            }
        gains = tuple(levels[k] for k in LAYERS)
        if not self.pending:
            self.gains = gains
            return
        # Delay and carry individual strokes, so fragment timing survives
        # both the live mixer's variable block size and a camera change.
        layers = np.zeros((4, 2, frames), dtype=np.float32)
        carry = []
        for layer, start, samples, left, right in self.pending:
            if start >= frames:
                carry.append((layer, start - frames, samples, left, right))
                continue
            count = min(len(samples), frames - start)
            selection = slice(start, start + count)
            layers[layer, 0, selection] += samples[:count] * left
            layers[layer, 1, selection] += samples[:count] * right
            if count < len(samples):
                carry.append((layer, 0, samples[count:], left, right))
        self.pending = carry
        gain = (
            gains
            if self.gains is None or self.gains == gains
            else np.linspace(self.gains, gains, frames).T
        )
        for stem, level in zip(layers, gain, strict=True):
            output += (stem * level).T
        self.gains = gains
