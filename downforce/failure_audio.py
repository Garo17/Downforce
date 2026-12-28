"""Wear sounds follow the engine clock, wheel inputs and Grand Prix reliability."""

from dataclasses import dataclass
from math import tau

import numpy as np

from .acoustics import listen
from .damage import FAILURE
from .internals import FAILURES as ENGINE_FAILURES
from .tyre_audio import CORNERS, Blowout, rupture

LAYERS = ("internals", "leaks", "running gear", "breakdown")


def _unit(x):
    return min(1.0, max(0.0, x))


@dataclass(frozen=True, slots=True)
class Symptoms:
    """Acoustic estimates, never new failures in the simulation."""

    bearing: float = 0
    valves: float = 0
    exhaust: float = 0
    steam: float = 0
    clutch: float = 0
    brakes: float = 0
    front: float = 0
    rear: float = 0
    seized: bool = False

    @classmethod
    def live(cls, damage, condition):
        # Give a small warning ahead of the director's 30% inspection message.
        if (
            max(
                damage,
                condition.clutch,
                condition.brakes,
                condition.front,
                condition.rear,
            )
            <= 0.20
        ):
            return HEALTHY
        heat = _unit((condition.temperature - 94) / 16)
        return cls(
            bearing=_unit((damage - 0.20) / 0.8),
            valves=_unit((damage - 0.28) / 0.65),
            exhaust=_unit((damage - 0.42) / 0.58),
            steam=_unit((damage - 0.59) / 0.38) * (0.24 + 0.76 * heat),
            clutch=_unit((condition.clutch - 0.24) / 0.76),
            brakes=_unit((condition.brakes - 0.24) / 0.76),
            front=_unit((condition.front - 0.2) / 0.8),
            rear=_unit((condition.rear - 0.2) / 0.8),
        )


HEALTHY = Symptoms()


def _grain(rng, n, hz, frequency):
    """Short moving average of unit-power noise."""
    width = max(1, round(hz / frequency))
    a = np.cumsum(rng.standard_normal(n + width))
    return (a[width:] - a[:-width]) / np.sqrt(width)


