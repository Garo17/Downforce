"""Wren 07 helmet paint in shell coordinates (+X forward, +Y right).

Both the seated driver and the pit-lane rig use vertex colours. Cut boundaries
into the outer triangles so the paint follows the mould, including under the
raised shield. No offset geometry, depth bias or extra draw pass is needed.
"""

from itertools import pairwise

import numpy as np

from .wren import AQUA, GOLD, INDIGO, INK, IVORY, LETTERS, VIOLET

# The mesh builders take packed 24-bit colours.
SHELL, TRIM, BAND, STRIPE, ACCENT, WASHER = (
    int.from_bytes(bytes(colour), "big")
    for colour in (INDIGO, INK, IVORY, AQUA, VIOLET, GOLD)
)


def _split(tri, d):
    """Split at d=0, interpolating all attributes with the same edge fraction."""
    left = d.max(1) <= 0
    right = (d.min(1) >= 0) & ~left
    cut = ~(left | right)
    if not cut.any():
        return tri[left], tri[right]
    # Rotate so a is the lone vertex on one side, b and c form the
    # opposite edge. The other side of the cut is a quadrilateral.
    neg = d[cut] < 0
    single = neg.sum(1) == 1
    i = (neg == single[:, None]).argmax(1)
    cols = (i[:, None] + np.arange(3)) % 3
    rows = np.arange(len(i))[:, None]
    a, b, c = tri[cut][rows, cols].transpose(1, 0, 2)
    x, y, z = d[cut][rows, cols].T
    p = a + (b - a) * (x / (x - y))[:, None]
    q = a + (c - a) * (x / (x - z))[:, None]
    tip = np.stack((a, p, q), 1)
    near = np.stack((p, b, c), 1)
    far = np.stack((p, c, q), 1)
    return (
        np.concatenate((tri[left], tip[single], near[~single], far[~single])),
        np.concatenate((tri[right], tip[~single], near[single], far[single])),
    )


def _bands(tri, distance, edges, paints):
    # Slice each band from its original triangles. Cutting a succession of
    # narrow pinstripes through the same diagonals produces long thin fans.
    spans = np.concatenate((tri, distance[..., None]), axis=2)
    lo, hi = distance.min(1), distance.max(1)
    groups = []
    for (a, b), colour in zip(pairwise((-np.inf, *edges, np.inf)), paints, strict=True):
        part = spans[(hi > a) & (lo <= b)]
        if np.isfinite(a):
            _, part = _split(part, part[:, :, -1] - a)
        if np.isfinite(b):
            part, _ = _split(part, part[:, :, -1] - b)
        if colour is not None:
            part[:, :, 6:9] = np.array(colour) / 255
        groups.append(part[:, :, :-1])
    return np.concatenate(groups)


def _glyphs(word, width, height):
    """Scan the suit's slanted outlines into trapezoids, including counters."""
    cursor, strokes = 0, []
    for letter in word:
        paths = []
        for path in LETTERS[letter]:
            points = []
            for point in path.split():
                x, y = map(float, point.split(","))
                points.append((cursor + x + 0.15 * (10 - y), 10 - y))
            paths.append(points)
        cursor += max(float(p.split(",")[0]) for p in LETTERS[letter][0].split()) + 1.4
        levels = sorted({y for path in paths for x, y in path})
        for bottom, top in pairwise(levels):
            edges = []
            for path in paths:
                for (x, y), (u, v) in pairwise([*path, path[0]]):
                    if min(y, v) <= bottom and max(y, v) >= top:
                        k = (u - x) / (v - y)
                        edges.append((x + k * (bottom - y), x + k * (top - y)))
            edges.sort(key=sum)
            for left, right in zip(edges[::2], edges[1::2], strict=True):
                strokes.append((*left, *right, bottom, top))
    boxes = np.asarray(strokes)
    x = boxes[:, :4]
    x[:] = ((x - x.min()) / np.ptp(x) - 0.5) * width
    boxes[:, 4:] = (boxes[:, 4:] / 10 - 0.5) * height
    return boxes


def _print(tri, u, v, shapes):
    """Inlay a group of non-overlapping marks on a single projection plane."""
    # Keep the rest of the helmet out of the per-stroke clipping loop.
    boxes = np.concatenate([rects for rects, _ in shapes])
    active = (
        (u.max(1) > boxes[:, :2].min())
        & (u.min(1) < boxes[:, 2:4].max())
        & (v.max(1) > boxes[:, 4].min())
        & (v.min(1) < boxes[:, 5].max())
    )
    sheet = np.concatenate(
        (tri[active], u[active, :, None], v[active, :, None]), axis=2
    )
    pieces = []
    for boxes, colour in shapes:
        for left, lean, right, rake, bottom, top in boxes:
            x, y = sheet[:, :, -2:].transpose(2, 0, 1)
            pick = (
                (x.max(1) > min(left, lean))
                & (x.min(1) < max(right, rake))
                & (y.max(1) > bottom)
                & (y.min(1) < top)
            )
            patch = sheet[pick]
            scraps = [sheet[~pick]]
            for axis, edge, slope, sign in (
                (-1, bottom, 0, 1),
                (-1, top, 0, -1),
                (-2, left, (lean - left) / (top - bottom), 1),
                (-2, right, (rake - right) / (top - bottom), -1),
            ):
                distance = patch[:, :, axis] - edge - slope * (patch[:, :, -1] - bottom)
                outside, patch = _split(patch, sign * distance)
                scraps.append(outside)
            patch[:, :, 6:9] = np.array(colour) / 255
            pieces.append(patch)
            sheet = np.concatenate(scraps)
    return np.concatenate((tri[~active], np.concatenate([sheet, *pieces])[:, :, :-2]))


