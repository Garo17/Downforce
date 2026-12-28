"""Synthesised sounds of the virtual lane, shared pit crew and workshop.

Visit time controls the work order. The mixer has its own clock for flywheel
rotation, impacts and decaying metal, even when a video frame repeats.
"""

from functools import lru_cache
from math import sin, sqrt, tau
from types import SimpleNamespace

import numpy as np

from .damage import ENGINE_JOBS, IGNITION_JOBS, REPAIR_TIME
from .engine_audio import COCKPIT_ENGINE_GAIN, Engine
from .engine_specs import for_number, rpm_for
from .ignition_audio import START_TIME, Ignition, Switch
from .pit_approach import SHIFT_END, SHIFT_START, SPIN_TIME, entry_profile, exit_profile
from .strategy import ENTRY, EXIT

LAYERS = ("lane", "wheels", "service", "garage")
# Two pairs of hub positions, near and far, seen from the pit wall.
_NEAR_FRONT, _NEAR_REAR = 0.62, -0.60
_FAR_FRONT, _FAR_REAR = 0.37, -0.35
# Fractions of the wheel job shared by the pit cameras. The guns have to
# finish before the carriers pull the wheels, then return after the hubs seat.
# Positive pan is the front axle, with the nose to the right of the picture.
_WHEELS = (
    (0.055, "lift", 0.46),
    (0.091, "lift", -0.48),
    (0.119, "loosen", _NEAR_REAR),
    (0.134, "loosen", _FAR_FRONT),
    (0.159, "loosen", _FAR_REAR),
    (0.178, "loosen", _NEAR_FRONT),
    (0.295, "pull", 0.51),
    (0.324, "pull", -0.48),
    (0.409, "rubber", 0.55),
    (0.425, "rubber", _FAR_REAR),
    (0.449, "rubber", _NEAR_REAR),
    (0.458, "rubber", _FAR_FRONT),
    (0.488, "scuff", -0.43),
    (0.562, "scuff", 0.54),
    (0.600, "scuff", -0.57),
    (0.708, "hub", _FAR_FRONT),
    (0.714, "hub", _NEAR_FRONT),
    (0.727, "hub", _NEAR_REAR),
    (0.737, "hub", _FAR_REAR),
    (0.790, "tighten", _FAR_FRONT),
    (0.806, "tighten", _NEAR_REAR),
    (0.831, "tighten", _NEAR_FRONT),
    (0.845, "tighten", _FAR_REAR),
    (0.906, "lower", -0.06),
)
_FUEL = ((0.055, "couple", -0.48), (0.921, "disconnect", -0.48))
_JAM_CUES = {
    "retry": ((0.08, "loosen"), (0.58, "loosen")),
    "fetch": ((0.27, "scuff"), (0.51, "drawer"), (0.81, "scuff")),
    "backup": ((0.09, "tap"), (0.35, "loosen")),
    "release": ((0.12, "tighten"), (0.66, "lower")),
}
# Tool sequence, position and time between passes for each repair.
_REPAIRS = {
    "Pistons": (("loosen", "tap", "hub", "air", "tighten"), -0.38, 1.17),
    "Rings": (("ratchet", "tap", "air", "tighten"), -0.31, 0.97),
    "Rods": (("loosen", "hub", "tap", "ratchet", "tighten"), -0.41, 1.31),
    "Crankshaft": (("loosen", "air", "hub", "tap", "tighten"), -0.50, 1.49),
    "Valves": (("ratchet", "tap", "ratchet", "tighten"), -0.32, 0.94),
    "Head gasket": (("loosen", "air", "tap", "ratchet", "tighten"), -0.34, 1.08),
    "Bearings": (("loosen", "tap", "ratchet", "hub", "tighten"), -0.47, 1.12),
    "Plugs": (("ratchet", "loosen", "ratchet", "tighten"), -0.33, 0.78),
    "Electrics": (("disconnect", "tap", "ratchet", "couple"), -0.26, 1.06),
    "Oil": (("loosen", "air", "ratchet", "tighten"), -0.24, 0.95),
    "Pump": (("ratchet", "loosen", "tap", "hub", "tighten"), -0.45, 1.33),
    "Fuel pump": (("disconnect", "ratchet", "tighten", "couple"), -0.34, 0.95),
    "Battery": (("disconnect", "ratchet", "tap", "couple"), 0.22, 0.91),
    "Steering rack": (("loosen", "disconnect", "ratchet", "tap", "tighten", "couple"), 0.32, 1.02),
    "Steering servo": (("disconnect", "loosen", "ratchet", "couple"), -0.25, 1.05),
    "Hydraulic fluid": (("disconnect", "couple"), 0.12, 0.86),
    "Hydraulic lines": (("loosen", "disconnect", "ratchet", "couple"), -0.15, 0.90),
    "Hydraulic pump": (("loosen", "ratchet", "tap", "tighten", "couple"), -0.32, 1.07),
    "Alternator": (("loosen", "ratchet", "tap", "tighten", "couple"), -0.41, 1.12),
    "Radiator": (("loosen", "air", "ratchet", "air", "tighten"), 0.53, 1.18),
    "Engine": (("ratchet", "air", "tap", "ratchet", "hub"), -0.42, 1.27),
    "Gearbox": (("loosen", "tap", "ratchet", "hub", "ratchet", "tighten"), -0.51, 1.44),
    "Driveshaft": (("ratchet", "hub", "tap", "tighten"), -0.63, 1.19),
    "Differential": (("loosen", "ratchet", "tap", "air", "tighten"), -0.56, 1.62),
    "Clutch": (("loosen", "ratchet", "hub", "tighten"), -0.58, 1.83),
    "Brakes": (("tap", "ratchet", "hub", "air", "tap", "ratchet"), 0.33, 0.98),
    "Front": (("ratchet", "tap", "hub", "ratchet"), 0.55, 1.36),
    "Rear": (("tap", "ratchet", "tap", "hub"), -0.55, 1.13),
    "Front wing": (("ratchet", "tap", "scuff", "ratchet"), 0.62, 1.6),
    "Rear wing": (("ratchet", "tap", "scuff", "ratchet"), -0.62, 2.1),
}