class WearAudio:
    """One car's resonances and wheel history survive between mixer blocks."""

    def __init__(self, seed):
        self.rng = np.random.default_rng(seed + 711)
        self.tail = None
        self.wheels = ()
        self.phase = np.zeros(3)
        self.gains = None

    def render(self, engine, car, gas, faults, levels, mic, stereo, n, hz, pitch):
        rng = self.rng
        # Bearing, tappet, leaking port, steam, clutch, brakes and four
        # suspension corners. Decay across blocks even on a missed firing.
        if self.tail is None:
            self.tail = np.zeros((10, round(hz * 0.065)))
        signal = np.zeros((10, n + self.tail.shape[1]))
        signal[:, : self.tail.shape[1]] = self.tail
        t = np.arange(n) / hz
        speed = abs(car.speed)
        wheel_hz = speed / 2.02
        rates = np.array((engine.rev / 60, wheel_hz, 2.2)) * pitch
        crank, wheel, drift = self.phase[:, None] + tau * rates[:, None] * t
        self.phase = (self.phase + tau * rates * n / hz) % tau
        # Actual crossings of one cylinder's firing angle. A missing charge
        # still moves the follower and loads the crankpin.
        for offset in engine.fault_strokes:
            start = max(0, int(offset))
            u = (np.arange(round(0.026 * hz)) + start - offset) * pitch / hz
            u = np.maximum(u, 0)
            part = slice(start, start + len(u))
            if faults.bearing:
                f = 178 * (3 / engine.spec.litres) ** 0.35
                knock = np.sin(tau * f * u) + 0.46 * np.sin(tau * f * 2.33 * u)
                knock += 0.33 * np.sin(tau * 1090 * u) * np.exp(-310 * u)
                signal[0, part] += knock * np.exp(-157 * u) * rng.uniform(0.78, 1.15)
            if faults.valves:
                tap = np.sin(tau * 1830 * u) + 0.53 * np.sin(tau * 4210 * u)
                signal[1, part] += (tap + 0.43 * rng.standard_normal(len(u))) * np.exp(
                    -660 * u
                )
                # The second click is the valve bouncing back into the seat.
                k = start + round(hz * 0.0024 / pitch)
                signal[1, k : k + len(u)] += tap * np.exp(-780 * u) * 0.41
            if faults.exhaust:
                puff = _grain(rng, len(u), hz, 6400) + 0.54 * np.sin(tau * 810 * u)
                signal[2, part] += puff * np.exp(-324 * u) * (1 - np.exp(-5200 * u))

        if faults.steam:
            hiss = _grain(rng, n, hz, 14600) - 0.34 * _grain(rng, n, hz, 2300)
            signal[3, :n] = hiss * (
                0.64 + 0.24 * np.sin(drift) + 0.12 * np.sin(3 * drift)
            )
        if faults.clutch:
            # Stick-slip chatter is strongest when the plates take up drive.
            chatter = np.maximum(0, np.sin(crank * 0.5)) ** 4
            signal[4, :n] = chatter * (
                np.sin(4 * crank) + 0.66 * _grain(rng, n, hz, 1750)
            )
        wheels = car.wheels
        brake = max((w.brake for w in wheels), default=0.0)
        if faults.brakes and brake:
            rub = _grain(rng, n, hz, 9100)
            signal[5, :n] = (0.48 + 0.52 * np.cos(wheel)) * (
                rub + 0.36 * np.sin(76 * wheel + 0.35 * rub)
            )
        if (faults.front or faults.rear) and speed > 0.5 and wheels != self.wheels:
            for j, w in enumerate(wheels):
                old = self.wheels[j] if self.wheels else w
                # Holding a snapshot while the renderer catches up must
                # not strike the same mount on every audio block.
                strike = w.strike if not self.wheels or not old.strike else 0
                movement = max(strike, abs(w.bump - old.bump))
                hit = _unit(19 * movement + abs(w.load - old.load) / 1400)
                if hit < 0.08:
                    continue
                u = np.arange(round(hz * 0.055)) * pitch / hz
                f = 136 if j < 2 else 92
                mount = np.sin(tau * f * u) + 0.48 * np.sin(tau * f * 3.7 * u)
                mount += 0.34 * _grain(rng, len(u), hz, 3400)
                signal[6 + j, : len(u)] += hit * mount * np.exp(-74 * u)
        self.wheels = wheels
        self.tail[:] = signal[:, n:]
        inside = mic == "cockpit"
        block = levels["internals"] * (1.25 if inside else 1)
        leak = levels["leaks"] * (0.72 if inside else 1)
        gear = levels["running gear"] * (1.18 if inside else 1)
        takeup = 1 if car._shift_time > 0 else 0.21 + 0.58 * gas
        target = (
            block * faults.bearing * (0.14 + 0.35 * gas),
            block * faults.valves * 0.37,
            leak * faults.exhaust * (0.15 + 0.35 * gas),
            leak * faults.steam * 0.105,
            gear * faults.clutch * takeup * (0.31 if car.gear else 0),
            gear * faults.brakes * brake * _unit(speed / 10) * 0.24,
            gear * faults.front * 0.51,
            gear * faults.front * 0.51,
            gear * faults.rear * 0.54,
            gear * faults.rear * 0.54,
        )
        if self.gains is None:
            self.gains = target
        parts = signal[:, :n] * np.linspace(self.gains, target, n).T
        self.gains = target
        mono = parts.sum(axis=0)
        if not stereo:
            return mono, mono
        width = 0.21 * (parts[1] + parts[2]) - 0.16 * parts[3]
        width += 0.68 * (parts[6] - parts[7] + parts[8] - parts[9])
        return mono + width, mono - width


@dataclass(frozen=True, slots=True)
class Breakdown:
    part: str
    rpm: float
    left: float = 1.0
    right: float = 1.0
    pitch: float = 1.0


