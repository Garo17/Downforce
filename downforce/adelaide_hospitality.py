"""Canvas pavilions and the flowered viewing rails at Adelaide."""

from .adelaide_grandstands import FRONT, PETUNIA, PLANTER_FRONT
from .adelaide_pits import _panel

_CANVAS = 0xFFF9EB
_FOLD = 0xDFDFD5
_BRASS = 0xE8B654
_SHADE = 0x253844


def valance(site, a, b, y, h, trim):
    """Bound canvas scallops hung from the eave, with a continuous top welt."""
    p, q = site.p, site.mesh.quad
    _panel(site, (a + b) / 2, y, h - 0.08, b - a, 0.08, _CANVAS)
    count = round((b - a) / 1.06)
    step = (b - a) / count
    for j in range(count):
        x = a + j * step
        for left, right, low, high in (
            (x, x + step / 2, h - 0.30, h - 0.42),
            (x + step / 2, x + step, h - 0.42, h - 0.30),
        ):
            q(p(left, y, h - 0.08), p(right, y, h - 0.08),
              p(right, y, high), p(left, y, low), trim)
            q(p(left, y, low), p(right, y, high),
              p(right, y, high - 0.045), p(left, y, low - 0.045), _BRASS)


def curtain(site, x, y, bottom, h, side, trim):
    """A pleated end curtain drawn back and belted to the corner post."""
    p, q = site.p, site.mesh.quad

    def fold(z, width, depth):
        return [p(x + side * width * i / 6, y + depth * (i % 2), z) for i in range(7)]

    hem = fold(bottom, 0.46, 0.09)
    tie = fold(bottom + 0.95, 0.17, 0.055)
    belt = fold(bottom + 1.10, 0.17, 0.055)
    head = fold(h - 0.15, 1.12, 0.15)
    for i in range(6):
        colour = _CANVAS if i % 2 else _FOLD
        for a, b, ink in ((hem, tie, colour), (tie, belt, trim), (belt, head, colour)):
            q(a[i], a[i + 1], b[i + 1], b[i], ink)


def _peak(site, a, b, rear, front, h):
    """Four hip seams rise from the eave to a short capped king post."""
    p, mesh = site.p, site.mesh
    x, y = (a + b) / 2, (rear + front) / 2
    w, d = (b - a) / 2, (front - rear) / 2
    rise = 0.70 + 0.28 * w

    # Keep neighbouring roofs joined at the gutter. The cloth between
    # the hip seams sags more than the seams themselves under tension.
    def ring(scale, height, sag):
        return [
            p(x + u * w * scale, y + v * d * scale, h + height * rise - (0 if u and v else sag))
            for u, v in ((-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0))
        ]

    edge = ring(1, 0, 0)
    waist = ring(0.51, 0.30, 0.13)
    neck = ring(0.17, 0.69, 0.07)
    cap = ring(0.035, 1, 0)
    mesh.rings(edge, waist, _CANVAS)
    mesh.rings(waist, neck, 0xF8F3E6)
    mesh.rings(neck, cap, _CANVAS)
    site.box(x, y, h + rise - 0.05, w * 0.08, d * 0.08, 0.10, _BRASS, 0.25)
    site.box(x, y, h + rise + 0.05, 0.072, 0.072, 0.19, _CANVAS)


def windbreak(site, a, b, y, z, trim):
    """Two arched openings in a 2.54 m canvas wall below the eave."""
    p, q = site.p, site.mesh.quad
    x, w = (a + b) / 2, b - a
    _panel(site, x, y, z - 0.14, w, 0.21, trim)
    _panel(site, x, y, z + 0.07, w, 0.75, _FOLD)
    _panel(site, x, y, z + 0.82, w, 0.075, _CANVAS)
    for mid in (x - w / 4, x + w / 4):
        r = w / 4 - 0.21
        for side in (-1, 1):
            u = mid + r * side
            v = mid + r * 0.72 * side
            _panel(site, u + side * 0.105, y, z + 0.895, 0.21, 1.645, _CANVAS)
            q(p(u, y, z + 1.68), p(v, y, z + 2.02),
              p(v, y, z + 2.54), p(u, y, z + 2.54), _CANVAS)
            q(p(v, y, z + 2.02), p(mid, y, z + 2.14),
              p(mid, y, z + 2.54), p(v, y, z + 2.54), _CANVAS)
        _panel(site, mid, y, z + 0.895, 0.058, 1.245, _CANVAS)
        _panel(site, mid, y - 0.008, z + 1.55, 2 * r, 0.055, _CANVAS)