def _ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _job_progress(state, name):
    value = getattr(state, name)
    if name == "tyre" and value is not None and state.wait and state.service_age >= 0:
        # A queued team-mate rolls into position over the first 0.75 s.
        # Delay the jacks until it stops, catching up before wheel removal.
        return min(value, max(0.0, (state.service_age - 0.64) * 0.4))
    return value


@lru_cache(maxsize=16)
def _clock(n, hz):
    t = np.arange(n, dtype=np.float32)
    return t / hz, (t + 1) / n


def _noise(rng, n, hz, window):
    k = max(1, round(window * hz))
    x = rng.standard_normal(n + k, dtype=np.float32)
    s = x.cumsum()
    return (s[k:] - s[:-k]) / sqrt(k), x[k:]


@lru_cache(maxsize=8)
def _tool_filter(hz):
    # Use a time width rather than a fixed number of samples. Unit energy
    # keeps the tool balance stable across the supported mixer rates.
    kernel = np.hanning(2 * round(hz * 0.00008) + 1).astype("f")
    return kernel / np.linalg.norm(kernel)


def _tool_noise(rng, n, hz, window):
    """Keep the body of a contact and soften the top of the air jet."""
    body, raw = _noise(rng, n, hz, window)
    return body, np.convolve(raw, _tool_filter(hz), "same")


def _strike(rng, hz, pitch, heavy=False):
    """A contact impulse excites a socket, or a much heavier hub/lever."""
    t, _ = _clock(round(0.22 * hz), hz)
    body, fine = _tool_noise(rng, len(t), hz, 0.0011 if heavy else 0.00037)
    tones = (159, 383, 810, 1880) if heavy else (642, 1327, 2479, 4093)
    y = (0.64 * body + 0.41 * fine) * np.exp(-180 * t)
    for i, f in enumerate(tones):
        rate = f * pitch * rng.uniform(0.96, 1.04)
        y += (0.48 - 0.075 * i) * np.sin(tau * rate * t) * np.exp(-(38 + 15 * i) * t)
    return y * np.minimum(1, t * 5000)


