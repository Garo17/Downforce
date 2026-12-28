"""Moving sound paths and stereo reflections for one listener."""

from math import hypot

import numpy as np

from .acoustics import _SOUND_SPEED

LAYERS = ("direct", "walls", "structures", "echoes")


class Travel:
    """A moving delay line supplies both time of flight and Doppler shift."""

    def __init__(self, hz):
        self.history = np.zeros(round(0.45 * hz))
        self.recorded = 0
        self.fade_samples = round(0.135 * hz)
        self.delay = None
        self.rate = 1.0
        self.outgoing = None
        self.shadow = 0.0
        self.muffle = np.zeros(32)

    def relocate(self, crossfade=False):
        """Finish the wave already travelling to the previous rail mic."""
        self.outgoing = None
        if crossfade and self.delay is not None:
            # Read only sound already emitted, at the outgoing Doppler rate.
            # The next station gets a separate delay, never a pitch glide
            # across the distance between the two microphones.
            n = min(self.fade_samples, int((self.delay - 1) / self.rate))
            if n > 1:
                read = len(self.history) - self.delay + self.rate * np.arange(n)
                i = read.astype(int)
                old = self.history[i] + (self.history[i + 1] - self.history[i]) * (read - i)
                self.outgoing = old, np.linspace(0, 1, n)
        self.delay = None

    def remember(self, source):
        """Keep the current car's emitted sound ready for a cut to the rail."""
        # An attached mic plays immediately. The next fixed mic can then
        # pick up sound already in flight instead of waiting for a cold line.
        self.relocate()
        self.shadow = 0.0
        self.muffle.fill(0)
        n = min(len(source), len(self.history))
        self.history[:-n] = self.history[n:]
        self.history[-n:] = source[-n:]
        self.recorded += n

    def missing_fraction(self, frames):
        """Fraction of this block still waiting for the first wave to arrive."""
        if self.delay is None:
            return 0.0
        return min(1.0, max(0.0, 1 + (self.delay - self.recorded) / (frames * self.rate)))

    def fade_out(self, mix, pan, hz):
        """Let a departing car's last pressure waves reach the same mic."""
        if not self.delay:
            return
        # Continue reading at the outgoing Doppler rate. Stop before the
        # read head reaches the end of the sound already in flight.
        n = min(len(mix), round(0.012 * hz), int((self.delay - 1) / self.rate))
        if n > 1:
            metres = (self.delay + n * (1 - self.rate)) * _SOUND_SPEED / hz
            wave = self.render(np.zeros(n), metres, self.shadow, hz)
            wave *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, n))
            mix[:n] += wave[:, None] * pan

    def render(self, source, metres, obstruction, hz):
        n = len(source)
        samples = np.concatenate((self.history, source))
        start = len(self.history)
        self.history[:] = samples[-start:]
        self.recorded += n
        target = min(start - 1, metres * hz / _SOUND_SPEED)
        if self.delay is None:
            self.delay = target
        # Bound pitch excursions when telemetry skips a frame. Changing
        # delay already transposes the wave, so the source runs at unity.
        end = self.delay + max(-0.45 * n, min(0.32 * n, target - self.delay))
        read = start + np.arange(n) - np.linspace(self.delay, end, n, endpoint=False)
        i = np.minimum(read.astype(int), len(samples) - 2)
        wave = samples[i] + (samples[i + 1] - samples[i]) * (read - i)
        self.rate = 1 - (end - self.delay) / n
        self.delay = end
        if self.outgoing is not None:
            old, fade = self.outgoing
            k = min(len(old), n)
            wave[:k] = old[:k] + fade[:k] * (wave[:k] - old[:k])
            self.outgoing = (old[k:], fade[k:]) if k < len(old) else None
        if obstruction or self.shadow:
            buffer = np.concatenate((self.muffle, wave))
            self.muffle[:] = buffer[-32:]
            low = np.cumsum(buffer)
            blend = np.linspace(self.shadow, obstruction, n)
            wave += blend * ((low[32:] - low[:-32]) * (0.39 / 32) - wave)
        elif n >= 32:
            self.muffle[:] = wave[-32:]
        self.shadow = obstruction
        return wave


