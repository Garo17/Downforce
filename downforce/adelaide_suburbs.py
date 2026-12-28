"""Iron-roofed workshops and garden suburbs beyond Adelaide's race fences."""

import pygame as pg

from .adelaide_buildings import _BRICK, _GLASS, _panel
from .adelaide_streets import _roof
from .goldstone import _Site

_TRIM = (0x3D6056, 0x823F32, 0x435E71, 0xEEE1BE)
_SILL = 0xE1CDA9
_LIGHTS = 0x64838B


def _style(centre):
    # Key both views to the lot, independent of the order the blocks are built.
    x, y = centre
    return round(17 * x + 31 * y)


def _spans(width, style, vy):
    """Cross sections of the works roofs, from left eave to ridge to right eave."""
    if style % 5 == 0:
        return  # Flat parapet with a plant room.
    saw = style % 5 <= 2
    bays = max(2, round(width / 8)) if saw else (2 if width > 29 else 1)
    step = width / bays
    # Keep the steep glazing facing the same way on both sides of the street.
    pitch = (0.8 if vy > 0 else 0.2) if saw else 0.5
    for j in range(bays):
        left = -width / 2 + j * step
        yield left, left + step * pitch, left + step, min(2.8, step * 0.25), saw


def _works(site, w, d, h, wall, roof, style, near):
    p, q = site.p, site.mesh.quad
    front = d / 2
    if style % 5 == 0:
        site.box(0, 0, h, w + 0.3, d + 0.3, 0.31, roof)
        site.box(-w * 0.22, -d * 0.19, h + 0.31, w * 0.38, d * 0.3, 1.4, 0x827E75)
    for a, peak, b, rise, saw in _spans(w, style, site.vy):
        top = h + rise
        for l, z, r, t in ((a, h, peak, top), (peak, top, b, h)):
            glass = saw and r - l < (b - a) * 0.5
            q(
                p(l, -front, z),
                p(r, -front, t),
                p(r, front, t),
                p(l, front, z),
                _LIGHTS if glass else roof,
            )
        for y in (-front, front):
            q(p(a, y, h), p(peak, y, top), p(peak, y, top), p(b, y, h), wall)
        if near:
            _panel(site, peak, front + 0.04, h + 0.15, (b - a) * 0.18, rise * 0.31, _GLASS)
            q(
                p(peak - 0.15, -front, top + 0.05),
                p(peak + 0.15, -front, top + 0.05),
                p(peak + 0.15, front, top + 0.05),
                p(peak - 0.15, front, top + 0.05),
                0xD2CBB6,
            )
    if not near:
        return

    # Roller doors and a deep loading canopy. The band of high windows
    # remains visible from the road over the lower banks of bleachers.
    trim = _TRIM[style % 4]
    y = front + 0.06
    bays = max(2, round(w / 6))
    step = w / bays
    for j in range(bays):
        x = step * (j + 0.5) - w / 2
        if j == 0 or j == 1 and bays > 4:
            _panel(site, x, y, 0, step * 0.81, 3.78, 0x373B39)
            _panel(site, x, y + 0.04, 0.47, step * 0.75, 3.15, 0x7F8784)
        else:
            _panel(site, x, y, 0.94, step * 0.72, 1.85, _GLASS)
            _panel(site, x, y + 0.04, 0.86, step * 0.77, 0.15, _SILL)
        if h > 5.9:
            _panel(site, x, y, h - 1.39, step * 0.84, 0.91, _GLASS)
    a, b = -w * 0.49, w * (0.12 if style % 2 else 0.47)
    q(p(a, front, 4.3), p(b, front, 4.3), p(b, y + 2.4, 4), p(a, y + 2.4, 4), 0xCBC6B9)
    _panel(site, (a + b) / 2, y + 2.4, 3.68, b - a, 0.33, trim)
    _panel(site, 0, y, h - 0.31, w, 0.31, _SILL)
    # Banks of high factory windows along the side lanes and loading yards.
    for side in (-1, 1):
        end = _Site(site.mesh, p(side * w / 2, 0, 0)[:2], (side * site.vy, -side * site.vx))
        for k in (-1, 0, 1):
            _panel(end, 0.3 * d * k, 0.06, h - 2.25, d * 0.26, 1.22, 0x405156)
        _panel(end, 0, 0.08, h - 2.44, d * 0.9, 0.19, _SILL)
    if style % 3:
        rear = _Site(site.mesh, p(0, -front, 0)[:2], (-site.vx, -site.vy))
        _panel(rear, 0, 0.05, 0, 4.35, 3.72, trim)
        for k in (-1, 1):
            _panel(rear, k * w * 0.3, 0.05, h - 2.3, w * 0.26, 1.14, _GLASS)