def _gun(rng, hz, tighten):
    """A loaded impact wrench breaks the nut free or torques it home."""
    pitch = rng.uniform(0.90, 1.11)
    free = rng.uniform(0.128, 0.185)
    # Blows spread out as the nut seats. In reverse the anvil speeds up
    # until the rotor can spin the nut off without further hammering.
    gaps = np.linspace(0.019, 0.034, rng.integers(5, 8))
    gaps *= rng.uniform(0.86, 1.14, len(gaps))
    blows = np.cumsum(gaps if tighten else gaps[::-1]) + (free if tighten else 0)
    release = blows[-1] + (0.014 if tighten else free)
    t, _ = _clock(round((release + 0.135) * hz), hz)
    hiss, jet = _tool_noise(rng, len(t), hz, 0.00034)
    fast = np.clip((t - (free - 0.04 if tighten else blows[-1])) / 0.067, 0, 1)
    if tighten:
        fast = 1 - fast
    coast = np.maximum(0, t - release)
    rate = pitch * (87 + 237 * fast) * (1 - np.exp(-92 * t)) * np.exp(-21 * coast)
    angle = np.cumsum(rate * (1 + 0.034 * hiss)) * (tau / hz)
    vanes = 4 * angle + 0.32 * np.sin(angle) + 0.23 * hiss
    rotor = np.sin(vanes) + 0.35 * np.sin(2 * vanes) + 0.46 * np.sin(angle)
    air = (0.064 * hiss + 0.043 * jet) * (1 + 0.36 * np.sin(vanes))
    y = (air + (0.023 + 0.078 * fast) * rotor) * np.minimum(1, 160 * t) * np.exp(-36 * coast)
    y += 0.087 * jet * np.exp(-58 * abs(t - release))
    socket = _strike(rng, hz, pitch)
    anvil = _strike(rng, hz, pitch, True)
    y[: len(socket)] += 0.18 * socket
    for i, at in enumerate(blows):
        start = round(hz * at)
        count = min(len(socket), len(y) - start)
        load = i / (len(blows) - 1)
        strength = (0.27 + 0.26 * (load if tighten else 1 - load)) * rng.uniform(0.84, 1.1)
        head = rng.uniform(0.57, 0.82) * socket[:count] + 0.57 * anvil[:count]
        y[start : start + count] += strength * head
    return y


def _tool(rng, hz, name):
    """Generate a single tool movement, including the material it contacts."""
    if name in ("loosen", "tighten"):
        return _gun(rng, hz, name == "tighten")
    pitch = rng.uniform(0.89, 1.13)
    duration = 0.45 if name in ("lift", "pull", "scuff", "rubber", "hub") else 0.65
    t, _ = _clock(round(duration * hz), hz)
    y = np.zeros_like(t)

    def add(when, source, gain):
        at = round(when * hz)
        count = min(len(source), len(y) - at)
        y[at : at + count] += gain * source[:count]

    if name == "hub":
        # Solid contacts only. No air or rolling bed to synthesise.
        metal = _strike(rng, hz, pitch)
        add(0.003, _strike(rng, hz, pitch, True), 0.47)
        add(0.015, metal, 0.18)
        add(rng.uniform(0.061, 0.112), metal, 0.26)
        return y

    rough, air = _tool_noise(rng, len(t), hz, 0.0023)
    if name == "rubber":
        # A hollow carcass slap, then a scuff as the carrier sets it aside.
        flex = tau * pitch * (119 * t + 0.48 * (1 - np.exp(-80 * t)))
        slap = 0.48 * np.sin(flex) + 0.23 * np.sin(2.31 * flex) + 0.39 * rough
        y += slap * np.exp(-31 * t) * np.minimum(1, 320 * t)
        y += (0.073 * rough + 0.033 * air) * np.exp(-17 * abs(t - 0.093))
        return y * np.minimum(1, 1400 * t)
    if name == "scuff":
        # The carriers pivot on the apron and roll the new set into place.
        drag = np.maximum(0, np.sin(tau * 1.32 * pitch * t))
        y += (0.054 * rough + 0.019 * air) * drag**2 * (1 + 0.29 * np.sin(tau * 24 * t))
        y += 0.17 * rough * np.minimum(1, 220 * t) * np.exp(-34 * t)
        return y

    metal = _strike(rng, hz, pitch)
    mass = _strike(rng, hz, pitch, True)
    if name == "lift":
        # Saddle contacts the car, then the lever goes over centre.
        add(0.002, mass, 0.53)
        add(0.019, metal, 0.17)
        y += (0.12 * rough + 0.038 * air) * np.exp(-21 * abs(t - 0.094))
        lock = rng.uniform(0.125, 0.188)
        add(lock, mass, 0.38)
        add(lock + 0.012, metal, 0.23)
    elif name == "pull":
        # Short rub of the centre bore sliding along the spindle.
        add(0, metal, 0.19)
        add(0.026, mass, 0.18)
        y += (0.055 * rough + 0.029 * air) * np.exp(-17 * abs(t - 0.11))
    elif name == "lower":
        # Pawl, valve exhaust, then the sprung mass settling on four tyres.
        add(0, metal, 0.42)
        y += (0.12 * air + 0.06 * rough) * np.exp(-25 * abs(t - 0.046))
        u = np.maximum(0, t - 0.089)
        body = np.sin(tau * (62 * u + 0.67 * (1 - np.exp(-78 * u))))
        y += (0.88 * body + 0.49 * rough) * np.exp(-18 * u) * np.minimum(1, 270 * u)
        add(0.102, mass, 0.52)
        add(0.149, mass, 0.23)
        add(0.260, metal, 0.15)
    elif name in ("couple", "disconnect", "air"):
        add(0, metal, 0.59)
        add(0.064, mass, 0.45)
        duration = {"couple": 0.11, "disconnect": 0.24, "air": 0.36}[name]
        y += (
            (0.32 * air + 0.078 * rough)
            * np.minimum(1, t * 50)
            * np.exp(-23 * np.maximum(0, t - duration))
        )
    elif name == "ratchet":
        add(0, mass, 0.41)
        at = 0.037
        for j in range(rng.integers(9, 15)):
            add(at, metal, rng.uniform(0.11, 0.26) * (-1) ** j)
            at += rng.uniform(0.011, 0.022) + 0.001 * j
        add(at + 0.034, mass, 0.48)
        add(at + 0.076, metal, 0.22)
    elif name == "drawer":
        y += 0.108 * rough * np.sin(np.pi * np.minimum(1, t / 0.32))
        for j in range(8):
            add(rng.uniform(0.025, 0.28), metal, rng.uniform(0.06, 0.2))
        add(0.31, mass, 0.57)
        add(0.336, metal, 0.29)
    else:
        at = rng.uniform(0.003, 0.091)
        for _ in range(rng.integers(2, 4)):
            add(at, mass, rng.uniform(0.20, 0.43))
            add(at + 0.004, metal, rng.uniform(0.23, 0.56))
            at += rng.uniform(0.102, 0.198)
    return y * np.minimum(1, 1400 * t)


