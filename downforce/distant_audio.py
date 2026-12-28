"""Shared exhaust sound for the full field at spectator microphones."""

from functools import lru_cache
from math import cos, hypot, sin, sqrt
from typing import NamedTuple

import numpy as np

from .acoustics import _SOUND_SPEED
from .engine_audio import _FILL, HOT_GAS
from .engine_specs import rpm_for

# Separate pressure limits keep a cluster at the rail from cutting the
# background roar across the circuit.
_FIELD_LIMIT = 1.10
_PASS_LIMIT = 1.35
_AMBIENT_GAIN = 0.675

# Charge, primary length and collector length for each successive firing.
# Rate-only sources have alternating banks without a tuned exhaust.
_Pipes = tuple[tuple[float, float, float], ...]
_OPEN: _Pipes = ((1.0, 0.0, 0.0), (0.51, 0.0, 0.0))


@lru_cache(maxsize=32)
def _pipes(spec) -> _Pipes:
    """Route the firing order once per installation, shared by teammates."""
    strokes = []
    for cylinder in spec.order:
        i = cylinder - 1
        bank = spec.banks[i]
        gain = 0.51 if bank % 2 else 1.0
        strokes.append((gain * float(_FILL[i]), spec.headers[i], spec.collectors[bank]))
    return tuple(strokes)


class DistantCar(NamedTuple):
    """Just enough telemetry to carry an exhaust note across the circuit."""

    identity: int
    x: float
    y: float
    vx: float
    vy: float
    firing: float
    gas: float
    pass_by: float = 0.0
    pipes: _Pipes = _OPEN

    @classmethod
    def sample(cls, car, gas, spec, *, pass_by=0.0):
        # LiveAudio uses the original object's identity for a close reading.
        # Keep the same phase as a car enters or leaves that short list.
        key = getattr(car, "identity", id(car))
        firing = spec.firing_hz(rpm_for(spec, car.rpm))
        return cls(key, car.x, car.y, car.vx, car.vy, firing, gas, pass_by, _pipes(spec))


@lru_cache(maxsize=8)
def _pressure(hz, far):
    """A softened pressure front and its rarefaction. No DC at steady RPM."""
    t = np.arange(-round(0.004 * hz), round(0.004 * hz) + 1) / hz
    # Keep the short, sharp exhaust front as a car clears the rail. The
    # broader pulse across the infield still loses those upper harmonics.
    width = 0.00038 if far else 0.00011
    front = np.exp(-0.5 * (t / width) ** 2)
    back = np.exp(-0.5 * (t / 0.00098) ** 2)
    wave = front - back * (front.sum() / back.sum())
    return wave * sqrt(hz / (850 * np.dot(wave, wave)))


