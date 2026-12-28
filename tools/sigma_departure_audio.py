"""Cut helmet foley and the running DF-89 into the existing Taking the wheel mix.

Run with the DOWNFORCE interpreter. The picture and the original stereo print
are left intact. Timings below use seconds measured from the first film frame.
"""

import sys
import wave
from math import sin
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.adelaide_1989 import Car1989
from downforce.drivetrain_audio import Transmission
from downforce.engine_audio import Engine
from downforce.engine_specs import DF89
from downforce.ignition_audio import ENGAGE, Ignition, Switch, catch_time
from downforce.pit_audio import _strike, _tool, _tool_noise

BUILD = ROOT / "build/sigma_entry"
HZ = 44100
END = 24
FIRE = 18.04
N = HZ * END


def samples(s):
    return round(s * HZ)


def read(path):
    with wave.open(str(path), "rb") as src:
        assert (src.getframerate(), src.getnchannels(), src.getsampwidth()) == (
            HZ,
            2,
            2,
        )
        return (
            np.frombuffer(src.readframes(src.getnframes()), "<i2").reshape(-1, 2)
            / 32768
        )


def ease(t, start, finish):
    x = np.clip((t - start) / (finish - start), 0, 1)
    return x * x * (3 - 2 * x)


def pit_bed():
    """Resume the original crowd recordings under the closing fade."""
    original = read(BUILD / "sync.wav")
    assert len(original) == samples(12.5)
    start = len(original) - samples(0.37)
    calibration = slice(samples(11.98), start)
    bus = np.zeros((N, 2))
    bus[: len(original)] = original
    beds = []
    for name, offset in (("murmur", 4), ("ambience", 10)):
        src = read(ROOT / f"build/crowd_audio/{name}.wav")
        # Return to an earlier passage through a 0.7 s equal-power overlap.
        bed = np.roll(src, -samples(offset), axis=0)
        s = samples(24 - offset - 1)
        stop = s + samples(0.7)
        k = ease(np.linspace(0, 1, stop - s), 0, 1)[:, None]
        tail = src[samples(2) : samples(2) + N - s]
        bed[s:stop] = bed[s:stop] * np.sqrt(1 - k) + tail[: len(k)] * np.sqrt(k)
        bed[stop:] = tail[len(k) :]
        beds.append(bed)
    t = np.arange(start, N) / HZ
    bridge = np.minimum(1, (t - t[0]) / (12.5 - t[0]))
    bridge *= 1 - 0.34 * ease(t, 17.24, 18.38)
    for c in range(2):
        mat = np.column_stack([x[:, c] for x in beds])
        coeff = np.linalg.lstsq(mat[calibration], original[calibration, c], rcond=None)[
            0
        ]
        bus[start:, c] += (mat[start:] @ coeff) * bridge
    return bus


def helmet_track():
    """Rubber trim, textile movement, strap latch and the visor's two detents."""
    rng = np.random.default_rng(8917)
    out = np.zeros((N, 2))

    def place(at, signal, peak, pan=0):
        i = samples(at)
        scale = peak / np.max(abs(signal))
        out[i : i + len(signal)] += (
            signal[:, None] * scale * np.sqrt([1 - pan, 1 + pan])
        )

    def tap(at, peak, pitch, heavy, pan=0):
        y = _strike(rng, HZ, pitch, heavy)
        place(at, y * np.exp(-np.arange(len(y)) / (HZ * 0.026)), peak, pan)

    def brush(at, duration, peak, pan=0, hard=False):
        # Light movement grazes the padded opening. The taut webbing and
        # the visor track have a narrower attack and a brighter scrape.
        n = samples(duration)
        x = np.linspace(0, 1, n)
        lo, hi = _tool_noise(rng, n, HZ, 0.00058 if hard else 0.0016)
        cloth = lo + (0.46 if hard else 0.19) * hi
        env = np.interp(x, np.linspace(0, 1, 19), rng.uniform(0.36, 1, 19))
        place(at, cloth * env * np.sin(np.pi * x) ** 1.35, peak, pan)

    brush(12.71, 0.37, 0.072, 0.15)
    tap(13.315, 0.154, 1.2, True, 0.18)
    brush(13.315, 0.25, 0.109, 0.18, True)
    brush(13.85, 0.42, 0.065, 0.07)
    brush(14.51, 0.61, 0.135, -0.10)
    place(14.95, _tool(rng, HZ, "rubber"), 0.186, -0.11)
    brush(15.30, 0.32, 0.102, -0.05, True)
    tap(15.596, 0.164, 1.39, False)
    tap(15.618, 0.365, 1.42, True)
    tap(15.628, 0.195, 1.12, False)
    brush(15.742, 0.24, 0.071)
    tap(16.108, 0.096, 1.68, True)
    brush(16.094, 0.256, 0.102, -0.06, True)
    tap(16.337, 0.266, 1.19, True)
    tap(16.354, 0.136, 0.87, False)
    brush(16.57, 0.36, 0.087, -0.03)
    place(16.918, _tool(rng, HZ, "rubber"), 0.138, -0.17)
    tap(16.971, 0.087, 1.26, True, 0.12)
    return out