def _cottage(site, w, d, h, roof, style, near):
    rise = min(w, d) * 0.25
    _roof(site, w, d, h, rise, roof)
    if not near:
        return
    if style % 3:
        # A brick stack on the back slope with a pale masonry cap.
        x, y = -0.19 * w, -0.13 * d
        site.box(x, y, h, 0.87, 1.12, rise + 0.75, _BRICK)
        site.box(x, y, h + rise + 0.75, 1.04, 1.27, 0.24, _SILL)
    p = site.p
    y = d / 2 + 0.05
    trim = _TRIM[style % 4]
    for k in (-1, 0, 1):
        x = k * 0.29 * w
        _panel(site, x, y, 0.72 if k else 0, 1.65, 1.7 if k else 2.44, _GLASS if k else trim)
        if h > 5:
            _panel(site, x, y, 4.11, 1.53, 1.72, _GLASS)
    half = 0.44 * w
    site.mesh.quad(
        p(-half, y, 3.16), p(half, y, 3.16), p(half, y + 2, 2.66), p(-half, y + 2, 2.66), trim
    )
    _panel(site, 0, y + 2, 2.47, 2 * half, 0.2, _SILL)
    for k in (-1, -0.33, 0.33, 1):
        _panel(site, half * k, y + 1.89, 0, 0.15, 2.68, _SILL)


def building(mesh, centre, front, w, d, h, wall, roof, hip):
    site = _Site(mesh, centre, front)
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    bottom = [site.p(x * w / 2, y * d / 2, 0) for x, y in corners]
    mesh.rings(bottom, [(x, y, h) for x, y, _ in bottom], wall)
    near = -130 < centre[0] < 1380 and -240 < centre[1] < 1310
    style = _style(centre)
    if hip:
        _cottage(site, w, d, h, roof, style, near)
    else:
        _works(site, w, d, h, wall, roof, style, near)


def paint_building(image, ppm, centre, front, w, d, h, wall, roof, hip):
    site = _Site(None, centre, front)
    style = _style(centre)

    def patch(ink, *corners):
        points = [site.p(a, b, 0) for a, b in corners]
        pg.draw.polygon(
            image, pg.Color((ink << 8) | 255), [(x * ppm, y * ppm) for x, y, _ in points]
        )

    x, y = w / 2, d / 2
    patch(roof, (-x, -y), (x, -y), (x, y), (-x, y))
    if hip:
        ridge = max(0.3, x - d * 0.34)
        patch(0x755F50, (-x, y), (-ridge, 0), (ridge, 0), (x, y))
        a = x * 0.88
        patch(_TRIM[style % 4], (-a, y), (a, y), (a, y + 2), (-a, y + 2))
    elif style % 5 == 0:
        patch(
            0x827E75,
            (-0.41 * w, -0.34 * d),
            (-0.03 * w, -0.34 * d),
            (-0.03 * w, -0.04 * d),
            (-0.41 * w, -0.04 * d),
        )
    else:
        for a, peak, b, _, saw in _spans(w, style, site.vy):
            eave = a if saw and site.vy < 0 else b
            patch(_LIGHTS if saw else 0x746A60, (peak, -y), (eave, -y), (eave, y), (peak, y))
