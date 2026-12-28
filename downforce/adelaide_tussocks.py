"""Low, windblown grass on Adelaide's verges and park lawns."""

import math
import random

import pygame as pg

_GREEN = (0x627837, 0x738740, 0x869844, 0x95A553, 0xABB360, 0x718A4A)
_DRY = (0x948547, 0xB69952, 0xB0A059, 0xC6AE67, 0xD4BC76, 0x97954A)

# The first eight layers in the leaf array are broadleaf and gum crowns.
SEDGE, RUSH, CLIPPED = range(8, 11)


def blade_layer(layer):
    """Premultiplied brightness and coverage, with the rooted edge at row zero."""
    rng = random.Random(1995 + layer)
    patch = pg.Surface((512, 512), depth=24)
    # The mown fringe spreads across a wider strip. Along the creek, reeds
    # rise from a tight clump with open sky between the taller blades.
    count, spread, width = {
        SEDGE: (32, 135, 10),
        RUSH: (17, 85, 13),
        CLIPPED: (67, 213, 4),
    }[layer]
    for _ in range(count):
        x = rng.uniform(-spread, spread)
        height = rng.uniform(218, 494) - abs(x) * 0.44
        reach = 230 if layer != CLIPPED else 65
        bend = rng.uniform(-reach, reach)
        end = max(8, min(504, 256 + x + bend))
        radius = width * rng.uniform(0.57, 1.41)
        light = rng.uniform(0.72, 1.23)
        left, right = (256 + x - radius, 0), (256 + x + radius, 0)
        for i in range(1, 7):
            t = i / 6
            centre = 256 + x + (end - 256 - x) * (0.27 * t + 0.73 * t * t)
            radius_at_t = radius * (1 - t**1.8)
            a, b = (
                (centre - radius_at_t, height * t),
                (centre + radius_at_t, height * t),
            )
            tone = min(250, round((72 + 132 * t) * light))
            pg.draw.polygon(patch, (tone, 255, 0), (left, right, b, a))
            left, right = a, b
    tile = pg.transform.smoothscale(patch, (256, 256))
    return pg.surfarray.array3d(tile).transpose(1, 0, 2)[:, :, :2]


def add_tussock(mesh, rng, x, y, size, dry):
    """Five folded sprays, rooted individually in the terrain height field."""
    phase = rng.random() * math.tau
    for i, colour in enumerate(rng.sample(_DRY if dry else _GREEN, 5)):
        angle = phase + i * 2.4 + rng.uniform(-0.27, 0.27)
        u, v = math.cos(angle), math.sin(angle)
        # Older leaves open out close to the ground. The last two shoots
        # stand taller in the middle, filling the gaps between the outer fans.
        if i < 3:
            root = size * rng.uniform(0.025, 0.072)
            reach = size * rng.uniform(0.22, 0.35)
            height = size * rng.uniform(0.20, 0.29)
        else:
            root = 0
            reach = size * rng.uniform(0.11, 0.19)
            height = size * rng.uniform(0.30, 0.42)
        width = size * rng.uniform(0.061, 0.098)
        # Offset the two ends of the free edge in both height and reach.
        # This folds the blade along its diagonal and catches the sunlight.
        tip = width * rng.uniform(0.26, 0.44)
        bend = reach * rng.uniform(0.74, 0.96)
        low = height * rng.uniform(0.75, 0.92)
        if rng.random() < 0.5:
            left, right, z1, z2 = reach, bend, low, height
        else:
            left, right, z1, z2 = bend, reach, height, low
        # Open the spray towards the sky. The texture splits the outer edge
        # into curved blades without adding triangles to the park mesh.
        fan = width * 1.8 + tip
        mesh.spray(
            (x + u * root - v * width, y + v * root + u * width, -0.016 * size),
            (x + u * root + v * width, y + v * root - u * width, -0.016 * size),
            (x + u * left + v * fan, y + v * left - u * fan, z1),
            (x + u * right - v * fan, y + v * right + u * fan, z2),
            colour,
            SEDGE,
        )
