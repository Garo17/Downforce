"""Paint the district trees in the classic Adelaide overhead view."""

import math

import pygame as pg


def paint_tree(rng, image, x, y, r, colours):
    """Layer irregular sprays from the outer branches up to the sunlit crown."""
    dark, mid, light = (pg.Color((ink << 8) | 255) for ink in colours)
    shade = dark.lerp(mid, 0.5)
    sun = mid.lerp(light, 0.55)
    circle = pg.draw.circle

    # Multiply the same broken outline into the ground so paths and the
    # lakeshore still show through the shade. Light comes from the upper left.
    branches = []
    count = rng.randint(6, 9)
    phase = rng.random() * math.tau
    pad = math.ceil(1.08 * r)
    shadow = pg.Surface((2 * pad, 2 * pad))
    shadow.fill("white")
    ink = (145, 162, 178)
    circle(shadow, ink, (pad, pad), 0.64 * r)
    for i in range(count):
        angle = phase + (i + rng.uniform(-0.23, 0.23)) * math.tau / count
        reach = r * rng.uniform(0.42, 0.71)
        size = min(r * rng.uniform(0.29, 0.51), r * 1.04 - reach)
        dx, dy = reach * math.cos(angle), reach * math.sin(angle)
        branches.append((x + dx, y + dy, size))
        circle(shadow, ink, (pad + dx, pad + dy), size)
    origin = (x + 0.46 * r - pad, y + 0.64 * r - pad)
    image.blit(shadow, origin, special_flags=pg.BLEND_RGB_MULT)

    circle(image, dark, (x, y), 0.64 * r)
    for _ in range(3):
        branches.append(
            (x + r * rng.uniform(-0.3, 0.22), y + r * rng.uniform(-0.3, 0.22), 0.42 * r)
        )
    for u, v, size in branches:
        exposed = (u - x) + (v - y) < rng.uniform(0, 0.45) * r
        base, leaf, tip = (mid, sun, light) if exposed else (shade, mid, sun)
        circle(image, dark, (u, v), size * 0.88)
        circle(image, base, (u - size * 0.1, v - size * 0.16), size * 0.75)
        # Stagger the tips to leave dark gaps between neighbouring sprays.
        phase = rng.random() * math.tau
        for j in range(6):
            angle = phase + j * 2.4
            spread = size * rng.uniform(0.29, 0.66)
            a, b = u + spread * math.cos(angle), v + spread * math.sin(angle)
            radius = max(1, size * rng.uniform(0.2, 0.41))
            ink = leaf if (a - u) + (b - v) < 0 else base
            circle(image, ink, (a, b), radius)
            if rng.random() < 0.66:
                glint = (a - radius * 0.4, b - radius * 0.6)
                circle(image, tip, glint, max(1, radius * 0.48))
