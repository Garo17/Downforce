"""A continuous strip of Adelaide asphalt, in metres along and across the lap.

The ground map covers the whole city. Keep the finer detail in a single-channel
strip just wide enough for the track and pit apron. 128 leaves the base colour
unchanged. The physics surfaces remain entirely separate.
"""

import random
from itertools import pairwise

import numpy as np
import pygame as pg

from .adelaide import _JOINTS, cross_sections, half_widths
from .adelaide_lane import BOXES
from .adelaide_markings import street_paint

LAP = 3780
PPM = 16
LEFT = 8
WIDTH = 28
START = -240
# Twelve rows in one mipmapped texture. Overlap the ends so anisotropic taps
# on a row boundary see the next stretch of tarmac, including across lap zero.
ROW = 315
PAD = 2.5
_BRAKING = (196, 344, 651, 807, 956, 1437, 2711, 2868, 2956, 3451)


def coordinates(track, terrain, vertices):
    """Use the floor's unused colour attribute for circular station and offset."""
    road, normal, _ = cross_sections(track)
    # Visit only vertices near the centreline. Include a triangle's margin
    # beyond both edges, even beside the working lane.
    rows, cols = terrain.field.shape
    field = vertices.reshape(rows + 2, cols + 2, -1)[1:-1, 1:-1]
    scale = np.array((terrain.sx, terrain.sy))
    offsets = np.arange(-12, 23, 1.5)
    nearby = road[:, None] + normal[:, None] * offsets[None, :, None]
    x, y = np.rint(nearby * scale).astype(int).reshape(-1, 2).T
    cells = np.unique(y * cols + x)
    y, x = np.divmod(cells, cols)
    points = field[y, x, :2]
    s, lateral = _project(road, normal, points)
    angle = (s - START) * (2 * np.pi / LAP)
    field[y, x, 6] = np.cos(angle)
    field[y, x, 7] = np.sin(angle)
    field[y, x, 8] = LEFT + lateral


def _project(road, normal, points):
    # Local searches in blocks avoid a vertices-by-entire-lap distance table.
    best = np.full(len(points), np.inf)
    nearest = np.zeros(len(points), int)
    for first in range(0, LAP, 60):
        block = road[first : first + 60]
        inside = np.flatnonzero(
            np.all((points >= block.min(0) - 24) & (points <= block.max(0) + 24), 1)
        )
        delta = points[inside, None] - block
        dist = np.einsum("ijk,ijk->ij", delta, delta)
        i = dist.argmin(1)
        d = dist[np.arange(len(i)), i]
        closer = d < best[inside]
        best[inside[closer]] = d[closer]
        nearest[inside[closer]] = first + i[closer]
    delta = points - road[nearest]
    nx, ny = normal[nearest].T
    s = nearest + ny * delta[:, 0] - nx * delta[:, 1]
    return s, nx * delta[:, 0] + ny * delta[:, 1]


def _point(s, y):
    return round((s - START) * PPM), round((y + LEFT) * PPM)


def _line(image, value, width, *points):
    pg.draw.lines(image, value, False, [_point(*p) for p in points], width)


