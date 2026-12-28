"""Procedural precipitation, droplet impacts and water displaced by the field.

Only the microphone hears the shower. Tyres are separate moving sources.
Nothing in this module advances the race, its weather grid or its RNG.
"""

from functools import lru_cache
from math import cos, hypot, sin, sqrt, tau

import numpy as np

from .acoustics import listen
from .vehicle import Car
from .wheel_data import Condition

LAYERS = ("rain", "visor", "spray", "splash")
_DRY = Condition()
_WASH_RELEASE = 5.8
_WASH_RISE = 32.0


def _unit(x):
    return min(1.0, max(0.0, x))


def plume_at(car, sources):
    """Return the strongest rear spray fan at the driver's head and its side."""
    amount = side = 0.0
    for other, state in sources.items():
        if other is car or other.speed <= 1.5 or state.water <= 0.015:
            continue
        c, s = cos(other.heading), sin(other.heading)
        dx, dy = other.x - car.x, other.y - car.y
        gap = dx * c + dy * s - Car.REAR
        # Match the visual jets' lifetime and the bend of the preceding car's path.
        reach = 0.69 * 0.81 * other.speed
        if not 0 < gap < reach:
            continue
        alignment = _unit((cos(car.heading - other.heading) - 0.76) / 0.21)
        height = _unit(2 - abs(car.road_height - other.road_height) / 1.6)
        turn = 0.5 * gap**2 * other.yaw_rate / other.speed
        drift = (c * state.wind_y - s * state.wind_x) * gap / other.speed * 0.28
        offset = dy * c - dx * s + turn + drift
        fraction = offset / (1.45 + 0.18 * gap)
        if abs(fraction) >= 1 or not alignment or not height:
            continue
        travel = gap / reach
        density = state.water * _unit((other.speed - 1.5) / 23.5)
        density *= (1 - travel * travel * (3 - 2 * travel)) * (1 - fraction**2)
        density *= alignment * height
        if density > amount:
            amount, side = density, fraction
    return amount, side


@lru_cache(maxsize=8)
def _drops(hz, visor):
    """Impulse responses of drops on a curved visor or on metal and tarmac."""
    rng = np.random.default_rng(1968 if visor else 1967)
    t = np.arange(round(0.026 * hz), dtype=np.float32) / hz
    grains = []
    for i in range(16):
        size = (i + 1) / 16
        # Air trapped beneath the drop rings briefly at a rising pitch.
        pitch = (4170 if visor else 3680) / (0.85 + 1.63 * size)
        ring = np.sin(tau * pitch * t * (1 + 17 * t))
        body = (1240 if visor else 648) * rng.uniform(0.76, 1.3)
        tap = np.sin(tau * body * t) + 0.45 * np.sin(2.36 * tau * body * t)
        spray = rng.standard_normal(len(t), dtype=np.float32)
        grain = (0.73 * spray + 0.61 * ring) * np.exp(-(1400 - 880 * size) * t)
        grain += (0.63 if visor else 0.31) * tap * np.exp(-(620 - 355 * size) * t)
        # Some of the drops burst into a short spray of smaller droplets.
        after = t - 0.002 - 0.004 * size
        grain += 0.24 * size * spray * np.exp(-430 * np.abs(after))
        grains.append(grain * (0.34 + 0.78 * size))
    return tuple(grains)


class _Patter:
    def __init__(self, seed, visor):
        self.rng = np.random.default_rng(seed)
        self.visor = visor
        self.tail = None

    def render(self, n, hz, density, side):
        grains = _drops(hz, self.visor)
        width = len(grains[0])
        signal = np.zeros((2, n + width), dtype=np.float32)
        if self.tail is not None:
            signal[:, :width] = self.tail
        # Poisson arrivals keep light drizzle sparse even at high frame rates.
        count = self.rng.poisson(density * n / hz)
        if count:
            times = self.rng.integers(0, n, count)
            sizes = self.rng.integers(0, len(grains), count)
            pan = np.clip(self.rng.uniform(-0.92, 0.92, count) + side, -0.95, 0.95)
            strength = self.rng.uniform(0.46, 1.12, count)
            left, right = (
                (strength * (1 - pan)).astype("f"),
                (strength * (1 + pan)).astype("f"),
            )
            for at, i, l, r in zip(times, sizes, left, right, strict=True):
                signal[0, at : at + width] += l * grains[i]
                signal[1, at : at + width] += r * grains[i]
        self.tail = signal[:, n:].copy()
        return signal[:, :n]


