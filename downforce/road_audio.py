"""Four wheel contact microphones. All dimensions are SI except angular phase.

The car solves for forces, not four wheel angular velocities. Rotation during
a slide and suspension travel are acoustic estimates only. Nothing here
writes to a car, changes grip or advances the simulation's random stream.
"""

from functools import lru_cache
from math import hypot, sqrt, tau

import numpy as np

from .tyre_audio import FlatTyre

# Tyre radius, disc mode, carcass mode. Slight mistuning keeps opposing
# wheels from sounding like one perfectly phase-locked oscillator.
_RADII = (0.306, 0.306, 0.344, 0.344)
_DISC = (2350, 2430, 1840, 1900)
_RUBBER = (914, 948, 758, 786)
# Relative disc frequency, ringing and pad noise. Acoustic tuning only.
_MATERIAL = {
    "Iron": (0.85, 0.88, 1.08),
    "Steel": (1.12, 1.23, 0.92),
    "Carbon": (1.31, 0.52, 1.36),
}


def _unit(value):
    return min(1.0, max(0.0, value))


def _brake_modes(condition, corner, speed, pressure):
    """Return disc frequency and four amplitudes for this rotating corner."""
    mode = _DISC[corner] * (0.93 + 0.12 * _unit(speed / 40) - pressure * 0.055)
    fault = _unit((condition.brakes - 0.26) * 2)
    rotors = condition.rotors
    if rotors is None:
        # The original test stand only supplies a car-wide fault.
        rub = pressure * (1 - 0.7 * fault)
        return mode - _DISC[corner] * 0.06 * fault, rub, rub, pressure * fault, 0.0

    pitch, ring, grain = _MATERIAL[rotors.material]
    heat = _unit((rotors.temperature[corner] - 20) / 1000)
    rim = _unit((rotors.rim[corner] - 20) / 240)
    disc = _unit(rotors.disc_wear[corner])
    pad = _unit(rotors.pad_wear[corner])
    crack = _unit(rotors.crack[corner])
    fade = _unit(rotors.fade[corner])
    # Hot, thin discs ring lower. As the brake fades, the clear note
    # gives way to pad hiss. Worn friction faces leave a coarser scrape.
    mode *= pitch * (1 - 0.10 * heat - 0.13 * disc - 0.025 * rim)
    rub = pressure * grain * (1 + 0.24 * heat + 0.36 * fade)
    ring *= pressure * (1 - 0.78 * fade) * (1 + 0.42 * heat + 0.28 * pad)
    grind = pressure * _unit(fault + 0.72 * pad**2 + 0.48 * disc**2)
    return mode, rub, ring, grind, pressure * crack


@lru_cache(maxsize=12)
def _clock(count, rate):
    step = np.arange(count, dtype=np.float32)
    return step / rate, (step + 1) / count


@lru_cache(maxsize=24)
def _mount(rate, index):
    """Compression excites the frame and a smaller, higher mount resonance."""
    t, _ = _clock(round(rate * 0.20), rate)
    return (
        np.sin(tau * (64 + 3 * index) * t) * np.exp(-29 * t)
        + 0.65 * np.sin(tau * (145 + 11 * index) * t) * np.exp(-49 * t)
        + 0.27 * np.sin(tau * (610 + 31 * index) * t) * np.exp(-71 * t)
    )


