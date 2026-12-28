"""Stereo effects mix for SIGMA's post-race return. Run from the project root.

The car follows exactly the same speed curve as the filmed axles. All sources
are either the project's DF-89 sounds or foley synthesised for this shot.
"""

import sys
import wave
from math import sin, tau
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from downforce.adelaide_1989 import Car1989
from downforce.drivetrain_audio import Transmission
from downforce.engine_audio import Engine
from downforce.engine_specs import DF89
from downforce.ignition_audio import Ignition, Switch
from downforce.pit_audio import _strike, _tool, _tool_noise
from tools.sigma_departure_audio import BUILD, HZ, ease, read, samples
from tools.sigma_home_path import OFF, STOP, route
from tools.sigma_mix import read as resample

DURATION = 15.5
N = samples(DURATION)
T = np.arange(N) / HZ
V = np.interp(T, route()[0], route()[2])
ROOM = ease(T, 6.68, 8.31)[:, None]


def curve(t, *points):
    return np.interp(t, *zip(*points))


def pan(x):
    return np.sqrt(np.stack((1 - x, 1 + x), axis=-1))


def blur(x, width):
    kernel = np.hanning(width)
    return np.convolve(x, kernel / kernel.sum(), mode="same")


def commands(t):
    """Throttle lift, second to first, slipping clutch in the turn, neutral."""
    speed = V[samples(t)]
    shift = 0.94
    gear = 2 if t < shift else int(t < 9.54)
    ratio = Car1989.REDLINE_SPEED
    lower = ease(t, shift - 0.045, shift + 0.145)
    synced = DF89.redline * speed * ((1 - lower) / ratio[2] + lower / ratio[1])
    match = ease(t, shift, shift + 0.159) - ease(t, shift + 0.159, shift + 0.41)
    takeup = ease(t, 2.29, 2.93)
    toe = ease(t, 3.28, 3.65) - ease(t, 3.76, 4.54)
    roll = ease(t, 5.36, 5.64) - ease(t, 5.67, 6.21)
    creep = ease(t, 7.39, 7.71) - ease(t, 7.78, 8.29)
    idle = DF89.idle + 53 * sin(15 * t) + 49 * sin(24 * t) + 37 * sin(6 * t)
    idle += (
        331 * toe
        + 440 * roll
        + 255 * creep
        - 116 * ease(t, 8.45, 9.34) * (1 - ease(t, 9.43, 9.81))
    )
    rpm = (1 - takeup) * synced + takeup * idle + 692 * match
    gas = (
        0.039
        + 0.21 * (1 - ease(t, 0.05, 0.38))
        + 0.46 * match
        + 0.138 * toe
        + 0.17 * roll
        + 0.10 * creep
    )
    car = SimpleNamespace(
        rpm=rpm, speed=speed, gear=gear, _shift_time=0.0, REDLINE_SPEED=ratio
    )
    return car, gas


def car_audio():
    """One continuous crank clock through the last compression stroke."""
    engine = Engine(3207, DF89)
    engine.df89_exterior = True
    box = Transmission(3207)
    ignition = Ignition(3207)
    wear = SimpleNamespace(clutch=0.0)
    step = HZ // 100
    sound = []
    for i in range(0, N, step):
        t = i / HZ
        source, gas = commands(t)
        off = Switch(t - OFF, off=True) if t >= OFF else None
        pitch = 1 + source.speed / 345 * (1 - ease(t, 2.38, 2.99))
        pipes, coast, power = ignition.render(
            engine, source, gas, off, {}, "chase", step, HZ, pitch=pitch
        )
        a, b, inlet, case = pipes
        whine, clutch, diff = box.render(source, gas, None, wear, pitch, step, HZ)
        motor = engine.exhaust_1989(a, b) * 0.8 + inlet * 0.37 + case * 0.29
        drive = 0.59 * whine + 0.44 * clutch + 0.29 * diff
        spread = 0.105 * (a - b)
        mix = (motor + drive + np.stack([spread, -spread])) * power + coast
        sound.append(mix.T)
    # The lens outside is far away, the engine opens up into the close shot.
    x = np.concatenate(sound)
    muffled = np.stack([blur(c, 23) for c in x.T], axis=1)
    amount = (
        0.87 * (1 - ease(T, 0, 2.96))
        + 0.28 * (ease(T, 4.58, 4.79) - ease(T, 7.64, 8.15))
    )[:, None]
    x += (muffled - x) * amount
    gain = curve(
        T,
        (0, 0.115),
        (0.72, 0.18),
        (0.96, 0.195),
        (1.22, 0.185),
        (2.37, 0.322),
        (2.84, 0.36),
        (2.93, 0.397),
        (3.66, 0.37),
        (4.53, 0.42),
        (4.76, 0.265),
        (6.22, 0.305),
        (7.68, 0.33),
        (7.96, 0.353),
        (9.64, 0.372),
        (10.645, 0.368),
        (10.68, 0.506),
        (11.38, 0.591),
        (11.58, 0.48),
        (14.1, 0.392),
    )
    pos = curve(
        T,
        (0, -0.08),
        (2.71, 0.09),
        (2.98, -0.12),
        (4.58, -0.12),
        (4.77, -0.26),
        (6.2, 0.055),
        (7.61, 0.18),
        (7.84, -0.12),
        (10.6, 0.05),
        (11.22, 0.18),
    )
    return x * gain[:, None] * pan(pos)