@lru_cache(maxsize=16)
def _clock(n, hz):
    t = np.arange(n, dtype=np.float32) / hz
    return (
        (np.arange(n, dtype=np.float32) + 1) / n,
        np.exp(-_WASH_RELEASE * t),
        np.exp(-_WASH_RISE * t),
    )


class WetAudio:
    """Sum water pressure by ear before generating the diffuse stereo wash."""

    def __init__(self):
        self.sky = _Patter(7091, False)
        self.glass = _Patter(8129, True)
        self.rng = np.random.default_rng(5298)
        self.history = None
        self.last = None
        self.gains = None
        self.film = {}
        self.surge = np.zeros(2, dtype=np.float32)
        self.decay = np.zeros((2, 2), dtype=np.float32)

    def observe(self, car, sources, angle, listener):
        """Latch brief puddle entries even while SDL is playing a queued block."""
        mic = listener.mode if listener else "chase"
        wheels = {}
        jets = [0.0, 0.0]
        bow = [0.0, 0.0]
        for src, state in sources.items():
            patches = state.patches or (state.water,) * 4
            wheels[src] = patches, state.aquaplaning
            speed = hypot(src.vx, src.vy)
            if speed <= 1.5 or max(patches) <= 0.015:
                continue
            local = src is car and mic != "trackside"
            left, right, _ = listen(car, src, angle, listener)
            if max(left, right) < 0.008:
                continue
            previous, floating = self.film.get(src, wheels[src])
            motion = min(1.42, ((speed - 1.5) / 42) ** 0.83)
            flow = motion * (1.12 if state.wet else 0.91)
            # The outward jet is loudest behind the car. Water slapping the
            # floor is more pronounced at the driver's seat.
            flow *= (
                {"chase": 1.12, "cockpit": 0.78, "broadcast": 0.87}.get(mic, 0.89)
                if local
                else 0.82
            )
            spread = 0.65 if local else 0
            for i, depth in enumerate(patches):
                if depth <= 0.015:
                    continue
                depth = _unit(depth)
                jet = flow * depth**0.72 * (0.43 if i < 2 else 0.57)
                pool = _unit((depth - 0.57) / 0.43)
                rise = _unit((depth - previous[i] - 0.12) / 0.61) * _unit(
                    (depth - 0.22) / 0.32
                )
                if state.aquaplaning:
                    pool += 1.25
                    if not floating:
                        rise = max(rise, 0.86)
                slam = motion * (1.18 if local and mic == "cockpit" else 0.92)
                for ear, gain in enumerate((left, right)):
                    weight = gain * (1 if i % 2 == ear else 1 - spread)
                    jets[ear] += (jet * weight) ** 2
                    bow[ear] += (0.35 * pool * slam * weight) ** 2
                    self.surge[ear] = max(self.surge[ear], rise * slam * weight)
        self.film = wheels
        current = sources.get(car, _DRY)
        plume, side = (0.0, 0.0) if mic == "trackside" else plume_at(car, sources)
        if current.plume > plume and mic != "trackside":
            plume, side = current.plume, current.plume_side
        return tuple(sqrt(x) for x in (*jets, *bow)), plume, side

    def _bands(self, n, hz):
        """Continuous moving-average filters for rumble, wash and fine mist."""
        widths = [max(1, round(hz * s)) for s in (0.019, 0.0043, 0.00081, 0.00019)]
        pad = widths[0]
        if self.history is None:
            self.history = self.rng.standard_normal((4, pad), dtype=np.float32)
        white = self.rng.standard_normal((4, n), dtype=np.float32)
        x = np.concatenate((self.history, white), axis=1)
        self.history = x[:, -pad:].copy()
        total = x.cumsum(axis=1)

        def band(k):
            return (total[:, pad:] - total[:, pad - k : -k]) / sqrt(k)

        drift, low, mid, high = map(band, widths)
        return (
            drift,
            low - 0.45 * drift,
            mid - 0.44 * low,
            high - 0.48 * mid,
            white - 0.38 * high,
        )

    def mix(self, output, levels, hz, car, state, mic, rain, water):
        n = len(output)
        (left, right, bow_l, bow_r), plume, side = water
        rain = _unit(rain)
        inside = mic == "cockpit"
        speed = hypot(car.vx - state.wind_x, car.vy - state.wind_y)
        headwind = _unit(speed / 60)
        cross = (car.vy - state.wind_y) * cos(car.heading) - (
            car.vx - state.wind_x
        ) * sin(car.heading)
        # A fixed microphone doesn't turn with the selected car.
        slant = 0.0 if mic == "trackside" else max(-0.53, min(0.53, cross * 0.026))
        visor = rain * (0.12 + 0.88 * headwind) + plume * 0.78 if inside else 0.0
        air = (
            rain**0.7
            * {"cockpit": 0.78, "chase": 0.93, "broadcast": 1.0, "trackside": 1.1}[mic]
        )
        targets = (
            air,
            visor,
            left,
            right,
            bow_l,
            bow_r,
            plume * (1 - side),
            plume * (1 + side),
        )
        gains = tuple(levels[k] for k in LAYERS)
        if not (
            any(targets)
            or self.last is not None
            or self.decay.any()
            or self.surge.any()
        ):
            self.gains = gains
            return
        fade, slow, fast = _clock(n, hz)
        # Follow rain changes over audio time. Recent splashes ring out
        # independently of camera movement or the next wheel measurement.
        before = self.last if self.last is not None else (0.0,) * len(targets)
        ramps = (
            np.asarray(before, dtype="f")[:, None]
            + np.subtract(targets, before, dtype="f")[:, None] * fade
        )
        self.last = targets if any(targets) else None
        drift, low, mid, high, fine = self._bands(n, hz)
        sky = self.sky.render(n, hz, 990 * rain**1.17, slant * 0.6)
        sky *= 0.25 * (0.48 + 0.52 * ramps[0])
        sky += ramps[0] * (
            0.034 * low[:2] + 0.084 * mid[:2] + 0.10 * high[:2] + 0.077 * fine[:2]
        )
        glass = self.glass.render(n, hz, 660 * visor, slant + side * plume)
        if inside:
            glass *= 0.39 * (0.65 + 0.35 * ramps[1])
            glass += ramps[1] * (0.046 * mid[:2] + 0.061 * fine[:2])
        else:
            glass.fill(0)
        spray = (
            ramps[2:4]
            * (0.66 + 0.10 * drift[2:])
            * (0.19 * mid[2:] + 0.32 * high[2:] + 0.27 * fine[2:])
        )
        spray += (
            ramps[6:8]
            * (0.71 + 0.19 * drift[:2])
            * (0.11 * low[2:] + 0.15 * mid[2:] + 0.16 * fine[:2])
        )
        # The bow wave builds as the tyre enters, then fans out into a
        # trailing sheet. Adjacent cells can't build up unlimited pressure.
        self.decay += np.minimum(self.surge, 1.8 - self.decay[0])
        self.surge.fill(0)
        pulse = self.decay[0, :, None] * slow - self.decay[1, :, None] * fast
        self.decay[0] *= np.exp(-_WASH_RELEASE * n / hz)
        self.decay[1] *= np.exp(-_WASH_RISE * n / hz)
        self.decay[self.decay < 0.0001] = 0
        splash = ramps[4:6] * (0.102 * low[2:] + 0.082 * mid[:2] + 0.047 * drift[:2])
        splash += pulse * (
            0.17 * low[:2] + 0.28 * mid[2:] + 0.32 * high[:2] + 0.23 * fine[2:]
        )
        for i, stem in enumerate((sky, glass, spray, splash)):
            level = gains[i]
            if self.gains is not None and level != self.gains[i]:
                level = self.gains[i] + (level - self.gains[i]) * fade
            output += (stem * level).T
        self.gains = gains