class _Corner:
    def __init__(self, index):
        self.index = index
        self.last = None
        self.spot = 0.0
        self.lock_time = 0.0
        self.stroke = 0.0
        self.sag = 0.0
        self.set_id = None
        self.cooldown = 0.0

    def sample(self, w, condition, dt, pitch, cockpit):
        """Translate one physics sample into sound targets and one-shot events."""
        i = self.index
        speed = abs(w.speed)
        load = min(1.65, sqrt(max(w.load, 0) / 1500))
        rolling = _unit(speed / 4)
        road = rolling * min(1.3, (speed / 37) ** 0.72)
        wear = _unit(condition.wear)
        film = _unit(condition.water)
        float_loss = 0.25 if condition.aquaplaning else 1.0
        rubber = float_loss * (1 - 0.65 * film) * (0.065 if w.grass else 1.0)
        demand = -w.longitudinal if w.speed < 0 else w.longitudinal
        lock = _unit((-demand - 0.98) * 4.5) if w.brake > 0.02 else 0.0
        spin = _unit((demand - 1) * 2) if i >= 2 else 0.0
        slip = hypot(w.lateral, min(0.9, abs(w.longitudinal)))
        scrub = max(_unit((slip - 0.52) * 1.75), spin)
        squeal = max(_unit((abs(w.lateral) - 0.84) * 1.85), lock, spin)
        rotation = (speed * (1 - lock) + 14 * spin) / (tau * _RADII[i])
        motion = max(rolling, spin)
        if self.set_id != condition.set_id:
            self.spot = self.lock_time = 0.0
            self.set_id = condition.set_id
        if condition.spots:
            # Read the fitted set even when clean. Only solo and test rigs
            # infer a flat spot from the duration of a lock at the microphone.
            self.spot = _unit(condition.spots[i])
            self.lock_time = 0.0
        elif lock > 0.7 and speed > 10 and not w.grass:
            self.lock_time += dt
            if self.lock_time > 0.23:
                self.spot = min(1.0, self.spot + rubber * lock * dt * 1.7)
        else:
            self.lock_time = 0
        pressure = _unit(w.brake * 1.4) * rolling * (1 - lock)
        mode, rub, ring, grind, crack = _brake_modes(condition, i, speed, pressure)
        fault = _unit(((condition.front if i < 2 else condition.rear) - 0.25) * 2)
        old = self.last or w
        self.last = w
        # Approximate spring deflection and lag behind the contact patch.
        # Total edge travel also catches ridges crossed between audio blocks.
        edge = max(abs(w.bump - old.bump), (w.strike - old.strike) * 0.5)
        sag = w.load / (62000 if i < 2 else 73000)
        compression = sag - (self.sag or sag)
        self.sag = sag
        self.stroke = self.stroke * 0.58 + compression
        travel = _unit(abs(self.stroke) * 115)
        step = _unit(edge * 19) + 0.5 * (w.grass != old.grass)
        hit = _unit(step * min(1.3, speed / 20) + max(0, travel - 0.55) * 0.48)
        knock = (hit + fault * (0.37 * travel + 0.75 * hit)) * rolling
        # One obstacle can occupy several consecutive contact samples.
        self.cooldown -= dt
        if self.cooldown > 0 or knock < 0.06:
            knock = 0
        else:
            self.cooldown = 0.10
        bottom = _unit((w.bump + max(0, sag - 0.03) - 0.073) * 55) * _unit(speed / 25)
        rough = _unit(0.85 * w.grass + w.bump * 10 + 0.42 * fault)
        event = (knock, float(bottom > 0 and old.bump <= 0.073))
        tread = (
            0.56
            + 0.16 * load
            + 0.27 * _unit(speed / 45)
            + 0.16 * lock
            + 0.16 * spin
            + 0.18 * squeal
            + 0.09 * wear
        )
        if cockpit:
            # Through the chassis the lower resonance stays fairly steady
            # as the contact patch lets go, even when the wheel locks.
            tread = 0.65 + 0.21 * tread
        return (
            rotation * pitch,
            _RUBBER[i] * tread * pitch,
            mode * pitch,
            road * load * (1 + 0.42 * wear) * float_loss,
            road * w.grass,
            road * condition.wet,
            road * film * (1 + 0.5 * condition.aquaplaning),
            motion * scrub * rubber * load,
            motion * squeal * rubber * load,
            rub,
            ring,
            grind,
            crack,
            rolling * 0.40 * self.spot * (1 - lock) if not w.flat else 0,
            rolling * travel,
            road * rough,
            road * fault,
            bottom,
        ), event


