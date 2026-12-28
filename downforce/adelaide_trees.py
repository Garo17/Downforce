"""Branch geometry and two-sided sprays of leaves for the Adelaide parklands."""

import math
import random

import numpy as np
import pygame as pg

from .adelaide_tussocks import CLIPPED, RUSH, SEDGE, blade_layer

_LOBES = (
    (-39, 54, 30, 22),
    (29, 56, 30, 25),
    (-68, 86, 32, 25),
    (-14, 90, 37, 30),
    (58, 91, 34, 27),
    (-77, 123, 27, 28),
    (8, 128, 39, 30),
    (77, 133, 28, 26),
    (-59, 159, 33, 28),
    (-12, 163, 36, 29),
    (53, 165, 35, 26),
    (-43, 194, 27, 25),
    (11, 201, 34, 24),
    (58, 195, 28, 21),
    (0, 218, 25, 19),
)


def _blade(image, x, y, angle, length, width, light, gum):
    """Paint a folded blade with both the leading and shaded faces visible."""
    u, v = math.sin(angle) * length, math.cos(angle) * length
    s, t = math.cos(angle) * width, -math.sin(angle) * width
    root = (x - 0.77 * u, y - 0.77 * v)
    if gum:
        # Mature gum leaves hang in narrow, curved blades.
        end = (x + u + s, y + v + t)
        near = (x - 0.3 * u - 0.67 * s, y - 0.3 * v - 0.67 * t)
        far = (x + 0.41 * u + 1.5 * s, y + 0.41 * v + 1.5 * t)
    else:
        end = (x + u, y + v)
        near = (x - 0.3 * u - s, y - 0.3 * v - t)
        far = (x + 0.46 * u + 0.82 * s, y + 0.46 * v + 0.82 * t)
    heel = (x - 0.34 * u + 0.81 * s, y - 0.34 * v + 0.81 * t)
    shoulder = (x + 0.32 * u - 0.73 * s, y + 0.32 * v - 0.73 * t)
    pg.draw.polygon(image, (light - 17, 255, 0), (root, near, shoulder, end, far, heel))
    pg.draw.polygon(image, (light + 12, 255, 0), (root, end, far, heel))


def _leaf_layer(rng, gum):
    """Grow overlapping lobes from a spray's central stem.

    Red stores the relative brightness, green the coverage. Texture row zero
    meets the branch, with lighter leaves towards the top of the spray.
    """
    # Work at twice the target resolution so the finest tips survive filtering.
    image = pg.Surface((512, 512), depth=24)
    mirror = rng.choice((-1, 1))
    lean = rng.uniform(-25, 25)
    joints = []
    for offset, elevation, radius, span in _LOBES:
        y = 2 * (elevation + rng.uniform(-9, 9))
        x = 2 * (
            128 + mirror * offset + lean * (elevation - 95) / 153 + rng.uniform(-10, 10)
        )
        rx = 2 * radius * rng.uniform(0.85, 1.12) * (0.83 if gum else 1)
        ry = 2 * span * rng.uniform(0.87, 1.13) * (1.14 if gum else 1)
        x = min(488 - rx, max(24 + rx, x))
        y = min(488 - ry, max(24 + ry, y))
        joints.append((x, y, rx, ry))
        pg.draw.lines(
            image,
            (57, 255, 0),
            False,
            ((256, 45), (256 + 0.37 * (x - 256), y - 38), (x, y)),
            3,
        )

    for x, y, rx, ry in reversed(joints):
        phase = rng.random() * math.tau
        light = (131 if gum else 124) + (y - 256) * 0.12 + rng.uniform(-27, 32)
        for j in range(7):
            direction = phase + 2.4 * j
            reach = 0.22 + 0.095 * j
            u, v = math.cos(direction), math.sin(direction)
            a, b = x + u * rx * reach, y + v * ry * reach
            pg.draw.line(image, (67, 255, 0), (x, y), (a, b), 2)
            exposure = light + rng.uniform(-35, 35)
            for _ in range(22 if gum else 25):
                angle = rng.random() * math.tau
                d = 0.46 * math.sqrt(rng.random())
                px, py = a + math.cos(angle) * rx * d, b + math.sin(angle) * ry * d
                tilt = (
                    math.pi + rng.uniform(-0.72, 0.72)
                    if gum
                    else math.pi / 2 - angle + rng.uniform(-0.62, 0.62)
                )
                length = rng.uniform(11, 21) if gum else rng.uniform(8, 14)
                width = rng.uniform(2.1, 4.2) if gum else rng.uniform(4.7, 8.7)
                value = int(
                    min(238, max(40, exposure + 0.57 * (py - b) + rng.uniform(-29, 33)))
                )
                _blade(image, px, py, tilt, length, width, value, gum)

    atlas = pg.transform.smoothscale(image, (256, 256))
    return pg.surfarray.array3d(atlas).transpose(1, 0, 2)[:, :, :2]


