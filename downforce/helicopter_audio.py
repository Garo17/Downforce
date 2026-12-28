"""Blade slap and turbulent air heard alongside the TV helicopter."""

from math import sqrt, tau

import numpy as np

MAIN_RPM = 390
TAIL_RPM = 2010


class RotorAudio:
    """Run the two rotors on the audio clock, independent of render cadence."""

    def __init__(self):
        self.sample = 0
        self.ramp = 0.0
        self.history = None

    def _wash(self, frames, hz):
        # Two sizes of eddy. Subtract the slower pressure drift and retain
        # the incoming air across block boundaries, independently at each ear.
        slow, fast = round(0.011 * hz), round(0.0011 * hz)
        if self.history is None or len(self.history) != slow:
            self.rng = np.random.default_rng(1989)
            self.history = self.rng.standard_normal((slow, 2))
        x = np.concatenate((self.history, self.rng.standard_normal((frames, 2))))
        self.history = x[-slow:].copy()
        sums = x.cumsum(axis=0)
        air = sums[slow:] - sums[slow - fast : -fast]
        air -= (fast / slow) * (sums[slow:] - sums[:-slow])
        return air / sqrt(fast)

    def mix(self, mix, hz, level):
        if not level and not self.ramp:
            return
        # Keep the 30 ms ramp in samples so a different block size cannot
        # advance the rotor phase by an extra sample at the end of a fade.
        i = np.arange(len(mix))
        duration = 0.030 * hz
        ramp = self.ramp + np.clip(level * duration - self.ramp, -i - 1, i + 1)
        self.ramp = float(ramp[-1])
        gain = ramp / duration
        if not level:
            # Stop the rotors at the last audible sample, even if the audio
            # block extends beyond the end of the fade.
            n = np.count_nonzero(gain)
            mix, i, gain = mix[:n], i[:n], gain[:n]
        t = (self.sample + i) / hz
        self.sample += len(mix)

        # One blade carries a little more load. Each of the three passages
        # has a broad bipolar thump with a sharper tip-vortex pulse inside it.
        shaft = (MAIN_RPM * tau / 60) * t
        blade = 3 * shaft
        load = 1 + 0.28 * np.cos(shaft) + 0.09 * np.sin(4.1 * t)
        pulse = np.exp(13 * (np.cos(blade) - 1))
        slap = load * np.sin(blade) * pulse * (3.2 + 6.5 * pulse**8)
        # The two tail blades add a faster buzz behind the main rotor.
        tail = (2 * TAIL_RPM * tau / 60) * t
        buzz = 0.041 * np.sin(tail) + 0.021 * np.sin(2 * tail + 0.3 * np.sin(blade))
        wash = self._wash(len(mix), hz) * (0.044 + 0.21 * pulse * load)[:, None]
        # Leave a distant race bed under the close-up of the aircraft.
        mix *= (1 - 0.72 * np.minimum(1, gain))[:, None]
        mix += gain[:, None] * ((slap + buzz)[:, None] + wash)