def _paving_passes(image, rng, half):
    # Adjacent paving runs take on different tones as the bitumen wears off.
    # Offset the longitudinal seams where the paving machine starts a new run.
    for a, b in pairwise((-182, 88, *_JOINTS, 3204, 3412)):
        if b - a < 42:
            continue
        edges = (
            -7.5, -3.2 + rng.uniform(-0.34, 0.34), rng.uniform(-0.42, 0.42),
            3.2 + rng.uniform(-0.34, 0.34), 7.5,
        )
        skew = rng.uniform(-0.65, 0.65)
        shade = rng.randint(122, 133)
        for lo, hi in pairwise(edges):
            x1, x2 = a + 0.2 + lo * skew, b - 0.24 + lo * skew
            shape = ((x1, lo), (x2, lo), (b - 0.24 + hi * skew, hi), (a + 0.2 + hi * skew, hi))
            value = shade + rng.randint(-4, 6)
            pg.draw.polygon(image, value, [_point(*p) for p in shape])
            if lo <= -7:
                continue
            # Part of the join is polished smooth. The rest picks up a dark
            # feather of binder and a thin edge of bare stone.
            for s in range(round(x1 + 1), round(x2 - 1), 23):
                end = min(x2, s + rng.uniform(8, 25))
                mid = 0.5 * (s + end)
                drift = rng.uniform(-0.07, 0.07)
                shoulder = ((s, lo + 0.06), (mid, lo + drift + 0.06), (end, lo + 0.06))
                _line(image, value + 7, 2, *shoulder)
                _line(image, value - rng.randint(9, 21), 1, (s, lo), (mid, lo + drift), (end, lo))

    for s in _JOINTS:
        edge = half[s]
        skew = rng.uniform(-0.12, 0.12)
        path = [(s + y * skew + rng.uniform(-0.1, 0.1), y) for y in np.linspace(-edge, edge, 9)]
        _line(image, 141, 3, *((x + 0.13, y) for x, y in path))
        _line(image, 100, 2, *path)


def _repair_patch(image, rng, s, y):
    length = rng.uniform(1.6, 8)
    width = rng.uniform(0.42, 1.03)
    turn = rng.uniform(-0.6, 0.6)
    value = rng.choice((107, 116, 138, 146))
    # Utility cuts have squared ends. Their fill and seal feather into the
    # weathered pavement differently, particularly under an oblique view.
    outline = (
        (s - 0.08, y),
        (s + 0.1, y - width),
        (s + length * 0.48, y - width + turn * 0.45),
        (s + length, y - width + turn),
        (s + length + 0.12, y + turn + width),
        (s + length * 0.52, y + width + turn * 0.54),
        (s, y + width * 0.8),
    )
    pixels = [_point(*p) for p in outline]
    pg.draw.polygon(image, value, pixels)
    pg.draw.lines(image, 102 if value < 128 else 121, True, pixels, 2)
    _line(
        image, value + 8, 2, (s + 0.23, y - width + 0.13),
        (s + length * 0.48, y - width + turn * 0.45 + 0.13),
        (s + length - 0.17, y - width + turn + 0.13),
    )


