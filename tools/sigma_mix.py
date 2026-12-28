"""Cut the project's SIGMA boot, DF-89 and pit recordings to the picture.

This mix uses the local sound previews from the SIGMA and DOWNFORCE
projects. From the repo root first render --out build/sigma_entry/picture.mp4.
"""

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from downforce.pit_audio import _tool
from tools.sigma_entry import DURATION, STEP

BUILD = ROOT / "build/sigma_entry"
OUTPUT = ROOT / "output/Adelaide 1989/SIGMA/SIGMA - Taking the wheel.mp4"
BOOTS = Path("E:/Chatbot/build/SIGMA-footsteps-preview.wav")
HZ = 44100
rng = np.random.default_rng(198907)


def read(path):
    cmd = [
        get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-ar",
        str(HZ),
        "-ac",
        "2",
        "-f",
        "f32le",
        "pipe:1",
    ]
    return np.frombuffer(subprocess.check_output(cmd), "<f4").reshape(-1, 2)


def speed(sound, rate):
    pos = np.arange(0, len(sound) - 1, rate)
    return np.column_stack(
        [np.interp(pos, np.arange(len(row)), row) for row in sound.T]
    )


def mix():
    length = round(DURATION * HZ)
    bus = np.zeros((length, 2))
    dry = np.zeros_like(bus)

    def cue(t, y, peak, pan=0, direct=False, rate=1.0):
        if y.ndim == 1:
            y = y[:, None]
        if rate != 1:
            y = speed(y, rate)
        start = round(t * HZ)
        y = y[: length - start]
        y = y * (peak / max(0.00001, np.max(abs(y)))) * np.sqrt((1.0 - pan, 1.0 + pan))
        k = min(len(y) // 2, round(0.012 * HZ))
        y[-k:] *= np.linspace(1, 0, k)[:, None]
        target = bus if direct else dry
        target[start : start + len(y)] += y

    # Existing crowd bed and a single pass heard across the pit wall.
    crowd = ROOT / "build/crowd_audio"
    cue(0, read(crowd / "murmur.wav")[HZ * 4 :], 0.081, 0.08, True)
    cue(0, read(crowd / "ambience.wav")[HZ * 10 :], 0.086, -0.26, True)
    car = read(ROOT / "tmp/df89-promo-audio/DF-89 - Solo fly-by.wav")
    cue(0.48, car, 0.268, -0.15, True, 0.938)
    cue(8.72, car, 0.152, 0.13, True, 1.085)
    boots = read(BOOTS)

    def step(t, i, volume, pan=0, rate=1.0):
        start = round(HZ * (i // 2 * 1.2 + 0.039 + 0.467 * (i % 2)))
        cue(t, boots[start : start + round(0.375 * HZ)], volume, pan, rate=rate)

    for i in range(11):
        level = (0.247 if i < 5 else 0.148 + (i - 5) * 0.024) * rng.uniform(0.93, 1.06)
        step(
            0.007 + i * STEP,
            2 + i % 2,
            level,
            -0.06 if i < 5 else -0.48 + 0.077 * (i - 5),
            rng.uniform(1.05, 1.22),
        )
    for j, t in enumerate((5.26, 6.08, 7.18, 8.28)):
        step(t, 6 + j % 2, 0.279 if j < 2 else 0.165, 0.04, rate=1.12)
        step(t + 0.004, 4 + j % 2, 0.077 if j < 2 else 0.035, 0.02, rate=0.89)
    # Contact and sliding sounds use the same pit-service effects as the game.
    for t, name, amp, tune in (
        (4.54, "scuff", 0.069, 1.29),
        (5.4, "scuff", 0.105, 1.01),
        (6.27, "scuff", 0.075, 1.17),
        (7.42, "scuff", 0.065, 1.11),
        (8.54, "scuff", 0.109, 0.87),
        (8.88, "rubber", 0.144, 1.24),
        (9.12, "scuff", 0.115, 0.92),
        (9.53, "rubber", 0.249, 0.74),
        (9.82, "scuff", 0.068, 1.33),
        (10.17, "pull", 0.124, 1.52),
        (10.798, "hub", 0.438, 1.07),
        (10.82, "rubber", 0.216, 1.16),
    ):
        cue(
            t,
            _tool(rng, HZ, name),
            amp * (0.48 if name == "scuff" else 0.82),
            -0.09 if t < 9.7 else 0.19,
            rate=tune,
        )
    step(9.45, 0, 0.135, rate=0.85)
    bus += dry
    # Sparse, offset early reflections off the garage doors.
    for delay, strength in (
        (0.026, 0.109),
        (0.039, 0.082),
        (0.064, 0.057),
        (0.078, 0.031),
        (0.105, 0.025),
    ):
        n = round(delay * HZ)
        bus[n:] += dry[:-n, ::-1] * strength
    bus[:300] *= np.linspace(0, 1, 300)[:, None]
    k = int(0.37 * HZ)
    bus[-k:] *= np.linspace(1, 0, k)[:, None]
    bus *= 0.866 / np.max(abs(bus))
    print("Mix RMS dBFS", 20 * np.log10(np.std(bus, axis=0)))
    with wave.open(str(BUILD / "sync.wav"), "wb") as f:
        f.setparams((2, 2, HZ, length, "NONE", "not compressed"))
        f.writeframes((bus * 32767).astype("<i2").tobytes())


def mux():
    subprocess.run(
        [
            get_ffmpeg_exe(),
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(BUILD / "picture.mp4"),
            "-i",
            str(BUILD / "sync.wav"),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-metadata",
            "title=SIGMA | Taking the wheel",
            "-movflags",
            "+faststart",
            str(OUTPUT),
        ],
        check=True,
    )


if __name__ == "__main__":
    mix()
    if "--mix-only" not in sys.argv:
        mux()
