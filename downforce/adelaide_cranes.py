"""Recovery cranes in the local frame of an Adelaide scenery site."""

import math

from .goldstone import STEEL, _Site

_YELLOW = 0xFFB815
_RED = 0xC32119
_INK = 0x17192C
_GLASS = 0x294655
_WHITE = 0xF8F1DA

# Original survey station: side, setback from wall, parked slew, reach, height.
MOUNTS = {
    204: (1, 20, -0.64, 8, 13.5),  # Senna chicane
    805: (1, 19, -0.73, 7, 12),  # East Terrace
    1809: (-1, 21, 0.67, 7, 12.5),  # Brewery Bend
    2722: (-1, 22, 0.72, 10, 16),  # Britannia
    3430: (-1, 19, 0.37, 7, 13.5),  # Victoria Park hairpin
}
PIVOT = -0.62
JACKS = (-3.78, 3.32)
SPAN = 3.18
PAD = 0.84


def beam(site, start, end, width, paint, *, depth=None, shine=0):
    """A closed rectangular section with its width level across the span."""
    dx, dy, dz = (b - a for a, b in zip(start, end, strict=True))
    run = math.hypot(dx, dy)
    length = math.hypot(run, dz)
    ux, uy = (-dy / run, dx / run) if run else (1, 0)
    vx, vy, vz = -uy * dz / length, ux * dz / length, run / length
    w, d = width / 2, (width if depth is None else depth) / 2

    def section(x, y, z):
        return [
            site.p(x + i * ux + j * vx, y + i * uy + j * vy, z + j * vz)
            for i, j in ((-w, -d), (w, -d), (w, d), (-w, d))
        ]

    a, b = section(*start), section(*end)
    quad = site.mesh.quad
    quad(*reversed(a), paint, shine)
    quad(*b, paint, shine)
    for i in range(4):
        quad(a[i - 1], a[i], b[i], b[i - 1], paint, shine)


def _wheel(site, x, side):
    """The outriggers take the load so the tyres just clear the ground."""

    def rim(y, radius):
        return [
            site.p(x + radius * math.cos(a), side * y, 0.66 - side * radius * math.sin(a))
            for a in (i * math.pi / 5 for i in range(10))
        ]

    inner, outer, hub = rim(0.80, 0.60), rim(1.29, 0.60), rim(1.32, 0.32)
    site.mesh.rings(inner, outer, 0x23232B)
    site.mesh.rings(outer, hub, 0x303037)
    for ring, paint in ((inner[::-1], _INK), (hub, STEEL)):
        for i in (1, 3, 5, 7):
            site.mesh.quad(ring[0], ring[i], ring[i + 1], ring[i + 2], paint)
    site.box(x, side * 1.35, 0.54, 0.24, 0.08, 0.24, _INK)


def _carrier(site):
    """Three-axle carrier, road cab and four deployed hydraulic jacks."""
    box = site.box
    box(0, 0, 0.57, 8.55, 1.76, 0.76, _INK)
    box(0, 0, 1.29, 8.62, 2.68, 0.31, _YELLOW)
    for side in (-1, 1):
        for x in (-2.83, -1.38, 2.25):
            _wheel(site, x, side)
        for x in JACKS:
            y = side * SPAN
            box(x, y / 2, 0.83, 0.46, SPAN, 0.42, _INK)
            box(x, y, 0, PAD, PAD, 0.13, 0x625447)
            box(x, y, 0.12, 0.25, 0.25, 0.71, STEEL, 0.4)
            box(x, y, 0.68, 0.54, 0.54, 1.03, _YELLOW)
            for z in (0.87, 1.30):
                box(x, y, z, 0.56, 0.56, 0.19, _RED)
        box(0.43, side * 1.07, 0.62, 1.97, 0.47, 0.65, _YELLOW)
        for z in (0.61, 1.02):
            box(3.90, side * 1.14, z, 0.63, 0.43, 0.10, STEEL)
        box(3.08, side * 1.22, 3.13, 0.24, 0.24, 0.23, 0xFF751B, 0.5)
        box(4.06, side * 1.50, 2.28, 0.15, 0.21, 0.45, _INK)
        box(4.06, side * 1.37, 2.63, 0.12, 0.40, 0.07, _INK)
        box(4.35, side, 0.97, 0.16, 0.35, 0.22, _WHITE)
    box(3.40, 0, 1.60, 1.82, 2.50, 0.42, _YELLOW)
    box(3.4, 0, 2.02, 1.79, 2.46, 0.94, _GLASS, 0.43)
    for x in (2.58, 4.22):
        for y in (-1.21, 1.21):
            box(x, y, 2.0, 0.14, 0.14, 0.98, _YELLOW)
    box(3.40, 0, 2.96, 1.94, 2.61, 0.17, _WHITE)
    box(4.30, 0, 2.02, 0.05, 0.075, 0.94, _INK)
    box(4.32, 0, 1.33, 0.09, 1.58, 0.51, _INK)
    for z in (1.43, 1.58, 1.73):
        box(4.38, 0, z, 0.04, 1.52, 0.03, STEEL)
    for side in (-1, 1):
        box(side * 4.32, 0, 0.54, 0.23, 2.6, 0.32, _RED)
        x = side * 4.45
        for j in range(-3, 3):
            y = j * 0.41
            site.mesh.quad(
                site.p(x, side * y, 0.54),
                site.p(x, side * (y + 0.18), 0.54),
                site.p(x, side * (y + 0.37), 0.86),
                site.p(x, side * (y + 0.19), 0.86),
                _WHITE,
            )
    site.lettering("RECOVERY", (0.43, 1.32, 0.95), 0.04, (0, -0.055), _INK)


