"""Open-wheel airflow, helmet turbulence and the DF-01's instrument panel.

All pressure is synthesised locally. Wing forces come from the fitted hardware.
Relative wind and wake estimates only drive sound, never the car's forces.
"""

from functools import lru_cache
from itertools import pairwise
from math import cos, hypot, sin, sqrt, tanh, tau

import numpy as np

# Body wind, exposed surfaces and turbulence at different microphone positions.
_MICS = {
    "cockpit": (1.0, 0.89, 1.0),
    "chase": (0.68, 1.0, 0.28),
    "broadcast": (0.42, 0.66, 0.13),
    "trackside": (0.22, 0.47, 0.07),
}


def _unit(x):
    return min(1.0, max(0.0, x))


def wake_strength(car, field):
    """Strongest wake at the listener, in the leading car's moving frame."""
    if car.speed < 8:
        return 0.0
    wake = 0.0
    for leader in field:
        if leader is car or leader.speed < 12:
            continue
        dx, dy = leader.x - car.x, leader.y - car.y
        c, s = cos(leader.heading), sin(leader.heading)
        gap = dx * c + dy * s
        if not 1 < gap < 62:
            continue
        # Ignore opposite traffic, crossing roads and cars on other decks.
        alignment = _unit((cos(car.heading - leader.heading) - 0.78) / 0.19)
        height = _unit(2 - abs(leader.road_height - car.road_height) / 1.6)
        side = abs(dy * c - dx * s) / (1.55 + 0.045 * gap)
        if side < 1 and alignment and height:
            strength = (1 - side * side) * _unit((62 - gap) / 56)
            strength *= _unit((leader.speed - 12) / 34) * alignment * height
            wake = max(wake, strength * (1.0 if leader.wing.rear else 0.87))
    return wake


@lru_cache(maxsize=16)
def _clock(n, hz):
    step = np.arange(n, dtype=np.float32)
    return step / hz, (step + 1) / n


@lru_cache(maxsize=8)
def _panel(hz, side):
    """A dash mounting, a sheet-metal panel and a smaller gauge bezel."""
    t, _ = _clock(round(0.11 * hz), hz)
    return (
        0.28 * np.sin(tau * (193 + 14 * side) * t) * np.exp(-86 * t)
        + 0.37 * np.sin(tau * (937 - 52 * side) * t) * np.exp(-238 * t)
        + 0.37 * np.sin(tau * (3127 + 127 * side) * t) * np.exp(-305 * t)
    )