def pavilion(site, bank, top, h):
    """The two halves of a suite share posts, a front beam and a gutter."""
    rear, front, trim = bank.back_eave, bank.eave, bank.trim
    site.box(0, front - 0.10, h - 0.24, bank.width, 0.18, 0.24, _SHADE)
    for a, b in bank.awnings:
        _peak(site, a, b, rear, front, h)
        valance(site, a, b, front, h, trim)
        windbreak(site, a, b, rear + 0.12, top, trim)
    for x in (-bank.width / 2, bank.width / 2):
        site.box(x, (front + rear) / 2, h - 0.28, 0.06, front - rear, 0.28, trim)
    _panel(site, 0, rear - 0.09, h - 0.33, bank.width, 0.27, trim)


def _trough(site, left, right, z):
    """Rail-mounted planters with trailing leaves and clusters of petunias."""
    p, q = site.p, site.mesh.quad
    x, w, y = (left + right) / 2, right - left, PLANTER_FRONT
    for u in (x - w * 0.34, x + w * 0.34):
        # Folded straps under the trough, hooked over the lower rail.
        q(p(u - 0.04, FRONT, z), p(u + 0.04, FRONT, z),
          p(u + 0.04, y + 0.15, z - 0.06), p(u - 0.04, y + 0.15, z - 0.06), _SHADE)
        q(p(u - 0.04, y + 0.15, z - 0.06), p(u + 0.04, y + 0.15, z - 0.06),
          p(u + 0.04, y + 0.16, z + 0.11), p(u - 0.04, y + 0.16, z + 0.11), _SHADE)
    site.box(x, y, z - 0.04, w - 0.06, 0.32, 0.23, _FOLD)
    _panel(site, x, y + 0.17, z + 0.13, w, 0.07, _CANVAS)
    q(p(left, y - 0.16, z + 0.20), p(right, y - 0.16, z + 0.20),
      p(right, y + 0.16, z + 0.20), p(left, y + 0.16, z + 0.20), 0x365D31)
    count = round(w / 0.23)
    for i in range(count):
        u = left + (i + 0.5) * w / count
        v = y + (0.16, -0.03, 0.09, 0.20, 0.025)[i % 5]
        h = z + 0.31 + (i % 3) * 0.035
        ink = PETUNIA[(i + i // 5) % len(PETUNIA)]
        q(p(u - 0.17, y + 0.13, h), p(u, y - 0.15, z + 0.20),
          p(u + 0.16, y + 0.15, h), p(u, y + 0.23, h - 0.18), 0x497A38 if i % 2 else 0x325D34)
        q(p(u - 0.11, v, h), p(u, v - 0.11, h + 0.06),
          p(u + 0.11, v, h), p(u, v + 0.12, h - 0.045), ink)
        q(p(u - 0.075, v + 0.07, h + 0.08), p(u + 0.075, v + 0.07, h + 0.06),
          p(u + 0.045, v + 0.10, h - 0.07), p(u - 0.05, v + 0.10, h - 0.06), ink)


def viewing_rail(site, x, width, floor, trim, entrance):
    """A fitted apron between flights, with a pass sign beside each stair."""
    a = x - width / 2
    y = FRONT + 0.11
    site.box(x, FRONT + 0.03, floor - 1.11, width, 0.16, 1.42, trim)
    for height, colour in ((-1.11, _BRASS), (-0.32, _CANVAS), (0.25, _BRASS)):
        _panel(site, x, y + 0.012, floor + height, width, 0.06, colour)
    for j in range(4):
        left = a + j * width / 4
        if j:
            _panel(site, left, y + 0.006, floor - 1.10, 0.032, 1.35, _SHADE)
        _trough(site, left + 0.08, left + width / 4 - 0.08, floor + 0.39)
    if entrance:
        sign = a + 2.15
        site.box(sign, y + 0.044, floor - 1, 1.95, 0.088, 0.62, _BRASS)
        _panel(site, sign, y + 0.10, floor - 0.96, 1.87, 0.54, _SHADE)
        site.lettering("VIP", (sign, y + 0.12, floor - 0.69), 0.08, (0, -0.057), _CANVAS)