def retirements(gp, previous, focus, listener, angle):
    """Capture a failure at the old microphone before the camera follows another car."""
    hits = []
    for i in previous:
        if i in gp.race.active or i not in gp.race.retired:
            continue
        part = next(
            (p for p, reason in FAILURE.items() if reason == gp.reasons[i]), None
        )
        if gp.reasons[i] == "Engine seizure" or gp.reasons[i] in ENGINE_FAILURES.values():
            part = "Engine"
        car = gp.cars[i]
        left, right, pitch = listen(gp.cars[focus], car, angle, listener)
        if max(left, right) <= 0.008:
            continue
        if part:
            hits.append(Breakdown(part, car.rpm, left, right, pitch))
        elif gp.reasons[i] == "Tyre failure" and car.puncture in CORNERS:
            corner = CORNERS.index(car.puncture)
            if i == focus and listener.mode != "trackside":
                if corner % 2:
                    left *= 0.32
                else:
                    right *= 0.32
            hits.append(Blowout(corner, car.speed, left, right, pitch))
    return tuple(hits)


def _break(rng, event, hz):
    """A single strike, decelerating scrape and pressure release after the car disappears."""
    engine = event.part == "Engine"
    t = np.arange(round(hz * (1.14 if engine else 0.56))) / hz * event.pitch
    f = {"Engine": 93, "Clutch": 171, "Brakes": 281, "Front": 124, "Rear": 79, "Pump": 337}[
        event.part
    ]
    grain = _grain(rng, len(t), hz, 8500)
    thud = np.sin(tau * (f * t + 0.76 * (1 - np.exp(-95 * t))))
    wave = (0.92 * thud + 0.61 * grain) * np.exp(-43 * t)
    rotor = tau * event.rpm / 60 * (1 - np.exp(-11 * t)) / 11
    if event.part in ("Engine", "Clutch", "Brakes", "Pump"):
        scrape = (0.56 + 0.44 * np.sin(rotor)) * (grain + 0.44 * np.sin(14 * rotor))
        wave += 0.54 * scrape * np.exp(-9 * t)
    for offset, strength in ((0.046, 0.49), (0.081, 0.32), (0.145, 0.19)):
        u = np.maximum(t - offset, 0)
        wave += (
            strength * (np.sin(tau * f * 3.31 * u) + grain * (u > 0)) * np.exp(-73 * u)
        )
    if engine:
        # A brief metal squeal bends down as the shaft locks. Escaping
        # pressure remains audible after the last fragments settle.
        squeal = np.sin(9 * rotor + tau * 340 * t + 0.3 * grain)
        wave += 0.37 * squeal * (1 - np.exp(-44 * t)) * np.exp(-7 * t)
        wave += 0.19 * grain * (1 - np.exp(-22 * t)) * np.exp(-4.4 * t)
    wave *= np.minimum(1, (t[-1] - t) / 0.036)
    return np.column_stack((wave * event.left, wave * event.right))


class Breakdowns:
    def __init__(self):
        self.rng = np.random.default_rng(813)
        self.pending = []
        self.seized = False

    def observe(self, events, seized, hz):
        # A single video frame can contain a retirement while SDL is busy.
        if seized and not self.seized:
            events = (*events, Breakdown("Engine", 8200))
        self.seized = seized
        for event in events:
            if isinstance(event, Blowout):
                pop = rupture(self.rng, event.corner, event.speed, event.pitch, hz)
                wave = np.column_stack((pop * event.left, pop * event.right))
                self.pending.append(("blowout", wave))
            else:
                self.pending.append(("breakdown", _break(self.rng, event, hz)))

    def mix(self, output, levels):
        carry = []
        for layer, wave in self.pending:
            count = min(len(output), len(wave))
            output[:count] += levels[layer] * wave[:count]
            if len(wave) > count:
                carry.append((layer, wave[count:]))
        self.pending = carry