_ENTRY_DISTANCE, _ENTRY_SPEED, _ = entry_profile(ENTRY)


def _braking_89(progress, idle):
    # Catch first gear as the nose comes down. Use the DF-89's gear speeds
    # for the rev match and let the clutch disengage near walking speed.
    from .adelaide_1989 import Car1989

    remaining = ENTRY * (1 - progress)
    distance, speed, load = entry_profile(remaining)
    downshift = _ease((2.28 - remaining) / 0.16)
    blip = downshift * _ease((remaining - 1.96) / 0.14)
    second = Car1989.REDLINE_SPEED[2]
    first = Car1989.REDLINE_SPEED[1]
    geared = Car1989.REDLINE_RPM * speed * ((1 - downshift) / second + downshift / first)
    coupled = _ease((geared - idle) / 950)
    rpm = idle + (geared - idle) * coupled + 530 * blip
    gas = 0.04 + 0.22 * (1 - load) * _ease(speed / 21) + 0.42 * blip
    return (
        speed / _ENTRY_SPEED,
        -0.73 * distance / _ENTRY_DISTANCE,
        2 if downshift < 0.5 else 1,
        rpm,
        gas,
    )


_EXIT_DISTANCE, _EXIT_SPEED, _ = exit_profile(EXIT)
_LAUNCH_REVS = 2830


def _launch_89(progress, idle):
    """Follow the flare, clutch take-up and first gear change on the car clock."""
    from .adelaide_1989 import Car1989

    t = progress * EXIT
    distance, speed, load = exit_profile(t)
    shift = _ease((t - SHIFT_START) / (SHIFT_END - SHIFT_START))
    first, second = Car1989.REDLINE_SPEED[1], Car1989.REDLINE_SPEED[2]
    geared = Car1989.REDLINE_RPM * speed * ((1 - shift) / first + shift / second)
    # A short burst of slip as the rears light up. Slip dies earlier at
    # the tyres than at the clutch, which continues to feed torque in.
    flare = _ease(t / 0.15) - _ease((t - 0.15) / SPIN_TIME)
    free = idle + _LAUNCH_REVS + 1660 * flare - 1000 * _ease(t / 0.78)
    coupled = _ease((t - 0.99) / 0.58)
    rpm = free + (geared - free) * coupled
    gas = 0.46 + 0.48 * _ease(t / 0.30) - 0.55 * (1 - load) * _ease(t / 0.55)
    return speed / _EXIT_SPEED, 0.82 * distance / _EXIT_DISTANCE, 1 if shift < 0.5 else 2, rpm, gas