def crowd():
    """Let the crowd carry the cut to the garage as the engine goes quiet."""
    folder = ROOT / "build/crowd_audio"

    def track(name, offset):
        return read(folder / (name + ".wav"))[samples(offset) : samples(offset) + N]

    crowd = track("murmur", 4.1) * 0.37 + track("ambience", 3.68) * 0.186
    voices = track("cheers", 6.15) * 0.32 + track("claps", 6.16) * 0.62
    crowd += voices
    level = curve(
        T,
        (0, 1.1),
        (2.79, 0.84),
        (3, 0.61),
        (4.64, 0.66),
        (4.91, 0.81),
        (7.33, 0.71),
        (8.3, 0.37),
        (10.74, 0.38),
        (11.26, 0.57),
        (12.33, 0.51),
        (13.54, 0.71),
        (14.44, 0.91),
    )
    distant = np.stack([blur(c, 31) for c in crowd.T], axis=1)
    out = (crowd + 0.57 * ROOM * (distant - crowd)) * level[:, None]
    # Another finisher is still on the far side of the pit wall.
    other = resample(ROOT / "tmp/df89-promo-audio/DF-89 - Solo fly-by.wav")
    for at, rate, strength in ((2.69, 0.82, 0.073), (7.85, 0.99, 0.047)):
        i = samples(at)
        indices = np.arange(0, len(other) - 1, rate)
        src = np.interp(indices, np.arange(len(other)), other.mean(axis=1))
        y = blur(src, 27)
        y *= strength / np.max(abs(y))
        y *= np.minimum(1, np.arange(len(y)) / 3000) * np.minimum(
            1, np.arange(len(y))[::-1] / 3000
        )
        out[i : i + len(y)] += y[:, None] * pan(np.linspace(-0.67, 0.67, len(y)))
    return out


def breath(rng, duration):
    # Unvoiced breath with a wide air band around the throat resonances.
    n = samples(duration)
    u = np.linspace(0, 1, n)
    y = np.zeros(n)
    for f, drop, spread, volume in [
        (720, 172, 536, 0.8),
        (1510, 204, 744, 0.53),
        (2750, 194, 1050, 0.4),
        (4750, 340, 1770, 0.207),
    ]:
        phase = tau * np.cumsum(f - drop * ease(u, 0.12, 0.93)) / HZ
        width = 2 * round(HZ / spread) + 1
        for theta in (0, np.pi / 2):
            y += (
                volume
                * blur(rng.standard_normal(n), width)
                * np.sqrt(width)
                * np.sin(phase + theta)
            )
    y += 0.18 * rng.standard_normal(n)
    ends = ease(u, 0, 0.139) * (1 - ease(u, 0.211, 1))
    flutter = np.interp(u, np.linspace(0, 1, 28), rng.uniform(0.82, 1, 28))
    return y * ends * flutter