def _finish(tri):
    # Cuts through an existing vertex can leave a zero-area triangle.
    tri = tri[:, :, :10].astype("f4")
    a, b, c = tri[:, :, :3].transpose(1, 0, 2)
    tri = tri[np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-11]
    n = tri[:, :, 3:6]
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return tri.reshape(-1, 10)


def crown(vertices, *, film=False):
    """Ivory brow and nape, flanked by the sleeve ribbons over the crown."""
    tri = np.asarray(vertices, float).reshape(-1, 3, 10)
    # Measure each mould in the same pattern coordinates (millimetres).
    if film:
        xyz = (tri[:, :, :3] - (0.004, 0, 0.029)) * (1060, 1170, 1200)
    else:
        xyz = (tri[:, :, :3] - (0.027, 0, 0.776)) * 1000
    tri = np.concatenate((tri, xyz), axis=2)
    x, y, z = xyz.transpose(2, 0, 1)
    t = np.clip((abs(x) - 12) / 92, 0, 1)
    flare = 55 * t * t * (3 - 2 * t)
    tri = _bands(
        tri,
        abs(y) - flare,
        (0, 3, 11, 14, 20, 24, 31),
        (IVORY, INK, VIOLET, INK, AQUA, INK, IVORY, INDIGO),
    )
    # The rear number reads across the join where the two halves meet.
    centre = tri[:, :, 10:].mean(1)
    nose = centre[:, 0] > 67
    tail = centre[:, 0] < -67
    side = ~(nose | tail)
    front = tri[nose]
    front = _print(
        front,
        -front[:, :, 11],
        front[:, :, 12] - 34,
        [(_glyphs("WREN", 88, 21), INK), ([(-41, -38, 38, 41, -19, -14)], GOLD)],
    )
    rear = tri[tail]
    rear = _print(
        rear,
        rear[:, :, 11],
        rear[:, :, 12] - 35,
        [(_glyphs("07", 59, 38), INK), ([(-29, -26, 26, 29, -26, -22)], GOLD)],
    )
    # Both ears carry the gold and ivory shoulder roundel. The back of a
    # decal would read backwards, so each side gets its own writing direction.
    temples = tri[side]
    x, y, z = temples[:, :, 10:].transpose(2, 0, 1)
    temples = _bands(
        temples,
        np.hypot(x - 5, z - 45),
        (32, 34, 36, 39, 42),
        (INK, GOLD, INK, IVORY, INK, None),
    )
    x, y, z = temples[:, :, 10:].transpose(2, 0, 1)
    temples = _print(
        temples, np.sign(y) * (x - 5), z - 45, [(_glyphs("Σ", 42, 42), AQUA)]
    )
    return _finish(np.concatenate((front, rear, temples)))


def chin(vertices, *, film=False):
    """Slope the driver's name with the seam below the eye port."""
    tri = np.asarray(vertices, float).reshape(-1, 3, 10)
    x, y, z = tri[:, :, :3].transpose(2, 0, 1)
    if film:
        # The film shield has a long curved return behind the eye port.
        # Nest the wordmark below it, just above the rising turquoise band.
        u = (x + 0.010) * 1190
        v = (z + 0.057) * 1160 + 0.17 * u
    else:
        u = (x - 0.044) * 1000
        v = (z - 0.687) * 1000 + 0.115 * u
    sel = (abs(y.mean(1)) > 0.060) & (abs(u.mean(1)) < 85)
    # The three bars always trail the type, like the tab on the collar.
    marks = [(_glyphs("SIGMA", 73, 15), IVORY)]
    for i, colour in enumerate((VIOLET, AQUA, IVORY)):
        a = 42 + 7 * i
        marks.append(([(a, a + 4, a + 4.5, a + 8.5, -6, 6)], colour))
    patch = _print(tri[sel], (np.sign(y) * u)[sel] + 9, v[sel], marks)
    # A small two-row chequer below 07 borrows the suit's chest motif.
    tail = x.mean(1) < (-0.090 if film else -0.078)
    checks = [
        (i * 8, i * 8, i * 8 + 8, i * 8 + 8, j * 8, j * 8 + 8)
        for i in range(-4, 4)
        for j in (-1, 0)
        if (i + j) % 2
    ]
    centre = -0.044 if film else 0.706
    rear = _print(
        tri[tail], y[tail] * 1000, (z[tail] - centre) * 1000, [(checks, IVORY)]
    )
    if not film:
        return _finish(np.concatenate((tri[~(sel | tail)], patch, rear)))

    # Match the paired louvres on the projecting chin of the seated driver.
    nose = x.mean(1) > 0.120
    slots = [
        (a, a, b, b, h - 2.1, h + 2.1)
        for a, b in ((-28, -3), (3, 28))
        for h in (-83, -76, -69)
    ]
    grille = _print(tri[nose], y[nose] * 1000, z[nose] * 1000, [(slots, (13, 17, 23))])
    return _finish(np.concatenate((tri[~(sel | nose | tail)], patch, rear, grille)))