class DistantEngines:
    """Share two stereo air paths between all distant cars, even on a 26-car grid."""

    def __init__(self):
        self.rng = np.random.default_rng(1989)
        self.previous = {}
        self.tail = None

    def _targets(self, field, listener, car, angle, stand):
        rail = listener.station is not None
        x, y = listener.station[:2] if rail else (car.x, car.y)
        if rail and listener.bearing is not None:
            angle = listener.bearing
        ca, sa = cos(angle), sin(angle)
        sources = []
        power = pass_power = 0.0
        for s in field:
            dx, dy = s.x - x, s.y - y
            d = hypot(dx, dy)
            # The detailed microphones fall away by 140 m at the rail and
            # 80 m on the car. Bring the diffuse sound in under that fade.
            blend = (d - 65) / 65 if rail else (d - 38) / 40
            if d >= 1800 or (blend <= 0 and not s.pass_by):
                continue
            speed = hypot(s.vx, s.vy)
            if speed < 2:
                continue
            radius = max(2.0, d)
            radial = (dx * s.vx + dy * s.vy) / radius
            observer = 0 if rail else (dx * car.vx + dy * car.vy) / radius
            pitch = (_SOUND_SPEED + observer) / max(1.0, _SOUND_SPEED + radial)
            pitch = min(1.45, max(0.68, pitch))
            blend = min(1.0, max(0.0, blend))
            pan = (0.90 - 0.20 * blend) * (dx * ca - dy * sa) / radius
            level = (0.40 + 0.60 * s.gas) * min(1.0, speed / 22)
            # A car without a detailed voice keeps its own panned, pitched
            # firing pulses right through the pass. Its pipes face rearward.
            close = s.pass_by * (1 - blend) * level
            if rail:
                close *= (1.35 + 0.42 * radial / speed) / hypot(1, d / 16)
            else:
                close *= 0.80 / (1 + (d / 14) ** 2)
            pass_power += close * close
            level *= blend * (1 - (d / 1800) ** 2) ** 2 / hypot(1, d / 185)
            level *= 0.456 + 0.192 * stand
            power += level * level
            sources.append((s, pitch, level, close, pan, min(1.0, d / 760)))
        # Regulate the expected power, not the waveform. A distant group can
        # rise above the crowd without flattening exhaust pulses as it arrives.
        # _pulses interpolates these gains across the block with the car motion.
        # Trim only the diffuse field after regulation so the same change
        # reaches both a spread-out field and a tightly grouped pack.
        gain = _AMBIENT_GAIN * (1 + (power / _FIELD_LIMIT**2) ** 2) ** -0.25
        pass_gain = (1 + (pass_power / _PASS_LIMIT**2) ** 2) ** -0.25
        targets = {}
        for source, pitch, level, close, pan, shade in sources:
            amplitude = hypot(level * gain, close * pass_gain)
            left, right = amplitude * sqrt(1 - pan), amplitude * sqrt(1 + pan)
            motion = (source.firing * pitch, left, right, shade, pitch)
            targets[source.identity] = motion, source.pipes
        return targets

    def _pulses(self, n, hz, targets):
        """Track crank phase per car, then place all strokes in one batch."""
        current = {}
        groups, strokes = [], []
        # Preserve insertion order, including cars fading out of the field.
        for key in self.previous | targets:
            if key in self.previous:
                phase, before, pipes = self.previous[key]
            else:
                (rate, _, _, shade, pitch), pipes = targets[key]
                phase = self.rng.uniform(0, len(pipes))
                before = (rate, 0.0, 0.0, shade, pitch)
            if key in targets:
                after, pipes = targets[key]
            else:
                after = (before[0], 0.0, 0.0, *before[3:])
            turns = n * (before[0] + after[0]) / (2 * hz)
            end = phase + turns
            if key in targets:
                current[key] = (end % len(pipes), after, pipes)
            count = int(end) - int(phase)
            if count:
                groups.append((phase, count, len(strokes), len(pipes), *before, *after))
                strokes.extend(pipes)
        self.previous = current
        if not groups:
            return np.zeros((2, 2, n + 1))

        # Number each car's consecutive firings from its own crank position.
        groups = np.asarray(groups)
        counts = groups[:, 1].astype(int)
        start = counts.cumsum() - counts
        rows = np.repeat(groups, counts, axis=0).T
        phase, _, start_slot, cylinders = rows[:4]
        old, left, right, dark, doppler = rows[4:9]
        rate, a, b, shade, pitch = rows[9:]
        beats = np.arange(len(phase)) - np.repeat(start, counts) + phase.astype(int) + 1
        # Solve the linear RPM sweep for the fractional arrival sample.
        cycles = (beats - phase) * hz / n
        u = 2 * cycles / (old + np.sqrt(old**2 + 2 * (rate - old) * cycles))
        # Follow a complete four-stroke cycle. Each pulse reaches its own
        # collector, then returns from the open end and the primary. Compress
        # these delays by the same Doppler ratio as the firing intervals.
        slot = (start_slot + (beats - 1) % cylinders).astype(int)
        fill, primary, collector = np.asarray(strokes)[slot].T
        scale = hz / (HOT_GAS * (doppler + u * (pitch - doppler)))
        direct = u * n + primary * scale
        reflected = direct + 2 * collector * scale
        when = np.stack((direct, reflected, reflected + 2 * primary * scale))
        i = when.astype(int)
        part = when - i
        charge = fill + self.rng.uniform(-0.50, 0.50, len(u))
        # Opposite-polarity returns emphasise the length of both sections.
        # Normalise their combined energy before the field pressure limit.
        bounce = np.where(collector > 0, 0.48, 0.0)
        charge /= np.sqrt(1 + 2 * bounce**2)
        charge = np.stack((charge, -charge * bounce, charge * bounce))
        depth = dark + u * (shade - dark)
        # Sum coincident arrivals in one pass per path, sharing the two
        # neighbouring samples according to the fractional arrival time.
        i = i.ravel()
        size = max(n, i.max() + 1)
        bursts = np.empty((2, 2, size + 1))
        for ear, gain, target in ((0, left, a), (1, right, b)):
            pulse = charge * (gain + u * (target - gain))
            for path, amount in ((0, 1 - depth), (1, depth)):
                wave = bursts[path, ear]
                pressure = pulse * amount
                wave[:] = np.bincount(i, (pressure * (1 - part)).ravel(), minlength=size + 1)
                wave[1:] += np.bincount(i, (pressure * part).ravel(), minlength=size)
        return bursts

    def mix(self, mix, hz, field, listener, car, angle, stand, exhaust):
        n = len(mix)
        targets = self._targets(field, listener, car, angle, stand)
        if not targets and not self.previous and self.tail is None:
            return
        bursts = self._pulses(n, hz, targets)
        # Convolve only the summed impulses. The broader front carries less
        # treble across the infield, while both feed the actual wall returns.
        width = len(_pressure(hz, False))
        # The last pipe returns can arrive in the next block, even after
        # their source leaves the field.
        length = bursts.shape[-1] + width - 1
        pending = len(self.tail) if self.tail is not None else 0
        waves = np.zeros((max(length, pending), 2))
        if pending:
            waves[:pending] = self.tail
        for path in (0, 1):
            response = _pressure(hz, bool(path))
            for ear in (0, 1):
                waves[:length, ear] += np.convolve(bursts[path, ear], response)
        mix += waves[:n] * exhaust
        self.tail = waves[n:].copy() if waves[n:].any() else None