def leaf_texture(ctx):
    rng = random.Random(1896)
    layers = [_leaf_layer(rng, i >= 4) for i in range(8)]
    layers.extend(blade_layer(layer) for layer in (SEDGE, RUSH, CLIPPED))
    layers = np.stack(layers)
    atlas = ctx.texture_array((256, 256, len(layers)), 2, layers.tobytes())
    atlas.repeat_x = atlas.repeat_y = False
    atlas.build_mipmaps()
    return atlas


def branch(mesh, a, b, root, tip, bark, sides=4):
    """Tapered wood, with a level base where the trunk meets the terrain."""
    x, y, z = a
    u, v, w = b
    angle = math.atan2(v - y, u - x)
    dx, dy = math.cos(angle), math.sin(angle)
    pitch = math.atan2(math.hypot(u - x, v - y), w - z)
    c, s = math.cos(pitch), math.sin(pitch)
    if z > 0:
        # Sink the wood into its parent limb to close the inside of each fork.
        x -= root * s * dx
        y -= root * s * dy
        z -= root * c
    low, high = [], []
    for j in range(sides):
        t = j * math.tau / sides
        p, q = math.cos(t), math.sin(t)
        rx, ry, rz = dx * c * p - dy * q, dy * c * p + dx * q, -s * p
        high.append((u + tip * rx, v + tip * ry, w + tip * rz))
        if z == 0:
            rx, ry, rz = dx * p - dy * q, dy * p + dx * q, 0.0
        low.append((x + root * rx, y + root * ry, z + root * rz))
    if a[2] == 0 and sides >= 5:
        # Split the bottom of the trunk into uneven flares. Keep the outer
        # ring at zero so each foot is seated on the sampled terrain.
        collar, feet = [], []
        for j, ((ax, ay, _), (bx, by, bz)) in enumerate(zip(low, high, strict=True)):
            t = min(0.32, root * (1.25 + 0.42 * math.sin(j * 2.4)) / bz)
            collar.append((ax + t * (bx - ax), ay + t * (by - ay), t * bz))
            spread = 1.54 + 0.48 * math.cos(angle + j * 2.4)
            feet.append((x + (ax - x) * spread, y + (ay - y) * spread, 0))
        mesh.bark(feet, collar, 0x77634F)
        low = collar
    mesh.bark(low, high, bark)


def crown(mesh, rng, x, y, r, base, height, colours, *, gum=False, distant=False):
    """Spread the lower sprays and taper the crown around its rising leader."""
    dark, middle, tip = (pg.Color((ink << 8) | 255) for ink in colours)
    phase = rng.random() * math.tau
    count = 4 if distant else 7
    shrub = base < 0
    for j in range(count):
        # Preserve this draw order: the caller uses the same RNG for limbs and planting.
        level = j / (count - 1)
        angle = phase + j * 2.4 + rng.uniform(-0.31, 0.31)
        reach = r * rng.uniform(0.22, 0.43) * (1.2 - level)
        width = r * rng.uniform(0.76, 1.04)
        slope = r * rng.uniform(0.47, 0.87)
        rise = height * rng.uniform(0.32, 0.46)
        bank = rng.uniform(-0.19, 0.19)
        layer = rng.randrange(4) + (4 if gum else 0)

        if gum:
            # The lower sprays droop over the fork. The upper ones reach
            # back into the crown, breaking up the outline of each clump.
            reach *= 1.13 - 0.18 * level
            z = base + height * (0.28 + 0.41 * level + 0.27 * bank)
            width *= 1.02 - 0.30 * level
            rise *= 0.81 + 0.27 * level
            taper = 0.78
        elif shrub:
            reach *= 1.06
            z = base + height * (0.24 + 0.36 * level)
            width *= 1.03 - 0.31 * level
            rise *= 1.04
            taper = 0.85
        else:
            z = base + height * (0.31 + 0.36 * level + 0.27 * bank)
            width *= 1.01 - 0.16 * level
            taper = 0.93

        # Leaf tips face back over the branch on most sprays. Interleave
        # steeper, outward-facing shoots so the tree has depth from below.
        slope *= 0.49 if j % 3 == 1 else -0.83
        u, v = math.cos(angle), math.sin(angle)
        cx, cy = x + reach * u, y + reach * v
        head = width * taper
        roll = height * bank
        shade = level - 0.29 + 0.66 * bank
        colour = middle.lerp(dark, -shade) if shade < 0 else middle.lerp(tip, shade)
        mesh.spray(
            (cx - u * slope - v * width, cy - v * slope + u * width, z - rise - roll),
            (cx - u * slope + v * width, cy - v * slope - u * width, z - rise + roll),
            (
                cx + u * slope + v * head,
                cy + v * slope - u * head,
                z + rise + roll * taper,
            ),
            (
                cx + u * slope - v * head,
                cy + v * slope + u * head,
                z + rise - roll * taper,
            ),
            int(colour) >> 8,
            layer,
        )