def distance(car, source, listener, elevations=None):
    if listener.station is not None:
        x, y, dz = listener.station
    else:
        x, y, dz = car.x, car.y, 0.0
    if listener.station is not None and listener.world_z is not None:
        # Match the ordinary rail's source height above the local road.
        road_z = elevations.get(source, source.road_height) if elevations else source.road_height
        dz = listener.world_z - (road_z + 0.54)
    elif elevations:
        dz += elevations.get(car, car.road_height) - elevations.get(source, source.road_height)
    else:
        dz += car.road_height - source.road_height
    return hypot(x - source.x, y - source.y, dz)


def paths(space):
    """Return delay in seconds, pressure, pan and mixer layer for each path."""
    first = 0.50
    for surface, layer in (
        (space.left, "walls"),
        (space.right, "walls"),
        (space.stand, "structures"),
        (space.building, "structures"),
        (space.roof, "structures"),
        (space.hill, "echoes"),
    ):
        delay = 2 * surface.distance / _SOUND_SPEED
        if surface.level:
            first = min(first, delay)
        yield delay, surface.level, surface.pan, layer

    # Successive bounces between walls, and a scattered, progressively
    # darker tail. Leave open ground almost dry. A roof sustains the field.
    pair = (space.left.level * space.right.level) ** 0.5
    width = space.left.distance + space.right.distance
    roof = space.roof.level
    span = (width if pair else 2 * space.roof.distance) / _SOUND_SPEED
    for i, pan in enumerate((0.62, -0.74, 0.47, -0.38)):
        delay = (2 + i) * span
        gain = (pair + roof) * 0.31 * 0.69**i if delay < 0.54 else 0
        yield delay, gain, pan, "echoes"
    scatter = min(
        1, pair + roof + space.stand.level + space.building.level + space.hill.level
    )
    for i, delay in enumerate(
        (0.081, 0.107, 0.139, 0.176, 0.209, 0.257, 0.316, 0.387, 0.464)
    ):
        gain = 0.14 * scatter * (0.68 + 0.22 * scatter) ** i
        # Scattered sound cannot arrive before the nearest reflector.
        yield first + delay * (1 - first / 0.52), gain, (-1) ** i * 0.82, "echoes"


class Reflections:
    """One shared reflection field, independent of the number of cars."""

    def __init__(self, hz):
        self.hz = hz
        self.history = np.zeros(round(hz * 0.55))
        self.previous = {}
        self.direct = self.excitation = None

    def mix(self, mix, space, levels, mic):
        n = len(mix)
        fade = np.linspace(0, 1, n)
        fresh = self.direct is None
        if fresh:
            self.direct, self.excitation = levels["direct"], space.excitation
        mix *= (self.excitation + fade * (space.excitation - self.excitation))[:, None]
        self.excitation = space.excitation
        signal = np.concatenate((self.history, mix.mean(axis=1)))
        base = len(self.history)
        self.history[:] = signal[-base:]
        mix *= (self.direct + fade * (levels["direct"] - self.direct))[:, None]
        self.direct = levels["direct"]
        # Causal running averages preserve sample continuity across blocks.
        total = np.cumsum(signal)
        soft = (total[5:] - total[:-5]) / 5
        dark = (total[17:] - total[:-17]) / 17
        strength = {"cockpit": 0.46, "trackside": 1.0}.get(mic, 0.82)
        current = {}
        for index, (seconds, gain, pan, layer) in enumerate(paths(space)):
            gain *= strength * levels[layer]
            if not gain and index not in self.previous:
                continue
            delay = min(base - 18, max(1, round(seconds * self.hz)))
            gains = gain * (1 - 0.64 * pan), gain * (1 + 0.64 * pan)
            if gain:
                current[index] = delay, gains
            prior, old = self.previous.get(index, (delay, gains if fresh else (0, 0)))
            signal = dark if layer == "echoes" else soft
            # Crossfade taps instead of bending pitch every time a ray
            # lands on a different wall pixel or the nearest stand changes.
            a = len(signal) - n - prior
            b = len(signal) - n - delay
            for ear in range(2):
                if prior == delay and gains[ear] == old[ear]:
                    mix[:, ear] += signal[b : b + n] * gains[ear]
                else:
                    before = signal[a : a + n] * old[ear]
                    mix[:, ear] += before + fade * (
                        signal[b : b + n] * gains[ear] - before
                    )
        self.previous = current