class _Lane:
    """Run the car's own engine with lane speed derived from the pit clock."""

    def __init__(self, number, spec):
        self.engine = Engine(3200 + number, spec)
        self.ignition = Ignition(3200 + number)
        self.rng = np.random.default_rng(870 + number)
        self.phase = 0.0
        self.level = None

    def render(self, state, focus, inside, n, hz, time, levels):
        self.state = state
        self.focus = focus
        p = min(1.0, max(0.0, state.progress))
        gear = 0
        rpm = 2020 + 74 * sin(time * 4.3 + state.number) + 51 * sin(7.1 * time)
        gas = 0.04
        move = pan = 0.0
        if state.phase == "in" and self.engine.atmospheric_89:
            move, pan, gear, rpm, gas = _braking_89(p, rpm)
        elif state.phase == "in":
            move = (1 - p) ** 1.12
            pan = -0.73 * move
            gear = 2 if p < 0.31 else 1
            blip = _ease((p - 0.298) / 0.05) * _ease((0.435 - p) / 0.087)
            gas += 0.41 * blip
            rpm += 4200 * move + 1930 * blip
        elif state.phase == "queue":
            pan = -0.58
            blip = max(0, sin(1.7 * time + state.number)) ** 14
            rpm += 810 * blip
            gas += 0.17 * blip
        elif state.phase == "service" and state.wait and 0 <= state.service_age < 0.75:
            u = state.service_age / 0.75
            pan = -0.58 * (1 - _ease(u))
            move = 0.21 * sin(np.pi * u)
            rpm += move * 4400
            gas += move
        elif state.phase == "service" and p > 0 and state.service_age > 0 and not state.repair:
            # Pick up the throttle as the signal turns. Use the remaining
            # time of the whole stop so a subsequent fuel job holds the car.
            remaining = state.service_age * (1 - p) / p
            ready = _ease((0.43 - remaining) / 0.34)
            if state.fuel is not None:
                ready *= _ease((state.fuel - 0.92) / 0.08)
            rpm += (_LAUNCH_REVS if self.engine.atmospheric_89 else 1190) * ready
            gas += (0.42 if self.engine.atmospheric_89 else 0.24) * ready
        elif state.phase == "out" and self.engine.atmospheric_89:
            move, pan, gear, rpm, gas = _launch_89(p, rpm)
        elif state.phase == "out":
            gear = 1 if p < 0.61 else 2
            move = p**0.74
            pan = 0.82 * move
            # Initial flare, clutch bite, then the first upshift under load.
            rpm += 1190 + 1010 * _ease(p / 0.07) - 690 * _ease((p - 0.07) / 0.079)
            rpm += 5290 * p - 1940 * _ease((p - 0.61) / 0.032)
            gas = 0.35 + 0.58 * _ease(p * 5)
        elif state.phase == "merge":
            pan = 0.8
            rpm += 1270
        # A pit stop leaves the actual car parked at the timing line.
        # This engine never writes its synthetic revs back into that car.
        rpm = rpm_for(self.engine.spec, rpm)
        proxy = SimpleNamespace(gear=gear, rpm=rpm, _shift_time=0.0)
        cue = None
        if state.phase == "service" and state.repair in ("Engine", *ENGINE_JOBS, *IGNITION_JOBS):
            restart = state.repair_age - (REPAIR_TIME[state.repair] - START_TIME)
            cue = Switch(state.repair_age, off=True) if restart < 0 else Switch(restart)
        mic = "cockpit" if inside and focus else "chase"
        self.engine.df89_exterior = self.engine.atmospheric_89 and mic != "cockpit"
        layers, effects, running = self.ignition.render(
            self.engine, proxy, gas, cue, levels, mic, n, hz
        )
        a, b, intake, case = layers
        # Retain the distinct exhaust banks at the open pit wall. The
        # driver's microphone hears more airbox and valve train instead.
        if self.engine.atmospheric_89:
            # Match the bank balance on track, including the mono fold-down.
            exhaust = self.engine.exhaust_1989(a, b)
        else:
            exhaust = a * 0.56 + b * 0.44
        if mic == "cockpit":
            tone = COCKPIT_ENGINE_GAIN * (0.65 * exhaust + 0.46 * intake + 0.33 * case)
        else:
            spread = 0.13 * (a - b) * (1 - abs(pan))
            tone = 0.84 * exhaust + 0.28 * intake + 0.30 * case + np.stack((spread, -spread))
        t, fade = _clock(n, hz)
        lane, air = _noise(self.rng, n, hz, 0.0013)
        crank = self.phase + tau * (rpm / 60 * 10.7) * t
        self.phase = (self.phase + tau * (rpm / 60 * 10.7) * n / hz) % tau
        tone += move * (0.091 * lane + 0.027 * air + 0.029 * np.sin(crank + 0.19 * lane))
        if inside and focus:
            pan = 0.0
        gain = (0.75 if inside else 0.62) if focus else 0.25
        # Ease down to idle continuously across the entry/service boundary.
        gain *= (1 - 0.48 * abs(pan)) * (0.84 + 0.16 * _ease(move * 4))
        if self.engine.atmospheric_89:
            # Leave room for the wheel guns at idle. Open back up with
            # the first throttle flare, before the clutch takes up.
            gain *= 0.63 + 0.34 * _ease(max(move * 4, (gas - 0.04) * 3))
        target = np.asarray((gain * (1 - pan), gain * (1 + pan)), dtype="f")
        if self.level is None:
            self.level = target
        ramp = self.level[:, None] + (target - self.level)[:, None] * fade
        self.level = target
        if self.engine.turbo is not None:
            # Keep the compressor at the car, including on a shared stop.
            tone = tone + np.asarray(self.engine.turbo.mix(levels, mic))
        return ramp * (running * tone + effects)


