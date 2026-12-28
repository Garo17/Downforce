"""DF-01 manual transaxle. Only the audio thread owns these moving parts.

Use the selected road-speed ratio from the driving model. Tooth counts, shaft
compliance, clutch friction and case resonances are acoustic approximations.
"""

from functools import lru_cache
from math import sqrt, tau

import numpy as np

from .clutch import HOT
from .vehicle import Car

# Straight-cut pinions on the input shaft. Reverse has a separate idler.
_TEETH = {-1: 11, 0: 0, 1: 13, 2: 16, 3: 18, 4: 20, 5: 22, 6: 24, 7: 26}
_CROWN = 37
_CIRCUMFERENCE = tau * 0.344


def _unit(x):
    return max(0.0, min(1.0, x))


@lru_cache(maxsize=12)
def _clock(frames, hz):
    i = np.arange(frames, dtype=np.float32)
    return i / hz, (i + 1) / frames


@lru_cache(maxsize=24)
def _ring(hz, kind):
    """Impulse responses of the selector, the drive dogs and the sprung hub."""
    modes = {
        "gate": ((472, 298, 0.38), (1781, 382, 0.40), (4173, 530, 0.33)),
        "dogs": (
            (152, 66, 0.54),
            (505, 177, 0.46),
            (1354, 224, 0.36),
            (2640, 271, 0.30),
        ),
        "hub": ((77, 26, 0.97), (139, 47, 0.58), (302, 92, 0.37)),
        "lash": ((119, 44, 0.87), (347, 68, 0.54), (805, 126, 0.38)),
    }
    t, _ = _clock(round(hz * 0.19), hz)
    return sum(
        gain * np.sin(tau * freq * t) * np.exp(-loss * t)
        for freq, loss, gain in modes[kind]
    )