class Chassis:
    """Continuous friction, rotating tyre and resonant chassis state for one car."""

    def __init__(self, seed):
        self.rng = np.random.default_rng(51000 + seed)
        self.seed = seed
        self.flats = {}
        self.corners = [_Corner(i) for i in range(4)]
        self.phase = self.rng.uniform(0, tau, (3, 4, 1)).astype(np.float32)
        self.last = None
        self.cockpit = None
        self.history = None
        self.pending = []
        self.gains = None
        self.end = None

    def _noise(self, n, rate):
        # FIR averages at three scales, normalised for constant noise power.
        # Preserve previous pressure across blocks, including at a rate change.
        high, middle, low = (
            max(1, round(rate * width)) for width in (0.00019, 0.0014, 0.0056)
        )
        noise = self.rng.standard_normal((4, n), dtype=np.float32)
        if self.history is None or self.history.shape[1] != low:
            self.history = np.zeros((4, low), dtype=np.float32)
        signal = np.concatenate((self.history, noise), axis=1)
        self.history[:] = signal[:, -low:]
        prefix = signal.cumsum(axis=1)

        def band(width):
            return (prefix[:, low:] - prefix[:, low - width : -width]) / sqrt(width)

        bass = band(low)
        mid = band(middle)
        return bass, mid - 0.42 * bass, band(high) - 0.34 * mid, noise

    def _impacts(self, rate, events, grass, tyres, suspension):
        """Generate short strokes, scheduling the rebound across mixer blocks."""
        n = tyres.shape[1]
        for i, (knock, bottom) in enumerate(events):
            if knock:
                onset = round(rate * self.rng.uniform(0.0004, 0.005))
                ring = _mount(rate, i) * (0.49 * knock)
                self.pending.append((1, i, onset, ring))
                self.pending.append((1, i, onset + round(rate * 0.062), ring * -0.34))
            if grass[i] > 0.02:
                count = self.rng.poisson(grass[i] * n / rate * 17)
                for _ in range(count):
                    u, _ = _clock(round(rate * 0.009), rate)
                    rattle = self.rng.standard_normal(len(u))
                    rattle += 0.65 * np.sin(u * tau * self.rng.uniform(580, 2350))
                    stone = rattle * np.exp(-620 * u) * self.rng.uniform(0.08, 0.29)
                    self.pending.append((0, i, self.rng.integers(n), stone))
            if bottom:
                u, _ = _clock(round(rate * 0.16), rate)
                rasp = self.rng.standard_normal(len(u)) * (1 + np.sin(8070 * u))
                self.pending.append((1, i, 0, 0.11 * rasp * np.exp(-24 * u)))

        carry = []
        for channel, i, start, samples in self.pending:
            if start >= n:
                carry.append((channel, i, start - n, samples))
                continue
            length = min(n - start, len(samples))
            (tyres, suspension)[channel][i, start : start + length] += samples[:length]
            if length < len(samples):
                carry.append((channel, i, 0, samples[length:]))
        self.pending = carry

    def render(
        self,
        wheels,
        condition,
        levels,
        mic,
        pitch,
        frames,
        hz,
        stereo=True,
        *,
        surface_hiss=True,
    ):
        # Synthesis in the audible midrange fits comfortably at half the
        # device rate. Interpolate across the block boundary on output.
        stride = 2 if hz >= 40000 and not frames % 2 else 1
        n, rate = frames // stride, hz // stride
        _, fade = _clock(n, rate)
        for i, w in enumerate(wheels):
            corner = self.corners[i]
            if not w.flat or corner.set_id != condition.set_id:
                self.flats.pop(i, None)
            if w.flat and i not in self.flats:
                # A camera cut or a reload partway through a flat must not
                # replay the initial pop. A tyre change arms a new release.
                if condition.tyre_test:
                    fresh = condition.tyre_test in ("slow", "rapid")
                elif condition.flat_run is not None:
                    # The director can auto-pause on the puncture itself,
                    # clearing every voice before the wheel is sampled.
                    fresh = condition.flat_run < 0.005 or (
                        corner.last is not None and not corner.last.flat
                        and condition.flat_run < 0.075
                    )
                else:
                    fresh = corner.last is not None and not corner.last.flat
                self.flats[i] = FlatTyre(self.seed, i, fresh)
        cockpit = mic == "cockpit"
        readings = [
            c.sample(w, condition, frames / hz, pitch, cockpit)
            for c, w in zip(self.corners, wheels, strict=True)
        ]
        target, events = zip(*readings, strict=True)
        target = np.asarray(target, dtype=np.float32).T[:, :, None].copy()
        if self.last is None:
            self.last = target
        # Skip the expensive optional oscillators only once their fade ends.
        active = (np.any(self.last, axis=1) | np.any(target, axis=1)).ravel()
        (
            _,
            _,
            _,
            _,
            offroad,
            grooves,
            water,
            rubbing,
            sliding,
            braking,
            _,
            grinding,
            cracked,
            uneven,
            _,
            rattling,
            broken,
            bottoming,
        ) = active
        ramps = self.last + (target - self.last) * fade
        self.last = target
        (
            roll,
            grass,
            wet,
            spray,
            scrub,
            slip,
            brake,
            resonance,
            grind,
            crack,
            spot,
            flex,
            rough,
            damage,
            scrape,
        ) = ramps[3:]
        phase = np.cumsum(ramps[:3], axis=-1)
        phase *= tau / rate
        phase += self.phase
        self.phase = phase[:, :, -1:] % tau
        hub, tread, rotor = phase
        bass, mid, fine, noise = self._noise(n, rate)

        # Broadband road texture, individual tread blocks and displaced water.
        tyres = roll * (0.019 * bass + 0.009 * mid + 0.005 * fine)
        if offroad:
            tyres += (
                grass
                * (0.083 * bass + 0.044 * mid + 0.025 * fine)
                * (1 + 0.18 * np.sin(3 * hub))
            )
        if grooves:
            tyres += wet * (0.012 * fine + 0.012 * np.sin(hub * 36 + 0.43 * mid))
        # The isolated chassis rig demonstrates water with just the tyres.
        # On track the weather mixer handles the four individual film depths.
        if water and surface_hiss:
            tyres += spray * (0.049 * fine + 0.027 * noise + 0.025 * mid)
        if rubbing or sliding:
            # Crossfade the two textures only on a camera cut mid-slide.
            switching = self.cockpit is not None and self.cockpit != cockpit
            if cockpit or switching:
                # Drive both modes with road noise so each patch produces
                # short, irregular bursts of friction.
                scuff = np.sin(tread) * (0.8 * bass + 0.6 * mid)
                chatter = bass * np.cos(2 * tread + 0.32 * mid + 0.42 * np.sin(3 * hub))
                friction = scrub * (0.037 * mid + 0.018 * fine + 0.016 * scuff)
                friction += slip * (0.077 * scuff + 0.065 * chatter + 0.024 * fine)
                if switching:
                    inside = fade if cockpit else 1 - fade
                    friction *= inside
                    scrub = scrub * (1 - inside)
                    slip = slip * (1 - inside)
                tyres += friction
            if not cockpit or switching:
                tone = tread + 0.25 * bass + 0.18 * mid + 0.42 * np.sin(2 * hub)
                shriek = np.sin(tone) + 0.28 * np.sin(2 * tone + 0.54 * mid)
                tyres += scrub * (0.039 * mid + 0.020 * fine + 0.014 * shriek)
                tyres += slip * (0.142 * shriek + 0.021 * fine)
        self.cockpit = cockpit
        if uneven:
            beat = np.maximum(0, np.cos(hub)) ** 12
            tyres += spot * beat * (0.39 * np.sin(hub * 6) + 0.16 * mid)

        # The pad rub is broadband. The disc modes die away on a locked wheel.
        brakes = 0
        if braking:
            ring = np.sin(rotor + 0.23 * bass) + 0.23 * np.sin(2 * rotor + 0.52 * mid)
            brakes = brake * (0.028 * mid + 0.018 * fine)
            brakes += resonance * (0.042 + 0.017 * np.sin(hub * 2)) * ring
            if grinding:
                brakes += (
                    grind
                    * (0.12 * mid + 0.087 * fine + 0.052 * noise)
                    * (0.72 + 0.48 * np.cos(hub))
                )
            if cracked:
                # The crack passes the pad once per wheel revolution.
                strike = np.maximum(0, np.cos(hub)) ** 28
                brakes += crack * strike * (0.19 * ring + 0.17 * fine + 0.11 * noise)

        # Slow body roll produces a dry bushing creak. Sharp changes excite
        # the separate compression and rebound impulses above.
        suspension = flex * (0.042 * mid + 0.019 * fine + 0.036 * bass)
        if rattling:
            suspension += rough * (0.055 * bass + 0.025 * mid)
        if broken:
            suspension += (
                damage
                * (0.09 * mid + 0.17 * bass)
                * np.maximum(0, np.sin(hub * 2)) ** 6
            )
        if bottoming:
            suspension += scrape * (0.095 * fine + 0.095 * mid)
        self._impacts(rate, events, grass[:, -1], tyres, suspension)
        gains = np.array(
            [levels[k] for k in ("tyres", "brakes", "suspension")], dtype=np.float32
        )
        if self.gains is None:
            self.gains = gains
        a, b, c = self.gains[:, None] + (gains - self.gains)[:, None] * fade
        self.gains = gains
        signal = a * tyres + b * brakes + c * suspension
        if condition.tyre_test:
            signal.fill(0)
        for i, flat in self.flats.items():
            layer = flat.render(
                wheels[i], condition, levels, mic, pitch, rate, hub[i], mid[i], fine[i], noise[i]
            )
            signal[i] += layer if condition.tyre_test else a * layer
        # Near the car we hear each side separately. At a trackside
        # microphone the whole car is panned as one moving source.
        width = 0.68 if stereo else 0
        l, r = signal[0] + signal[2], signal[1] + signal[3]
        level = {"cockpit": 1.0, "chase": 0.84, "broadcast": 0.72, "trackside": 0.59}[
            mic
        ]
        mix = (
            np.array([l + (1 - width) * r, r + (1 - width) * l])
            * level
            * (0.7 + 0.35 * width)
        )
        if stride == 1:
            return mix
        out = np.empty((2, frames), dtype=np.float32)
        out[:, 1::2] = mix
        out[:, 2::2] = (mix[:, 1:] + mix[:, :-1]) * 0.5
        out[:, 0] = mix[:, 0] if self.end is None else (mix[:, 0] + self.end) * 0.5
        self.end = mix[:, -1].copy()
        return out