def _repairs(image, rng, half):
    _paving_passes(image, rng, half)
    # Worn scars continue onto the park circuit. Cast iron covers belong to
    # the public streets, away from the race grid.
    stretches = (
        (range(-208, 304, 38), False),
        (range(351, 2930, 28), True),
        (range(2985, 3520, 41), False),
    )
    for stations, public_road in stretches:
        for i in stations:
            s = i + rng.uniform(-10, 10)
            side = rng.choice((-1, 1))
            y = side * rng.uniform(1.25, half[i] - 1.35)
            if rng.random() < 0.57:
                _repair_patch(image, rng, s, y)
            if public_road and rng.random() < 0.33:
                x, v = _point(s + 0.58, y)
                for radius, shade in ((7, 92), (6, 151), (5, 62), (4, 106)):
                    pg.draw.circle(image, shade, (x, v), radius)
                for off in (-2, 0, 2):
                    pg.draw.line(image, 71, (x - 3, v + off), (x + 2, v + off))
            # Irregular sealed cracks are narrow and interrupted. A short
            # branch is visible approaching the repair before it blends away.
            path = [(s, y)]
            drift = rng.uniform(-0.14, 0.14)
            for _ in range(rng.randint(8, 24)):
                s += rng.uniform(0.11, 0.31)
                y += drift + rng.uniform(-0.15, 0.15)
                path.append((s, y))
            _line(image, rng.randint(102, 116), 2, *path)
            _line(image, rng.randint(82, 99), 1, *path[: len(path) * 2 // 3])
            s, y = path[len(path) // 3]
            _line(image, rng.randint(94, 113), 1, (s, y), (s + 0.25, y - 0.22),
                  (s + 0.34, y - 0.5), (s + 0.8, y - 0.73))


def _tyre_trace(image, x, centre, width, shade):
    """Blend one continuous tyre pass at the strip's texel centres."""
    pixels = pg.surfarray.pixels2d(image)
    # Feather the shoulders over two texels and taper the ends over one width.
    y = np.floor(centre).astype(int)[:, None] + np.arange(-width, width + 1)
    distance = abs(y + 0.5 - centre[:, None])
    coverage = np.clip(0.5 + (width / 2 - distance) / 2, 0, 1)
    end = np.arange(len(x)) + 0.5
    coverage *= np.minimum(1, np.minimum(end, end[::-1]) / width)[:, None]
    valid = (x >= 0) & (x < image.get_width())
    i, j = np.nonzero(valid[:, None] & (y >= 0) & (y < image.get_height()))
    idx = x[i], y[i, j]
    road = pixels[idx]
    change = np.minimum(0, shade[i] - road)
    pixels[idx] = np.rint(road + coverage[i, j] * change)


def _racing_line():
    # Continuous approach, apex and exit positions through all sixteen turns.
    # Smooth the knots so wheel tracks sweep through linked bends.
    knots = (
        (-240, 0),
        (90, 2.5),
        (166, 2.6),
        (196, -3.6),
        (226, 3.5),
        (271, 1),
        (309, 2.8),
        (344, -3.5),
        (392, 2.9),
        (526, -2.8),
        (611, -3.5),
        (651, 3.8),
        (693, -2.6),
        (773, 3),
        (807, -3.5),
        (844, 2.6),
        (920, -3.1),
        (956, 3.7),
        (995, -2.6),
        (1180, 2.8),
        (1231, -3.5),
        (1319, 3.7),
        (1368, -3),
        (1401, -3.5),
        (1437, 3.7),
        (1482, -3),
        (1712, -3.5),
        (1793, 3.9),
        (1870, -3.4),
        (2125, -0.6),
        (2450, -3),
        (2657, -4),
        (2711, 4.4),
        (2760, -2.8),
        (2820, 3),
        (2868, -3.6),
        (2910, 2.4),
        (2956, -3.5),
        (3024, 2.5),
        (3083, -3.6),
        (3160, 2.7),
        (3240, -2.6),
        (3294, 3.6),
        (3350, -3.6),
        (3409, -3.6),
        (3451, 4),
        (3490, -2.7),
        (3540, 0),
    )
    s = np.arange(START, START + LAP)
    path = np.interp(s, *np.transpose(knots))
    kernel = np.hanning(25)
    return np.convolve(np.pad(path, 12, "wrap"), kernel / kernel.sum(), "valid")


def _wear(image, rng, half):
    s = np.arange(START, START + LAP)
    path = _racing_line()
    strength = np.full(LAP, 0.45)
    for apex in _BRAKING:
        strength += 0.55 * np.exp(-(((s - apex + 24) / 49) ** 2))
    # Only broad, overlapping bands belong in the mipmapped asphalt.
    pixels = pg.surfarray.pixels2d(image)
    offsets = np.arange(-3 * PPM, 3 * PPM)
    d = np.arange(-3 * PPM - 1, 3 * PPM) / PPM
    wear = 8 * np.exp(-0.5 * d * d) + 14 * np.exp(-(((abs(d) - 0.79) / 0.46) ** 2))
    for i in range(0, LAP, 90):
        x = np.arange(i * PPM, (i + 90) * PPM)
        station = START + (x + 0.5) / PPM
        centre = (np.interp(station, s, path) + LEFT) * PPM - 0.5
        row = np.floor(centre).astype(int)
        y = row[:, None] + offsets
        # Interpolate the profile instead of snapping whole bands to a row.
        band = wear[1:] + (centre - row)[:, None] * (wear[:-1] - wear[1:])
        shade = np.interp(station, s, strength)[:, None] * band
        pixels[x[:, None], y] -= shade.astype("u1")
    del pixels
    # Loose rubber collects off line, especially on the outside of a turn.
    for apex in _BRAKING:
        side = -1 if path[apex - START] > 0 else 1
        for _ in range(270):
            i = apex + rng.randint(-14, 52)
            y = side * (half[i] - 0.36 - abs(rng.gauss(0, 0.78)))
            x, v = _point(i + rng.random(), y)
            pg.draw.line(image, rng.randint(51, 95), (x, v), (x + rng.randrange(3), v))


def tyre_paths(track, slots):
    """Yield world-space wheel paths, tyre width in metres and rubber at each point."""
    from .scenery import _grid_shapes

    # Old braking scars follow the original course even on a reversed grid.
    road, normal, _ = cross_sections(track)
    path = _racing_line()
    rng = random.Random(1995)
    for apex in _BRAKING:
        for approach in (28, 40, 49, 60, 71):
            a = apex - approach + rng.randint(-5, 5)
            length = rng.randint(15, 32)
            station = np.arange(a, a + length + 1)
            t = (station - a) / length
            lane = path[station - START] + rng.uniform(-0.85, 0.85) + rng.uniform(-0.6, 0.6) * t
            for tyre in (-0.79, 0.79):
                if approach != 60 and rng.random() < 0.33:
                    continue
                points = road[station] + normal[station] * (lane + tyre)[:, None]
                # Load builds rapidly, eases and catches again before release.
                load = np.interp(
                    t,
                    (0, rng.uniform(0.13, 0.38), 0.5, 0.72, 1),
                    (0, 1, rng.uniform(0.42, 0.9), rng.uniform(0.58, 1), 0),
                )
                yield points, rng.uniform(0.22, 0.27), load * rng.uniform(110, 185)

    # Through traffic leaves faint tracks. At the boxes the tyres turn
    # in together from the fast lane and scrub harder as the car stops.
    station = np.arange(-210, 43)
    fade = np.clip(np.minimum(station + 210, 42 - station) / 12, 0, 1)
    for side in (-0.8, 0.8):
        points = road[station] + normal[station] * (11 + side)
        yield points, 0.28, fade * rng.uniform(30, 44)
    s = np.linspace(-11, 11, 45)
    blend = np.clip((11 - abs(s)) / 7, 0, 1)
    blend = blend * blend * (3 - 2 * blend)
    for box in BOXES:
        along = normal[box, ::-1] * (1, -1)
        centre = road[box] + s[:, None] * along
        for side in (-0.8, 0.8):
            across = 11 + side + 4.5 * blend
            points = centre + normal[box] * across[:, None]
            yield points, 0.28, blend * rng.uniform(75, 104)

    # Launch marks move with the open end of each actual starting box.
    rng = random.Random(1989)
    for _, corners, filled in _grid_shapes(track, slots):
        if filled:
            continue
        a, b, _, d = np.asarray(corners)
        rear = a - b
        length = rng.uniform(0.65, 2.4)
        t = np.linspace(0, 1, max(5, round(length * np.linalg.norm(rear) / 0.6) + 1))
        load = np.minimum(1, t * 5) * (1 - t)
        for side in (0.15, 0.85):
            edge = a * side + d * (1 - side)
            points = edge + (1.54 - length * t)[:, None] * rear
            yield points, 0.30, load * rng.uniform(103, 178)


def _markings(image, half):
    """Antialias the diagonal paint without supersampling the entire lap."""
    samples = 4
    pixels = pg.surfarray.pixels2d(image)
    rng = np.random.default_rng(1989)

    def draw(tone, *points, width=0.125):
        path = (np.asarray(points) + (-START, LEFT)) * PPM
        margin = width * PPM * 0.5 + 1
        x, y = np.floor(path.min(0) - margin).astype(int)
        w, h = np.ceil(path.max(0) + margin).astype(int) - (x, y)
        stamp = pg.Surface((int(w * samples), int(h * samples)), depth=8)
        local = np.floor((path - (x, y)) * samples).astype(int)
        if width:
            weight = max(1, round(width * PPM * samples))
            # pygame draws an even-width stroke a half sample towards +XY.
            local -= 1 - weight % 2
            pg.draw.lines(stamp, 1, False, local.tolist(), weight)
        else:
            pg.draw.polygon(stamp, 1, local.tolist())
        mask = pg.surfarray.pixels2d(stamp).reshape(w, samples, h, samples)
        coverage = mask.mean(axis=(1, 3))
        i, j = np.nonzero(coverage)
        opacity = coverage[i, j]
        if tone > 128:
            # Long streaks of wear, then individual chips through to the
            # original aggregate and repairs. The tyre layer still lies above.
            gap = rng.uniform(0, 1, size=w // 7 + 1)[i // 7]
            chips = rng.random(len(i))
            opacity *= (0.97 - 0.38 * gap**5) * (1 - 0.89 * chips**11)
        dest = x + i, y + j
        base = pixels[dest].astype(float)
        pixels[dest] = np.rint(base + opacity * (tone - base))

    street_paint(draw, half)


def strip():
    image = pg.Surface((LAP * PPM, WIDTH * PPM), depth=8)
    image.fill(128)
    rng = random.Random(1995)
    half = half_widths()
    _repairs(image, rng, half)

    _markings(image, half)
    _wear(image, rng, half)
    # Broad wear beneath the fast lane. The fine joints are in pit_surface.
    x = np.arange((-210 - START) * PPM, (42 - START) * PPM)
    for y in (10.2, 11.8):
        _tyre_trace(image, x, np.full(len(x), (y + LEFT) * PPM), 10, np.full(len(x), 121.0))
    return image


def _slot_number(image, number, x, y):
    """Stencil faces down the straight. Forward increases atlas X."""
    digits = str(number)
    segments = ((0, 0, 3, 0), (3, 0, 3, 3), (3, 3, 3, 6), (0, 6, 3, 6),
                (0, 3, 0, 6), (0, 0, 0, 3), (0, 3, 3, 3))
    y -= (5 * len(digits) - 1) // 2
    for digit in digits:
        mask = (63, 6, 91, 79, 102, 109, 125, 7, 127, 111)[int(digit)]
        for j, (a, b, c, d) in enumerate(segments):
            if mask & (1 << j):
                pg.draw.line(image, 203, (x - b, y + a), (x - d, y + c))
        y += 5


def _grid(image, track, slots):
    from .adelaide_driver import supports
    from .scenery import _grid_paint

    road, normal, _ = cross_sections(track)
    shapes = list(_grid_paint(track, slots))
    historic = supports(track)
    number = 0
    s, y = _project(road, normal, np.vstack([points for _, points, _ in shapes]))
    for (colour, _, filled), along, across in zip(
        shapes, s.reshape(-1, 4), y.reshape(-1, 4), strict=True
    ):
        # Keep each polygon together even for a relocated grid on the strip seam.
        anchor = (along[0] - START) % LAP + START
        along = anchor + (along - along[0] + LAP / 2) % LAP - LAP / 2
        shifts = [0]
        if min(along) < START:
            shifts.append(LAP)
        if max(along) >= START + LAP:
            shifts.append(-LAP)
        for shift in shifts:
            path = [_point(a + shift, b) for a, b in zip(along, across, strict=True)]
            if filled:
                pg.draw.polygon(image, colour[0], path)
            else:
                pg.draw.lines(image, colour[0], False, path, 3)
                if historic:
                    number += 1
                    # A small white stencil immediately behind the stop bar.
                    x, y = path[1]
                    _slot_number(image, number, x - 7, (y + path[2][1]) // 2)


def atlas(track, slots):
    image = strip()
    _grid(image, track, slots)
    pixels = pg.surfarray.pixels2d(image).T
    pad = int(PAD * PPM)
    x = np.arange(-pad, (ROW * PPM) + pad)
    result = np.empty((LAP // ROW, WIDTH * PPM, len(x)), "u1")
    for i, row in enumerate(result):
        row[:] = pixels[:, (x + i * ROW * PPM) % pixels.shape[1]]
    return result.reshape(-1, len(x))
