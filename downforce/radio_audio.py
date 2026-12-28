"""Mix pre-rendered speech through a shared half-duplex team receiver."""

import numpy as np

from .radio_clips import KEY_IN, KEY_OUT, SAMPLE_RATE, clip, duration

LAYERS = ("engineer", "driver", "crew", "static")


def _smooth(x, n):
    """Running sum with a causal window, including start-up from silence."""
    a = np.cumsum(x, dtype=np.float64)
    a[n:] -= a[:-n]
    return (a / n).astype("f")


def _transmit(call, x):
    # A close microphone, a hard-worked transmitter and a small receiver.
    # The driver's microphone has less bandwidth and more overload.
    driving = call.speaker == "driver"
    x = x - _smooth(x, 22 if driving else 31)
    x = np.tanh(x * (1.30 if driving else 1.08))
    x = 0.22 * x + 0.78 * _smooth(x, 3 if driving else 2)
    return x - 0.74 * _smooth(x, 33)


class RadioAudio:
    def __init__(self):
        self.call = None
        self.samples = None
        self.offset = 0
        self.length = 0.0
        self.duck = 1.0
        self.levels = None
        self.voice = None
        self.rng = None

    def _signal(self, call, hz, t):
        """Push-to-talk contacts, carrier hiss, fading and the squelch tail."""
        remaining = self.length - t
        noise = self.rng.standard_normal(len(t), dtype="f")
        hiss = _smooth(noise, max(1, round(hz / 7200))) - _smooth(
            noise, max(2, round(hz / 930))
        )
        hiss *= np.sqrt(max(1, round(hz / 7200)))
        # A little ignition hash leaks into a driver's return transmission.
        field = call.speaker == "driver"
        floor = 0.032 if field else 0.015
        static = hiss * (
            floor
            + 0.103 * np.exp(-30 * np.abs(t - 0.032))
            + 0.137 * np.exp(-29 * np.abs(remaining - 0.098))
        )
        if field:
            static += 0.014 * np.sin((2 * np.pi * 94) * t + 1.4 * np.sin(36 * t))
        for distance, pitch in ((t - 0.009, 834), (remaining - 0.041, 641)):
            static += (
                0.27 * np.sin((2 * np.pi * pitch) * distance) + 0.19 * hiss
            ) * np.exp(-171 * abs(distance))
        static *= np.clip(np.minimum(t, remaining) * 175, 0, 1)
        return static

    def mix(self, output, levels, hz, call, mic):
        n = len(output)
        if call != self.call:
            self.call = call
            self.offset = 0
            self.length = 0.0
            self.levels = None
            self.voice = None
            if call is not None:
                recording = clip(call)
                if recording is not None:
                    self.voice = _transmit(call, recording)
                    self.length = duration(call)
                    self.rng = np.random.default_rng(4900 + call.number + 13 * call.serial)
        self.samples = None
        if self.voice is None or self.offset >= round(self.length * hz):
            if self.duck != 1.0:
                output *= np.linspace(self.duck, 1, n)[:, None]
                self.duck = 1.0
            return
        t = (self.offset + np.arange(n, dtype="f")) / hz
        speech = np.interp(
            (t - KEY_IN) * SAMPLE_RATE,
            np.arange(len(self.voice)),
            self.voice,
            left=0,
            right=0,
        ).astype("f")
        static = self._signal(call, hz, t)
        target = np.array((levels[call.speaker], levels["static"]), dtype="f")
        if self.levels is None:
            self.levels = target
        ramp = np.linspace(0, 1, n, dtype="f")
        voice_gain, noise_gain = (
            self.levels[:, None] + (target - self.levels)[:, None] * ramp
        )
        self.levels = target
        # Fade the racing sounds down around the words and restore them
        # underneath the closing squelch. A muted voice never ducks the field.
        envelope = np.clip(np.minimum(t / KEY_IN, (self.length - t) / KEY_OUT), 0, 1)
        duck = 1 - 0.73 * envelope * np.minimum(1, voice_gain)
        duck += (self.duck - duck[0]) * (1 - ramp)
        self.duck = float(duck[-1])
        output *= duck[:, None]
        position = {"cockpit": 1.06, "trackside": 0.94}.get(mic, 1.0)
        self.samples = position * (0.73 * speech * voice_gain + static * noise_gain)
        pan = 0.0 if mic == "cockpit" else {7: -0.13, 8: 0.13}.get(call.number, 0.0)
        output[:, 0] += self.samples * (1 - pan)
        output[:, 1] += self.samples * (1 + pan)
        self.offset += n