def effects():
    rng = np.random.default_rng(198907)
    out = np.zeros((N, 2))

    def put(at, signal, level, x=0):
        i = samples(at)
        out[i : i + len(signal)] += (signal * (level / abs(signal).max()))[
            :, None
        ] * pan(x)

    def tap(at, level, tune, x=0, heavy=True):
        src = _strike(rng, HZ, tune, heavy)
        put(at, src * np.exp(-np.arange(len(src)) / (HZ * 0.038)), level, x)

    def brush(at, length, level, x, bright=0.16):
        n = samples(length)
        u = np.linspace(0, 1, n)
        body, fine = _tool_noise(rng, n, HZ, 0.00136)
        amp = np.interp(u, np.linspace(0, 1, 15), rng.uniform(0.38, 1, 15))
        put(at, (body + bright * fine) * amp * np.sin(np.pi * u) ** 1.34, level, x)

    for c in range(2):
        lo, hi = _tool_noise(rng, N, HZ, 0.004)
        noise = lo + 0.154 * hi
        out[:, c] += noise * (
            0.015 * np.sqrt(V / 15.7)
            + 0.0048 * (ease(T, 3.3, 4.56) - ease(T, 6.04, 6.94))
        )
    # Axles run over the drain followed by a tiny metallic rebound.
    for at, x, gain in ((7.105, 0.12, 0.184), (7.95, -0.12, 0.228)):
        put(at - 0.024, _tool(rng, HZ, "rubber"), gain, x)
        tap(at + 0.005, gain * 0.53, 1.48, x)
        tap(at + 0.032, gain * 0.37, 0.76, -x, False)
        tap(at + 0.077, gain * 0.29, 1.11, x)
    # Brake pressure comes off at rest, gear lever and master switch settle.
    u = np.linspace(0, 1, samples(0.51))
    phase = tau / HZ * np.cumsum(1002 + 83 * np.sin(16 * u) - 320 * u)
    noise = blur(rng.standard_normal(len(u)), 27)
    put(
        STOP - 0.54,
        (np.sin(phase) + 0.53 * np.sin(phase * 2.34) + noise)
        * np.sin(np.pi * u) ** 1.4,
        0.019,
        -0.25,
    )
    tap(STOP - 0.055, 0.107, 0.79, -0.02)
    tap(OFF - 0.019, 0.138, 1.41, -0.11, False)
    tap(OFF + 0.003, 0.137, 1.35, -0.11)
    # Helmet movement, fingers at the seal, two visor detents and fabric.
    brush(11.25, 0.48, 0.079, 0.09)
    tap(11.765, 0.195, 1.54, -0.08)
    tap(11.786, 0.117, 1.25, -0.08, False)
    brush(11.805, 0.383, 0.087, -0.09, 0.41)
    tap(12.217, 0.093, 1.84, -0.1, False)
    tap(12.25, 0.249, 1.23, -0.11)
    tap(12.268, 0.134, 1.12, -0.11, False)
    brush(12.42, 0.34, 0.069, -0.18)
    put(12.397, breath(rng, 0.846), 0.087, 0.03)
    brush(13.118, 0.317, 0.049, 0.05)
    return out


def reflections(source):
    """Stereo early reflections, then the diffuse tail inside the open bay."""
    rng = np.random.default_rng(897)
    wet = np.zeros_like(source)
    for dt, level in (
        (0.0247, 0.133),
        (0.037, 0.093),
        (0.063, 0.047),
        (0.096, 0.042),
        (0.124, 0.027),
    ):
        k = samples(dt)
        wet[k:] += source[:-k, ::-1] * level * (1 - 0.8 * ROOM[k:])
    for dt, level in (
        (0.009, 0.107),
        (0.0134, 0.195),
        (0.018, 0.118),
        (0.0242, 0.093),
        (0.0317, 0.077),
        (0.042, 0.054),
    ):
        k = samples(dt)
        wet[k:] += source[:-k, ::-1] * level * ROOM[k:]
    dry = (source * ROOM).mean(axis=1)
    t = np.arange(samples(0.42)) / HZ
    nfft = 1 << (N + len(t) - 1).bit_length()
    x = np.fft.rfft(dry, nfft)
    for c in range(2):
        ir = (
            blur(rng.standard_normal(len(t)), 15)
            * ease(t, 0.026, 0.058)
            * np.exp(-t * 17)
        )
        ir = ir * (0.118 / np.linalg.norm(ir))
        wet[:, c] += np.fft.irfft(x * np.fft.rfft(ir, nfft), nfft)[:N]
    return wet


def mix():
    dry = car_audio() + effects()
    bus = dry + reflections(dry) + crowd()
    bus *= (ease(T, 0, 0.045) * (1 - ease(T, 14.935, DURATION)))[:, None]
    mask = abs(bus) > 0.63
    bus[mask] = np.sign(bus[mask]) * (
        0.63 + 0.24 * np.tanh((abs(bus[mask]) - 0.63) / 0.24)
    )
    assert np.isfinite(bus).all() and np.max(abs(bus)) < 0.9
    for a, b in (
        (0, 2.85),
        (2.85, 4.65),
        (4.65, 7.75),
        (7.75, 10.65),
        (10.65, 11.7),
        (11.7, 13.5),
        (13.5, DURATION),
    ):
        y = bus[samples(a) : samples(b)]
        print(
            a,
            b,
            "RMS and peak dBFS",
            np.round(20 * np.log10([y.std(), abs(y).max()]), 1),
        )
    with wave.open(str(BUILD / "home.wav"), "wb") as f:
        f.setparams((2, 2, HZ, N, "NONE", "not compressed"))
        f.writeframes(np.rint(bus * 32768).astype("<i2").tobytes())


if __name__ == "__main__":
    mix()