def turntable(upper, staffed=False):
    box = upper.box
    box(0, 0, 1.60, 1.82, 1.82, 0.23, _INK)
    box(0, -0.24, 1.82, 2.78, 3.83, 0.49, _YELLOW)
    box(0, -0.69, 2.31, 1.56, 1.42, 0.85, _INK)
    box(0, -1.92, 2.31, 2.82, 0.90, 0.93, _RED)
    box(0, -1.76, 3.23, 1.30, 0.80, 0.26, _INK)
    box(-1.01, 0.77, 2.31, 1.08, 1.86, 0.45, _YELLOW)
    if staffed:
        # Keep the operator visible through the front and side windows.
        box(-1.01, -0.09, 2.76, 1.03, 0.06, 1.13, _GLASS, 0.45)
        box(-0.52, 0.77, 2.76, 0.06, 1.83, 1.13, _GLASS, 0.45)
        for y in (-0.09, 0.30, 1.61):
            box(-1.53, y, 2.76, 0.06, 0.06, 1.13, _YELLOW)
        box(-0.51, 1.61, 2.76, 0.07, 0.08, 1.13, _YELLOW)
        box(-1.01, 1.61, 3.79, 1.04, 0.08, 0.10, _INK)
        box(-1.01, 1.61, 2.76, 1.04, 0.08, 0.06, _INK)
    else:
        box(-1.01, 0.77, 2.76, 1.03, 1.83, 1.13, _GLASS, 0.45)
        for y in (-0.09, 1.61):
            box(-1.01, y, 2.74, 1.10, 0.09, 1.17, _YELLOW)
    box(-1.01, 0.77, 3.89, 1.16, 1.98, 0.14, _YELLOW)


def recovery_crane(site, slew, reach, height, live=False):
    """Bake the parked crane only for scenes without live race control."""
    _carrier(site)
    if live:
        return
    dx, dy = math.sin(slew), math.cos(slew)
    front = site.vy * dx + site.vx * dy, -site.vx * dx + site.vy * dy
    upper = _Site(site.mesh, site.p(PIVOT, 0, 0)[:2], front)
    turntable(upper)
    box = upper.box

    # Nested box sections, collars, luffing ram and the winch line.
    def axis(t):
        return 0, -0.69 + (reach + 0.69) * t, 2.98 + (height - 2.98) * t

    for a, b, size, paint in (
        (0, 0.45, 0.82, _YELLOW),
        (0.45, 0.75, 0.66, _YELLOW),
        (0.75, 1, 0.49, _INK),
    ):
        beam(upper, axis(a), axis(b), size, paint, depth=size * 1.19)
        beam(upper, axis(b - 0.023), axis(b + 0.007), size + 0.10, _RED, depth=size * 1.34)
    ram = (0, 1.52, 2.30)
    beam(upper, ram, axis(0.39), 0.21, STEEL, shine=0.45)
    midpoint = tuple((a + b) / 2 for a, b in zip(ram, axis(0.39), strict=True))
    beam(upper, ram, midpoint, 0.34, _YELLOW)
    beam(upper, (0, -1.76, 3.45), (0, reach - 0.16, height + 0.36), 0.043, _INK)
    box(0, reach, height - 0.27, 0.72, 0.76, 0.70, _YELLOW)
    box(0, reach, height + 0.43, 0.23, 0.23, 0.21, _RED)

    # Twin falls, striped travelling block and a curved steel hook.
    y, z = reach + 0.29, height - 4.8
    for x in (-0.17, 0.17):
        box(x, y, z, 0.057, 0.057, 4.8, _INK)
    travelling_block(upper, y, z)


def travelling_block(upper, y, z):
    """Weighted snatch block, swivel and forged hook. The saddle is 1.31 m down."""
    box = upper.box
    box(0, y, z - 0.64, 0.62, 0.46, 0.78, _YELLOW)
    for dz in (0, 0.36):
        box(0, y, z - dz - 0.13, 0.65, 0.49, 0.18, _INK)
    box(0, y, z - 0.71, 0.27, 0.28, 0.10, _INK)
    box(0, y, z - 0.75, 0.20, 0.19, 0.05, STEEL)
    # Keep a flat seat under the sling ring. Taper each cross-section
    # from the shank through the bowl to the upturned point.
    curve = (
        (0, 0.69, 0.065),
        (0, 0.87, 0.065),
        (-0.05, 0.94, 0.068),
        (-0.14, 1.01, 0.072),
        (-0.19, 1.10, 0.080),
        (-0.18, 1.20, 0.083),
        (-0.12, 1.28, 0.077),
        (-0.07, 1.31, 0.064),
        (0.07, 1.31, 0.064),
        (0.16, 1.28, 0.059),
        (0.22, 1.21, 0.052),
        (0.24, 1.12, 0.041),
        (0.28, 1.06, 0.015),
    )
    previous = None
    for j, (x, depth, radius) in enumerate(curve):
        x0, z0, _ = curve[max(0, j - 1)]
        x1, z1, _ = curve[min(len(curve) - 1, j + 1)]
        angle = math.atan2(z1 - z0, x1 - x0)
        ring = []
        for k in range(10):
            a = k * math.tau / 10
            d = radius * math.cos(a)
            ring.append(
                upper.p(
                    x + d * math.sin(angle),
                    y - radius * math.sin(a),
                    z - depth + d * math.cos(angle),
                )
            )
        if previous:
            upper.mesh.rings(previous, ring, _INK)
        previous = ring
    beam(upper, (0, y, z - 0.875), (0.243, y, z - 1.112), 0.024, STEEL)