class Airflow:
    """Keep independent turbulence and structural vibration for every car."""

    def __init__(self, seed):
        self.rng = np.random.default_rng(74000 + seed)
        # Muting the dash must leave the wind and wing excitation unchanged.
        self.fittings = np.random.default_rng(81000 + seed)
        self.phase = self.rng.uniform(0, tau, (5, 1)).astype(np.float32)
        self.history = self.last = None
        self.wheels = ()
        self.pending = []

    def _bands(self, frames, hz):
        # A common pressure field and two independent flows at the ears.
        # Adjacent running averages reject DC and separate eddies by size.
        # Carry enough white excitation to span the longest filter at a cut.
        widths = [
            max(1, round(hz * s)) for s in (0.038, 0.008, 0.0024, 0.00064, 0.00016)
        ]
        pad = widths[0]
        if self.history is None or self.history.shape[1] != pad:
            self.history = self.rng.standard_normal((3, pad), dtype=np.float32)
        noise = self.rng.standard_normal((frames, 3), dtype=np.float32).T
        x = np.concatenate((self.history, noise), axis=1)
        self.history[:] = x[:, -pad:]
        sums = x.cumsum(axis=1)

        def smooth(k):
            return (sums[:, pad:] - sums[:, pad - k : -k]) / sqrt(k)

        drift = smooth(pad)
        bands = []
        previous = drift
        for a, b in pairwise(widths):
            current = smooth(b)
            bands.append(current - sqrt(b / a) * previous)
            previous = current
        return drift, *bands

    def _targets(self, car, wheels, condition, wake, mic, levels, pitch):
        c, s = cos(car.heading), sin(car.heading)
        vx, vy = car.vx - condition.wind_x, car.vy - condition.wind_y
        forward = vx * c + vy * s
        side = vy * c - vx * s
        speed = min(110, hypot(forward, side))
        cross = tanh(side / (3.5 + 0.17 * speed))
        turbulence = _unit(0.72 * abs(cross) + 0.36 * abs(car.yaw_rate))
        wake = _unit(max(wake, condition.wake))
        # The velocity deficit directly behind a car softens the steady rush.
        # Unsteady pressure increases at the visor and cockpit rim instead.
        flow = (speed / 65) ** 1.65
        wind, aero, buffet = _MICS[mic]
        wind *= levels["wind"] * flow * (1 - 0.36 * wake)
        aero *= levels["aero"] * (1 - 0.21 * wake)
        buffet *= levels["buffeting"] * flow * (0.47 + 0.94 * turbulence + 1.48 * wake)

        wing = car.wing
        u = min(100, max(0, forward))
        front = wing.front_force(u) / 1100
        rear = wing.rear_force(u) / 1700
        drag = wing.drag(u) / 1300
        high = wing.stage in (1, 2)
        # Vortex shedding frequency scales with relative speed and the
        # inverse thickness of each strut / edge. High mounts stand clear
        # of the bodywork and have a more exposed, higher whistle.
        crank = min(250, max(0, car.rpm / 60))
        rough = max((0.75 * w.grass + abs(w.bump) * 15 for w in wheels), default=0)
        load = max((abs(w.lateral) for w in wheels), default=0)
        shake = _unit(abs(car.speed) / 15) * _unit(rough + 0.26 * load)
        return (
            speed * 6.7 * pitch,
            u * (11.2 + 0.67 * wing.front) * pitch,
            u * ((21.1 if high else 14.4) + 0.49 * wing.rear) * pitch,
            (9 + 0.36 * speed + 11 * wake) * pitch,
            crank * pitch,
            wind,
            cross,
            aero * flow,
            aero * front,
            aero * rear * (1.23 if high else 0.91),
            aero * drag,
            buffet,
            levels["cockpit"] if mic == "cockpit" else 0.0,
            shake,
            _unit(crank / 175),
            _unit(speed / 80),
        )

    def _knocks(self, wheels, frames, hz, speed):
        """A short irregular cluster as a bump unloads and reseats the dash."""
        if self.wheels and wheels:
            for side in (0, 1):
                edge = 0
                for i in (side, side + 2):
                    w, old = wheels[i], self.wheels[i]
                    edge = max(
                        edge, abs(w.bump - old.bump), 0.5 * (w.strike - old.strike)
                    )
                hit = _unit((edge - 0.005) * 26) * _unit(abs(speed) / 22)
                if hit:
                    ring = _panel(hz, side)
                    t, _ = _clock(round(0.026 * hz), hz)
                    # A loose mounting skitters against the panel before
                    # settling. Each rebound is shorter and less energetic.
                    for delay, level in ((0.001, 0.50), (0.008, -0.32), (0.022, 0.21)):
                        start = round(hz * delay * self.fittings.uniform(0.65, 1.37))
                        tap = ring.copy()
                        noise = self.fittings.standard_normal(len(t), dtype=np.float32)
                        width = max(
                            1, round(hz * self.fittings.uniform(0.00010, 0.00028))
                        )
                        scuff = np.convolve(
                            noise, np.ones(width) / sqrt(width), mode="same"
                        )
                        tap[: len(t)] += (0.45 * scuff + 0.32 * noise) * np.exp(
                            -163 * t
                        )
                        self.pending.append((side, start, tap * (level * hit)))
        if not self.pending:
            return 0.0
        out = np.zeros((2, frames), dtype=np.float32)
        carry = []
        for side, start, wave in self.pending:
            length = min(max(0, frames - start), len(wave))
            if length:
                out[side, start : start + length] += wave[:length]
                out[1 - side, start : start + length] += 0.44 * wave[:length]
            if length < len(wave):
                carry.append((side, max(0, start - frames), wave[length:]))
        self.pending = carry
        return out

    def render(
        self, car, wheels, condition, wake, mic, levels, pitch, frames, hz, stereo
    ):
        """Return two continuous pressure traces before distance and panning."""
        target = np.asarray(
            self._targets(car, wheels, condition, wake, mic, levels, pitch),
            dtype=np.float32,
        )[:, None]
        if self.last is None:
            self.last = target
        _, fade = _clock(frames, hz)
        controls = self.last + (target - self.last) * fade
        self.last = target
        phase = np.cumsum(controls[:5], axis=1) * (tau / hz) + self.phase
        self.phase = phase[:, -1:] % tau
        strut, nose, tail, flutter, crank = phase
        wind, cross, body, front, rear, drag, buffet, cockpit, shake, rev, fast = (
            controls[5:]
        )
        drift, lows, mids, edge, hiss = self._bands(frames, hz)

        # A broad, correlated bow wave below the two windward/leeward ears.
        # At speed finer eddies add high-frequency detail to the rush.
        balance = np.stack((1 - 0.46 * cross, 1 + 0.46 * cross))
        gust = np.clip(1 + 0.15 * drift[0], 0.42, 1.6)
        rush = 0.067 * lows + 0.069 * mids + (0.034 + 0.032 * fast) * edge
        rush += (0.012 + 0.030 * fast) * hiss
        mix = wind * gust * balance * (0.67 * rush[0] + 0.73 * rush[1:])

        # Even the bare 1967 car has exposed suspension and open wheels.
        # Noise-driven amplitude and phase broaden the shedding tones.
        stream = body * (
            0.031
            * np.sin(strut + 0.78 * drift[1] + 0.31 * lows[1])
            * (0.69 + 0.36 * lows[0])
            + 0.019 * edge[0]
        )
        if front[0] or front[-1] or rear[0] or rear[-1]:
            stream += front * (
                0.046
                * np.sin(nose + 0.77 * drift[0] + 0.48 * mids[2])
                * (0.88 + 0.38 * lows[1])
                + 0.024 * hiss[1]
            )
            stream += rear * (
                0.041
                * np.sin(tail + 0.86 * drift[2] + 0.52 * lows[0])
                * (0.81 + 0.39 * mids[2])
                + 0.027 * edge[2]
            )
            stream += drag * (0.036 * mids[0] + 0.022 * hiss[0])
        mix += stream * (0.73 + 0.27 * balance)

        # Slow, irregular pressure pulses over the screen and helmet. Keep
        # most energy above sub-bass so buffeting carries on small speakers.
        beats = np.maximum(0, np.sin(flutter + 0.86 * drift[1:]))
        flap = 0.11 * lows[1:] + 0.066 * lows[0] + 0.049 * mids[1:]
        mix += balance * buffet * (0.48 + beats * beats) * flap

        if cockpit[0] or cockpit[-1]:
            # Engine orders excite the scuttle and instrument mounts. The
            # fittings chatter at the peaks of their travel on a rough road.
            force = np.sin(3 * crank + 0.34 * lows[0]) + 0.61 * np.sin(crank)
            buzz = np.maximum(0, force + (0.30 + 0.43 * shake) * mids[0] - 0.56)
            # The panel responds most strongly as the third crank order
            # sweeps through its structural resonance near 320 Hz.
            resonance = 1 / (1 + ((3 * controls[4] - 320) / 70) ** 2)
            dash = rev * (0.020 + 0.023 * resonance) * force
            dash += rev * (0.014 * lows[0] + 0.012 * mids[0])
            dash += buzz * (0.055 * rev + 0.085 * shake) * (hiss[0] + 0.71 * edge[0])
            dash += shake * (0.056 * mids[0] + 0.044 * lows[0])
            mix += cockpit * (dash + self._knocks(wheels, frames, hz, car.speed))
        else:
            self.pending.clear()
        self.wheels = wheels
        if not stereo:
            mono = (mix[0] + mix[1]) * 0.5
            return mono, mono
        return mix
