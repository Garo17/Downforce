"""Soft tyre smoke stamps for the classic camera."""

from functools import lru_cache
from math import cos, sin, tau
from random import Random

import numpy as np
import pygame as pg

_SHAPES = 8
_STAMP_RADIUS = 32


@lru_cache(maxsize=_SHAPES)
def _cloud(shape):
    """Blend wisps into a single feathered density mask."""
    rng = Random(shape)
    size = 2 * _STAMP_RADIUS + 1
    axis = np.linspace(-1, 1, size, dtype=np.float32)
    x, y = axis[:, None], axis[None, :]
    phase = rng.uniform(0, tau)
    u = x + 0.09 * np.sin(6 * y + phase)
    v = y + 0.09 * np.sin(7 * x - phase)
    density = np.exp(-((u / 0.49) ** 2 + (v / 0.43) ** 2))
    for turn in range(4):
        angle = phase + turn * tau / 4 + rng.uniform(-0.4, 0.4)
        offset = rng.uniform(0.30, 0.58)
        radial = u * cos(angle) + v * sin(angle) - offset
        tangent = v * cos(angle) - u * sin(angle)
        density += rng.uniform(0.4, 0.8) * np.exp(
            -((radial / 0.29) ** 2 + (tangent / 0.37) ** 2)
        )
    density *= np.clip((1 - x * x - y * y) / 0.48, 0, 1) ** 1.5
    stamp = pg.Surface((size, size), pg.SRCALPHA)
    stamp.fill((232, 232, 230))
    pg.surfarray.pixels_alpha(stamp)[:] = density * (255 / density.max())
    return stamp


@lru_cache(maxsize=384)
def _stamp(shape, radius):
    size = 2 * radius + 1
    return pg.transform.smoothscale(_cloud(shape), (size, size))


def draw_smoke(target, cam, puffs):
    """Project live puffs over the road and under the car sprites."""
    bounds = target.get_clip()
    ppm = cam.ppm
    for puff in puffs:
        pixels = puff.radius * ppm
        # At overview scale keep the covered area proportional to the plume.
        alpha = round(255 * puff.alpha * min(1, pixels * pixels))
        if alpha <= 0:
            continue
        radius = max(1, round(pixels))
        x, y = cam.screen((puff.x, puff.y))
        size = 2 * radius + 1
        box = pg.Rect(
            round(x) - radius, round(y - puff.lift * ppm) - radius, size, size
        )
        if bounds.colliderect(box):
            stamp = _stamp(puff.seed % _SHAPES, radius)
            stamp.set_alpha(alpha)
            target.blit(stamp, box)
