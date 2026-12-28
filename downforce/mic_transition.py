"""Short transitions between onboard, chase and fixed microphones."""

import numpy as np


class MicTransition:
    """Smooth a change of perspective without buffering the incoming sound."""

    def __init__(self):
        self.view = self.tail = None

    def mix(self, mix, hz, view):
        """Blend only the car and its reflections, before crowd and speech."""
        if view is None:
            self.view = self.tail = None
            return
        # Mirror a few milliseconds at the splice. The first sample matches
        # the last one heard in each ear, even for unrelated crank phases.
        # A raised cosine retires that tail without holding a DC offset.
        n = min(len(mix), round(0.005 * hz))
        if self.tail is not None and self.view != view:
            k = min(n, len(self.tail))
            fade = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, k))[:, None]
            mix[:k] = (1 - fade) * self.tail[::-1][:k] + fade * mix[:k]
        self.view = view
        self.tail = mix[-n:].copy()