def controls(t):
    """A free blip, clutch bite, then the 1989 first-gear road speed."""
    speed = 16 * min(1.0, max(0.0, (t - 19.8) / 3.9))
    road = DF89.redline * speed / Car1989.REDLINE_SPEED[1]
    idle = DF89.idle + 58 * sin(t * 14) + 44 * sin(t * 19)
    blip = ease(t, 18.72, 18.96) * (1 - ease(t, 18.96, 19.45))
    gas = 0.045 + 0.71 * (ease(t, 18.70, 18.84) - ease(t, 18.87, 19.05))
    open_up = ease(t, 19.60, 19.96)
    settle = ease(t, 20.01, 20.83)
    gas += 0.54 * open_up - 0.27 * settle + 0.24 * ease(t, 21.05, 22.34)
    free = idle + 4570 * blip + 3090 * open_up - 2110 * settle
    rpm = free + (road - free) * ease(t, 21.32, 22.26)
    source = SimpleNamespace(
        rpm=rpm,
        gear=int(t >= 19.48),
        speed=speed,
        _shift_time=0.0,
        REDLINE_SPEED=Car1989.REDLINE_SPEED,
    )
    return source, gas


def motor():
    """One continuous crank phase, exhaust pair, valve train and transaxle."""
    engine = Engine(3207, DF89)
    engine.df89_exterior = True
    ignition = Ignition(3207)
    box = Transmission(3207)
    condition = SimpleNamespace(clutch=0.0)
    age_at_fire = catch_time(DF89)
    start = FIRE - age_at_fire
    frames = HZ // 100
    parts = []
    for i in range(samples(END - start) // frames + 2):
        age = i * frames / HZ
        t = start + age
        source, gas = controls(t)
        cue = Switch(age) if t < 18.68 else None
        pitch = 1 - 0.037 * ease(t, 21.73, 22.6)
        pipes, starter, run = ignition.render(
            engine, source, gas, cue, {}, "chase", frames, HZ, pitch=pitch
        )
        a, b, intake, case = pipes
        trans, clutch, diff = box.render(
            source, gas, None, condition, pitch, frames, HZ
        )
        exhaust = engine.exhaust_1989(a, b)
        core = 0.79 * exhaust + 0.37 * intake + 0.29 * case
        drive = 0.63 * trans + 0.52 * clutch + 0.31 * diff
        spread = 0.1 * (a - b)
        parts.append((run * (core + np.stack([spread, -spread]) + drive) + starter).T)

    # The relay and flywheel are keyed to picture. Once the engine fires
    # the running voice stays at the original sampling rate throughout.
    sound = np.concatenate(parts)
    i = samples(17.1)
    t = np.arange(i, N) / HZ
    index = (
        np.interp(
            t,
            [17.1, 17.15, 17.38, FIRE, END],
            [0, 0.048, ENGAGE, age_at_fire, END - start],
        )
        * HZ
    )
    beds = np.column_stack(
        [np.interp(index, np.arange(len(row)), row) for row in sound.T]
    )
    # Match the lens changes and recede towards the exit. The case sits
    # behind her left shoulder until we cut to the trackside camera.
    gain = np.interp(
        t,
        [
            17.1,
            17.23,
            17.38,
            18.02,
            18.13,
            18.54,
            18.84,
            19.08,
            19.35,
            19.54,
            19.65,
            20.0,
            20.78,
            21.51,
            22.08,
            22.19,
            23.0,
            23.59,
            24.0,
        ],
        [
            0.46,
            0.60,
            0.70,
            0.74,
            0.415,
            0.43,
            0.33,
            0.30,
            0.41,
            0.41,
            0.315,
            0.29,
            0.32,
            0.33,
            0.295,
            0.215,
            0.171,
            0.135,
            0.095,
        ],
    )
    pan = np.interp(
        t,
        [17.1, 18.0, 19.47, 19.66, 20.4, 21.94, 22.17, 23.8],
        [0.08, -0.135, -0.135, -0.18, -0.11, 0.27, 0.03, 0.18],
    )
    out = np.zeros((N, 2))
    out[i:] = beds * gain[:, None] * np.sqrt(np.column_stack([1 - pan, 1 + pan]))
    return out


def mix():
    dry = helmet_track() + motor()
    # Overlapping reflections off the pit building and opposite wall.
    bus = pit_bed()
    bus += dry
    for delay, gain in (
        (0.026, 0.109),
        (0.039, 0.082),
        (0.064, 0.057),
        (0.078, 0.031),
        (0.105, 0.025),
    ):
        n = samples(delay)
        bus[n:] += dry[:-n, ::-1] * gain
    bus[-samples(0.26) :] *= np.linspace(1, 0, samples(0.26))[:, None]
    tail = bus[samples(12.5) :]
    mask = abs(tail) > 0.60
    tail[mask] = np.sign(tail[mask]) * (
        0.60 + 0.27 * np.tanh((abs(tail[mask]) - 0.60) / 0.27)
    )
    assert np.isfinite(bus).all() and abs(bus).max() < 0.9
    for a, b in (
        (0, 12.5),
        (12.5, 17.1),
        (17.1, 18.04),
        (18.04, 19.56),
        (19.56, 22.1),
        (22.1, 24.0),
    ):
        part = bus[samples(a) : samples(b)]
        print(
            a,
            b,
            "RMS and peak dBFS",
            np.round(20 * np.log10([part.std(), abs(part).max()]), 1),
        )
    with wave.open(str(BUILD / "departure.wav"), "wb") as wav:
        wav.setparams((2, 2, HZ, N, "NONE", "not compressed"))
        wav.writeframes(np.rint(bus * 32768).astype("<i2").tobytes())


if __name__ == "__main__":
    mix()