class PitAudio:
    """Separate control-clock work cues from the audio-clock synthesis."""

    def __init__(self):
        self.rng = np.random.default_rng(196705)
        self.shop = np.random.default_rng(196703)
        self.last = {}
        self.engines = {}
        self.passer = None
        self.pass_level = np.zeros((2, 1), dtype="f")
        self.cues = []
        self.tails = []
        self.elapsed = 0.0
        self.next_tool = 0.21
        self.shop_tool = None
        self.pump = 0.0
        self.gains = None
        self.echo = None

    def observe(self, states):
        """Collect threshold crossings once, even with a full SDL queue."""
        current = {}
        for s in states:
            key = (s.number, s.key)
            current[key] = s
            old = self.last.get(key)
            if s.phase != "service":
                continue
            was_servicing = old is not None and old.phase == "service"
            if s.jam:
                previous = old.jam if was_servicing else None
                start = previous.progress if previous and previous.phase == s.jam.phase else (
                    0 if old else s.jam.progress
                )
                pan = -0.48 if s.jam.corner.endswith("L") else 0.48
                for marker, tool in _JAM_CUES.get(s.jam.phase, ()):
                    if start < marker <= s.jam.progress:
                        self.cues.append((1, tool, pan))
            # A restored checkpoint or newly selected car starts at its
            # present task. Never play all earlier actions on first sight.
            for name, events, layer in (("tyre", _WHEELS, 1), ("fuel", _FUEL, 2)):
                now = _job_progress(s, name)
                if now is None or now <= 0 or (name == "fuel" and s.added <= 0):
                    continue
                prev = _job_progress(old, name) if was_servicing else None
                if prev is None or now < prev:
                    prev = 0 if old and not was_servicing else now - 0.006
                for marker, tool, pan in events:
                    if prev < marker <= now:
                        self.cues.append((layer, tool, pan))
            if s.repair:
                tools, pan, period = _REPAIRS[s.repair]
                age = s.repair_age
                start = (
                    old.repair_age
                    if was_servicing and old.repair == s.repair
                    else (-0.01 if old else age - 0.05)
                )
                step = int((age - 0.12) // period)
                if (start - 0.12) // period < step:
                    self.cues.append((2, tools[step % len(tools)], pan))
        self.last = current

    def _add(self, layer, y, pan, gain=1.0, delay=0):
        self.tails.append((layer, y, gain * (1 - pan), gain * (1 + pan), delay))

    def _garage(self, n, hz, t):
        # A belt-driven compressor cuts in and out behind the workbench.
        # The ventilation fan keeps turning even between jobs.
        rotor = tau * (24.4 * t + 0.042 * np.sin(tau * 0.8 * t))
        fan = tau * (48 * t + 0.15 * np.sin(tau * 0.27 * t))
        cycle = np.clip(0.55 + 2.7 * np.sin(0.57 * t + 0.2), 0, 1)
        bed = 0.037 * np.sin(fan) + 0.025 * np.sin(3 * fan) + 0.012 * np.sin(5 * fan)
        bed += cycle * (
            0.045 * np.sin(2 * rotor) + 0.033 * np.sin(5 * rotor) + 0.024 * np.sin(7 * rotor)
        )
        room = np.empty((2, n), dtype=np.float32)
        for ear in range(2):
            draft, air = _noise(self.shop, n, hz, 0.0017)
            room[ear] = bed + (0.025 + cycle * 0.016) * draft + 0.01 * air
        while self.next_tool < self.elapsed + n / hz:
            delay = max(0, round((self.next_tool - self.elapsed) * hz))
            choices = ("drawer", "ratchet", "air", "tap")
            kind = self.shop.choice([x for x in choices if x != self.shop_tool])
            self.shop_tool = kind
            self._add(
                3,
                _tool(self.shop, hz, kind),
                self.shop.uniform(-0.72, 0.72),
                0.46 if kind == "air" else 0.64,
                delay,
            )
            self.next_tool += self.shop.uniform(0.83, 2.19)
        return room

    def _refuel(self, n, hz, t, fade):
        # The nozzle and hose only move during a scheduled fill, after the
        # last wheel has been fitted. A pulsing pump drives the liquid flow.
        target = 0.0
        for s in self.last.values():
            if s.phase == "service" and s.fuel is not None and s.added > 0:
                target = _ease((s.fuel - 0.04) * 12) * _ease((0.96 - s.fuel) * 12)
        if not (target or self.pump):
            return 0.0
        flow = self.pump + (target - self.pump) * fade
        self.pump = target
        deep, bubbles = _noise(self.rng, n, hz, 0.0024)
        beat = tau * (11.7 * t + 0.034 * np.sin(22 * t))
        wave = (0.095 * deep + 0.036 * bubbles) * (
            0.82 + 0.27 * np.sin(beat) + 0.17 * np.sin(2.1 * beat) + 0.14 * np.sin(24 * t)
        )
        wave += 0.055 * np.sin(beat * 5) + 0.033 * np.sin(beat * 10 + 0.34 * deep)
        wave += 0.041 * np.sin(beat * 26 + 0.59 * deep)
        return (wave * flow)[None, :] * np.array([[1.23], [0.79]], dtype="f")

    @staticmethod
    def _pass_tone(engine, car, n, hz, levels):
        radial = car.speed * car.offset / sqrt(car.offset**2 + 100)
        # The passing car is still under race physics, even when the
        # listener is following the virtual lane's separate clock.
        proxy = SimpleNamespace(
            gear=car.gear,
            rpm=rpm_for(engine.spec, car.rpm),
            _shift_time=0.0,
            turbo_reading=car.turbo_reading,
        )
        engine.df89_exterior = engine.atmospheric_89
        a, b, intake, case = engine.render(
            proxy, 0.91, n, hz, pitch=343 / (343 + radial)
        )
        if engine.df89_exterior:
            tone = 0.75 * engine.exhaust_1989(a, b) + 0.16 * intake + 0.14 * case
        else:
            tone = 0.44 * a + 0.39 * b + 0.16 * intake
        if engine.turbo is not None:
            # The entire passing car shares the same pan, fade and Doppler.
            left, right = engine.turbo.mix(levels, "trackside")
            tone += 0.5 * (left + right)
        return tone

    def _passing(self, focus, inside, n, hz, fade, levels):
        """The straight is about ten metres beyond the listener at the box."""
        car = focus.passing if focus else None
        spec = for_number(car.number, focus.team_engine, focus.grid_engines) if car else None
        outgoing = 0.0
        if self.passer:
            engine, previous = self.passer
            if not car or previous.number != car.number or engine.spec != spec:
                # The nearest car can change at full volume in a pack.
                # Let the previous engine finish its waveform as the next arrives.
                tail = self._pass_tone(engine, previous, n, hz, levels)
                outgoing = self.pass_level * (1 - fade) * tail
                self.passer = None
                self.pass_level.fill(0)
        if car is None:
            return outgoing
        engine = self.passer[0] if self.passer else Engine(7300 + car.number, spec)
        self.passer = engine, car
        offset = car.offset
        pan = 0.93 * offset / sqrt(offset**2 + 100)
        gain = 0.60 * _ease((75 - abs(offset)) / 18) / (1 + (offset / 18) ** 2)
        if engine.atmospheric_89:
            # Pan also tracks the sightline to the rear-facing pipes. Put
            # their projection in the gain ramp so it changes continuously.
            gain *= 0.90 + 0.34 * pan
        if inside:
            gain *= 0.65
        target = gain * np.array([[1 - pan], [1 + pan]], dtype="f")
        ramp = self.pass_level + (target - self.pass_level) * fade
        self.pass_level = target
        return outgoing + ramp * self._pass_tone(engine, car, n, hz, levels)

    def mix(self, output, levels, hz, inside=False, bench=False):
        n = len(output)
        t, fade = _clock(n, hz)
        clock = t + self.elapsed
        layers = np.zeros((4, 2, n), dtype=np.float32)
        active = {}
        for i, (key, s) in enumerate(self.last.items()):
            if s.phase == "garage":
                continue
            spec = for_number(s.number, s.team_engine, s.grid_engines)
            voice = self.engines.get(key)
            if voice is None or voice.engine.spec != spec:
                voice = _Lane(s.number, spec)
            active[key] = voice
            layers[0] += voice.render(s, i == 0, inside, n, hz, self.elapsed, levels)
        # A departing team-mate (or the last release in the lab) can drop
        # out at full revs. Let that voice run down across the next block.
        for key, voice in self.engines.items():
            if key not in active:
                layers[0] += (1 - fade) * voice.render(
                    voice.state, voice.focus, inside, n, hz, self.elapsed, levels
                )
        focus = next(iter(self.last.values()), None)
        layers[0] += self._passing(focus, inside, n, hz, fade, levels)
        self.engines = active
        layers[3] = self._garage(n, hz, clock)
        layers[2] += self._refuel(n, hz, clock, fade)
        # Spread simultaneous cues within one block on fast forward.
        for i, (layer, tool, pan) in enumerate(self.cues):
            # The far pair sits just inside the near pair in the stereo image.
            gain = 0.76 if layer == 1 and pan in (_FAR_FRONT, _FAR_REAR) else 1.0
            self._add(layer, _tool(self.rng, hz, tool), pan, gain, delay=i * n // len(self.cues))
        self.cues.clear()
        keep = []
        for layer, y, l, r, delay in self.tails:
            if delay >= n:
                keep.append((layer, y, l, r, delay - n))
                continue
            count = min(n - delay, len(y))
            layers[layer, 0, delay : delay + count] += y[:count] * l
            layers[layer, 1, delay : delay + count] += y[:count] * r
            if count < len(y):
                keep.append((layer, y[count:], l, r, 0))
        self.tails = keep
        # The driver's head is close to the intake but further from the tools.
        if inside:
            layers[1:3] *= 0.64
        if active:
            layers[3] *= 0.20
        elif not bench:
            layers[3] *= 0.62
        gains = tuple(levels[k] for k in LAYERS)
        mix = np.zeros((2, n), dtype="f")
        for i, stem in enumerate(layers):
            gain = gains[i]
            if self.gains is not None and self.gains[i] != gain:
                gain = self.gains[i] + (gain - self.gains[i]) * fade
            mix += gain * stem
        self.gains = gains
        # The back wall and the open side of the box return different early
        # reflections. Offset the ears so a centred engine still has width.
        size = round(hz * 0.080)
        if self.echo is None:
            self.echo = np.zeros((2, size), dtype="f")
        history = np.concatenate((self.echo, mix), axis=1)
        self.echo = history[:, -size:].copy()
        for left, right, gain in (
            (0.011, 0.014, 0.20),
            (0.033, 0.027, 0.14),
            (0.047, 0.056, 0.095),
            (0.076, 0.069, 0.055),
        ):
            for ear, seconds in enumerate((left, right)):
                start = size - round(seconds * hz)
                mix[ear] += gain * history[1 - ear, start : start + n]
        output += mix.T
        self.elapsed += n / hz