class Transmission:
    """One car's continuously rotating shafts and pending engagement sounds."""

    def __init__(self, seed):
        self.rng = np.random.default_rng(91000 + seed)
        self.dog_noise = np.random.default_rng(92000 + seed)
        self.phase = np.zeros((7, 1), dtype=np.float32)
        self.phase[:6] = self.rng.uniform(0, tau, (6, 1))
        self.last = self.history = None
        self.gear = None
        self.misses = self.lost = self.stalled = None
        self.grind = 0.0
        self.flank = 0
        self.shift_age = self.lash_age = 1.0
        self.shift_seconds = Car.SHIFT_TIME
        self.pending = []

    def _faults(self, clutch, mismatch, pitch, hz):
        """Latch one scrape per clash, even if false neutral passed between blocks."""
        missed = self.misses is not None and clutch.misses > self.misses
        broken = self.lost is not None and clutch.lost and clutch.lost != self.lost
        grinding = clutch.grind > 0 and (
            not self.grind or clutch.grind > self.grind + 0.1
        )
        if clutch.stalled and self.stalled is False:
            self.pending.append((1, 0, _ring(hz, "hub") * 0.51))
        self.misses, self.lost = clutch.misses, clutch.lost
        self.grind, self.stalled = clutch.grind, clutch.stalled
        if not (grinding or missed or broken):
            return

        # The dogs skip past one another, slowing as the speeds converge.
        # Broken teeth kick the selector back against its stop.
        strength = max(clutch.grind, 0.79 if missed else 0, 1.0 if broken else 0)
        duration = 0.09 + 0.14 * strength
        t, u = _clock(round(hz * duration), hz)
        rate = min(146, 35 + 0.78 * mismatch) * pitch
        dogs = tau * rate * t * (1 - 0.26 * u)
        hits = np.maximum(0, np.cos(dogs + 0.38 * np.sin(51 * t))) ** 3
        steel = np.sin(tau * 1360 * pitch * t + 1.4 * np.sin(dogs))
        steel += 0.61 * np.sin(tau * 3280 * pitch * t + 1.9 * np.cos(dogs))
        grit = self.dog_noise.standard_normal(len(t), dtype=np.float32)
        envelope = strength * np.minimum(1, t / 0.003) * (1 - u**2)
        wave = envelope * (0.19 + hits) * (0.37 * steel + 0.35 * grit)
        self.pending.append((0, 0, wave))
        if missed or broken:
            self.pending.append((0, round(hz * 0.042), _ring(hz, "dogs") * 0.48))
        if broken:
            self.pending.append((0, round(hz * 0.074), _ring(hz, "lash") * 0.68))

    def _events(self, gear, gas, motion, mismatch, wear, hz):
        """Latch actual selections. An ignored keypress never moves the lever."""
        changed = self.gear is not None and gear != self.gear

        def strike(stem, kind, delay, force):
            wave = _ring(hz, kind) * force
            if kind in ("gate", "dogs"):
                # Rough steel slides, stops sharply and bounces. Excite a
                # fresh cluster of tooth contacts on every selection.
                t, _ = _clock(round(hz * 0.037), hz)
                dust = self.rng.standard_normal(len(t), dtype=np.float32)
                width = max(2, round(hz * (0.00017 if kind == "gate" else 0.00046)))
                grit = np.convolve(dust, np.ones(width) / sqrt(width), mode="same")
                impact = 0.68 * np.exp(-335 * t) + 0.21 * np.exp(-71 * t)
                wave[: len(t)] += force * (grit + 0.43 * dust) * impact
            self.pending.append((stem, round(hz * delay), wave))

        if changed:
            down = 0 < gear < self.gear
            self.shift_age = 0.0
            strike(0, "gate", 0, 0.38)
            strike(0, "gate", 0.006, -0.20)
            if gear:
                # The lever crosses the gate, dogs enter their slots and only
                # then does the clutch take up the remaining speed difference.
                hit = 0.35 + 0.08 * gas + 0.14 * mismatch
                onset = 0.066 if down else 0.051
                strike(0, "dogs", onset, hit)
                strike(0, "gate", onset + 0.004, -0.26)
                strike(0, "dogs", onset + 0.009, -0.36 * hit)
                strike(1, "hub", self.shift_seconds, 0.30 + 0.19 * down + 0.18 * wear)
            self.flank = 0
        self.gear = gear
        # Free play as torque reverses, with hysteresis for a feathered pedal.
        flank = 1 if gas > 0.41 else -1 if gas < 0.09 else self.flank
        if not gear or motion < 0.1:
            self.flank = 0
        elif flank != self.flank:
            if self.flank and min(self.shift_age, self.lash_age) > 0.20:
                strike(2, "lash", 0.017, motion * (0.28 if flank > 0 else 0.19))
                self.lash_age = 0.0
            self.flank = flank

    def _targets(self, car, gas, wheels, wear, pitch, hz):
        gear = car.gear
        speed = abs(car.speed)
        split = abs(wheels[2].speed - wheels[3].speed) if wheels else 0.0
        axle = speed / _CIRCUMFERENCE
        # Frozen audio frames carry the active ratio, live cars the whole box.
        top = getattr(car, "gear_speed", None)
        if top is None:
            top = getattr(car, "REDLINE_SPEED", Car.REDLINE_SPEED)[gear]
        shaft = speed * Car.REDLINE_RPM / (60 * top) if gear else 0
        crank = car.rpm / 60
        mismatch = abs(crank - shaft)
        motion = _unit(speed / 11)
        self.shift_seconds = getattr(car, "SHIFT_TIME", Car.SHIFT_TIME)
        if self.gear is None and car._shift_time > 0:
            # Joining an already moving car should never invent a gate hit.
            self.shift_age = max(0, self.shift_seconds - car._shift_time)
        self._events(gear, gas, motion, _unit(mismatch / 40), wear, hz)

        clutch = getattr(car, "clutch", None)
        pressure = max(gas, 0.23 * motion)
        judder = shaft_wear = diff_wear = 0.0
        if clutch is not None:
            self._faults(clutch, mismatch, pitch, hz)
            shaft_wear = _unit((clutch.shaft - 0.1) / 0.9)
            diff_wear = _unit((clutch.differential - 0.1) / 0.9)
        if clutch is not None and (clutch.active or clutch.slip or clutch.stalled):
            # Relative speed alone is silent when the plates are apart.
            heat = _unit((clutch.temperature - HOT) / 250)
            contact = (
                sqrt(clutch.engagement * clutch.slip)
                if gear and not clutch.stalled
                else 0
            )
            rub = contact * (0.44 + 0.64 * pressure + 0.41 * wear)
            judder = contact * (0.51 + 0.75 * wear + 0.85 * heat)
        else:
            # Sound Lab and historical cars supply only the two shaft speeds.
            slip = _unit((mismatch - 4) / 33)
            rub = min(1.35, pressure * (slip + 1.3 * wear)) if gear else 0.0
        drive = _unit(1.25 * gas)
        coast = _unit(1 - 3.6 * gas)
        mesh = shaft * _TEETH[gear]
        # No discontinuity in crown-wheel pitch when the driver changes gear.
        return (
            min(0.40 * hz, mesh * pitch),
            min(280, shaft * pitch),
            axle * pitch,
            min(140, mismatch + 28 * wear) * pitch,
            (104 + 1.9 * min(80, mismatch) + 33 * wear) * pitch,
            (11 + min(40, 17 * split)) * pitch,
            (9 + min(12, 0.18 * mismatch)) * pitch,
            motion * (0.28 + 0.72 * drive + 0.97 * coast) if gear else 0,
            float(gear == -1),
            rub,
            wear,
            motion * (0.24 + 0.68 * drive + 0.84 * coast if gear else 0.14),
            motion * _unit(split / 0.9) * (0.27 + 0.73 * drive if gear else 0.12),
            coast,
            judder,
            getattr(car, "gear_wear", 0.0),
            shaft_wear,
            diff_wear,
        )

    def _texture(self, frames, hz):
        """Bearing rumble and a finer friction band, continuous across blocks."""
        width = max(1, round(0.0023 * hz))
        short = max(1, round(0.00031 * hz))
        if self.history is None or self.history.shape[1] != width:
            self.history = np.zeros((2, width), dtype=np.float32)
        noise = self.rng.standard_normal((2, frames), dtype=np.float32)
        x = np.concatenate((self.history, noise), axis=1)
        self.history[:] = x[:, -width:]
        total = x.cumsum(axis=1)
        low = (total[:, width:] - total[:, :-width]) / sqrt(width)
        mid = (total[:, width:] - total[:, width - short : -short]) / sqrt(short)
        return low, mid - 0.36 * low

    def render(self, car, gas, wheels, condition, pitch, frames, hz):
        """Emit separate gearbox, clutch and differential pressure traces."""
        t, fade = _clock(frames, hz)
        state = getattr(car, "clutch", None)
        damage = (
            max(condition.clutch, state.wear) if state is not None else condition.clutch
        )
        wear = _unit((damage - 0.16) / 0.7)
        target = np.asarray(
            self._targets(car, gas, wheels, wear, pitch, hz), dtype=np.float32
        )[:, None]
        if self.last is None:
            self.last = target
        controls = self.last + (target - self.last) * fade
        if self.shift_age == 0:
            # Two different ratios mesh either side of the cut. Change
            # frequency inside the gap, avoiding a slide between ratios.
            controls[:2, t < 0.022] = self.last[:2]
            controls[:2, t >= 0.022] = target[:2]
        self.last = target
        phase = np.cumsum(controls[:7], axis=1) * (tau / hz) + self.phase
        self.phase = phase[:, -1:] % tau
        mesh, shaft, axle, slip, plate, spider, hub = phase
        whine, reverse, rub, wear, final, corner, coast = controls[7:14]
        judder, pitting, shaft_wear, diff_wear = controls[14:]
        (rumble, body), (grain, scrape) = self._texture(frames, hz)

        # Relieve tooth pressure through the shift. The envelope straddles
        # blocks even if the simulation runs through a whole shift in one frame.
        if self.shift_age < self.shift_seconds + 0.022:
            age = (t + self.shift_age) * (Car.SHIFT_TIME / self.shift_seconds)
            engaged = np.clip(np.maximum(1 - age / 0.009, (age - 0.084) / 0.043), 0, 1)
            whine *= engaged
            rub *= engaged
            judder *= engaged
            final *= 0.34 + 0.66 * engaged
        self.shift_age += frames / hz
        self.lash_age += frames / hz

        # Eccentric teeth make sidebands one shaft revolution apart. The
        # opposite faces come into contact on overrun. Reverse adds an idler.
        tooth = mesh + (0.51 + 0.48 * coast) * np.sin(shaft) + 0.25 * rumble
        harmonic = np.clip((0.24 * hz - controls[0]) / (0.045 * hz), 0, 1)
        box = whine * (
            (0.058 + 0.024 * reverse) * np.sin(tooth)
            + (0.012 + 0.014 * coast) * harmonic * np.sin(2 * tooth + 0.51)
            + (0.037 + 0.019 * coast) * np.sin(shaft * 4 + 0.36 * rumble)
            + 0.021 * grain * (1 + 0.35 * np.sin(2 * shaft))
        )
        if reverse[-1] or reverse[0]:
            box += reverse * whine * 0.087 * np.sin(mesh - shaft * 2 + 0.44 * grain)
        if pitting[0] or pitting[-1]:
            # One damaged flank interrupts the tooth tone each shaft turn.
            knock = np.maximum(0, np.sin(shaft)) ** 6
            box += (
                whine
                * pitting
                * (0.16 + knock)
                * (0.18 * np.sin(tooth + 1.5 * rumble) + 0.21 * grain)
            )

        # Stick-slip at the friction faces sets the hub shuddering. A worn
        # plate grabs and releases much harder once per relative revolution.
        clutch = np.zeros_like(t)
        if rub[0] or rub[-1]:
            bite = 0.78 + (0.32 + 0.33 * wear) * np.sin(slip + 0.42 * body)
            clutch = (
                rub
                * bite
                * (
                    0.21 * np.sin(plate + 0.66 * body + 0.42 * np.sin(slip))
                    + 0.088 * body
                    + (0.067 + 0.088 * wear) * scrape
                )
            )
        if judder[0] or judder[-1]:
            grab = np.maximum(0, np.sin(hub + 0.26 * body)) ** 2
            clutch += (
                judder
                * grab
                * (0.24 * np.sin(5 * hub + 0.37 * body) + 0.16 * body + 0.12 * scrape)
            )

        # Crown wheel, pinion bearing and limited-slip chatter. The latter
        # wakes up as the two rear contact patches take different paths.
        pinion = axle * 4
        diff = final * (
            0.072 * np.sin(_CROWN * axle + 0.67 * np.sin(pinion) + 0.32 * body)
            + 0.052 * np.sin(pinion * 2 + 0.25 * body)
            + 0.018 * body
        )
        if shaft_wear[0] or shaft_wear[-1]:
            diff += final * shaft_wear * (0.19 * np.sin(pinion) + 0.083 * rumble)
        if diff_wear[0] or diff_wear[-1]:
            rough = 0.8 + 0.53 * np.cos(axle)
            diff += final * diff_wear * rough * (0.13 * grain + 0.081 * body)
        if corner[0] or corner[-1]:
            chatter = np.maximum(0, np.sin(spider + 0.24 * rumble))
            diff += (
                corner
                * (0.33 + chatter * chatter)
                * (
                    0.16 * rumble
                    + 0.072 * grain
                    + 0.15 * np.sin(3 * spider + 0.7 * rumble)
                )
            )

        stems = box, clutch, diff
        carry = []
        for index, offset, wave in self.pending:
            count = max(0, min(frames - offset, len(wave)))
            if count:
                stems[index][offset : offset + count] += wave[:count]
            if count < len(wave):
                carry.append((index, max(0, offset - frames), wave[count:]))
        self.pending = carry
        return stems
