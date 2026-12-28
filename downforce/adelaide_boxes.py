"""Private rooms behind the open balconies of Adelaide's temporary pit pavilions."""

from math import cos, pi, sin

from . import spectators
from .adelaide_grandstands import PETUNIA

# The garages are built from pit entry towards the line, right to left
# from the track. The first block beside the podium gets boxes A to C.
_BLOCKS = ("STU", "NPR", "KLM", "GHJ", "DEF", "ABC")
CENTRES = (-10, 0, 10)
HATCH = -3.21
_TRIM = (0x15554B, 0x233F68, 0x80394A)
_CREAM = 0xF3E9D1
_WALL = 0xD6CDB6
_WOOD = 0x835032
_OAK = 0xBD8755
_GOLD = 0xEBBE69
_INK = 0x192630
_CARPET = 0x675D53


def _gable(site, x, trim, letter):
    """Inset signboard behind the cream rafter tails, above the open front."""
    p, q = site.p, site.mesh.quad
    for side in (-1, 1):
        end = x + side * 4.07
        q(p(x, -5.44, 6.76), p(end, -5.44, 6.08),
          p(end, -5.44, 5.98), p(x, -5.44, 5.98), _WALL)
        q(p(x, 5.45, 6.76), p(end, 5.45, 6.08),
          p(end, 5.45, 6.02), p(x, 5.45, 6.02), trim)
        q(p(x, 5.46, 6.69), p(end, 5.46, 6.03),
          p(end, 5.46, 6.00), p(x, 5.46, 6.66), _GOLD)
    site.box(x, 5.46, 5.99, 8.2, 0.10, 0.065, _CREAM)
    site.lettering("BOX " + letter, (x, 5.48, 6.295), 0.079, (0, -0.048), _CREAM)


def _flowers(site, x, z):
    """Short flower troughs on the outside of the rail at the box boundaries."""
    p, q = site.p, site.mesh.quad
    site.box(x, 5.41, z, 1.44, 0.18, 0.14, _CREAM)
    site.box(x, 5.41, z + 0.14, 1.42, 0.19, 0.09, 0x39643C)
    for j in range(10):
        u = x + 0.14 * (j - 4.5)
        h = z + 0.25 + (j % 3) * 0.023
        ink = PETUNIA[j % 4]
        q(p(u - 0.10, 5.48, h), p(u, 5.34, h + 0.07),
          p(u + 0.09, 5.48, h), p(u, 5.518, h - 0.095), ink)


def _monitor(site, x, y, z):
    """Deep CRT on a timber credenza, showing a miniature timing page."""
    box = site.box
    box(x, y, z, 1.43, 0.65, 0.78, _WOOD)
    box(x, y, z + 0.78, 1.51, 0.70, 0.05, _OAK)
    for dx in (-0.34, 0.34):
        box(x + dx, y + 0.33, z + 0.08, 0.63, 0.04, 0.64, _OAK)
        box(x + dx, y + 0.36, z + 0.59, 0.19, 0.026, 0.035, _GOLD)
    box(x, y, z + 0.83, 0.71, 0.46, 0.06, _INK)
    box(x, y, z + 0.89, 0.83, 0.55, 0.56, 0x39434B)
    box(x, y + 0.28, z + 0.92, 0.87, 0.068, 0.54, _INK)
    box(x - 0.046, y + 0.32, z + 0.96, 0.70, 0.025, 0.45, 0x133955, 0.25)
    for j in range(6):
        h = z + 1.35 - j * 0.066
        colour = _GOLD if not j else 0xBCDCCE
        for dx, width in ((-0.21, 0.22 - (j % 3) * 0.04), (0.15, 0.19)):
            site.mesh.quad(site.p(x + dx, y + 0.338, h), site.p(x + dx + width, y + 0.338, h),
                           site.p(x + dx + width, y + 0.338, h - 0.025),
                           site.p(x + dx, y + 0.338, h - 0.025), colour)
    for h in (1.06, 1.24):
        box(x + 0.36, y + 0.32, z + h, 0.06, 0.038, 0.06, 0x879092)


def _lounge(site, x, z, trim):
    """Twin upholstered chairs and a round linen table facing the pit lane."""
    box, p = site.box, site.p
    for dx in (-0.53, 0.53):
        box(x + dx, -2.77, z, 0.68, 0.70, 0.14, _WOOD)
        box(x + dx, -2.77, z + 0.14, 0.84, 0.80, 0.31, trim)
        box(x + dx, -2.77, z + 0.45, 0.69, 0.65, 0.09, _WALL)
        box(x + dx, -3.10, z + 0.45, 0.84, 0.16, 0.56, trim)
        for arm in (-0.38, 0.38):
            box(x + dx + arm, -2.73, z + 0.45, 0.10, 0.64, 0.22, trim)
    box(x, -1.42, z, 0.54, 0.54, 0.05, _INK)
    box(x, -1.42, z + 0.05, 0.12, 0.12, 0.72, _WOOD)
    edge = [(cos(i * pi / 6), sin(i * pi / 6)) for i in range(12)]
    top = [p(x + 0.65 * u, -1.42 + 0.65 * v, z + 0.77) for u, v in edge]
    hem = [p(x + 0.68 * u, -1.42 + 0.68 * v, z + 0.48 - 0.06 * (i % 2))
           for i, (u, v) in enumerate(edge)]
    site.mesh.rings(hem, top, _WALL)
    for i in range(1, 10, 2):
        site.mesh.quad(top[0], top[i], top[i + 1], top[i + 2], _CREAM)
    for side in (-1, 1):
        box(x + side * 0.30, -1.62, z + 0.77, 0.23, 0.16, 0.013, trim)
        box(x + side * 0.39, -1.37, z + 0.77, 0.082, 0.082, 0.13, 0xD4E0D8)
    box(x, -1.35, z + 0.77, 0.095, 0.095, 0.24, 0x255344)
    box(x, -1.35, z + 1.01, 0.045, 0.045, 0.12, _GOLD)


def _partition(site, x, z):
    """Leave a shared access gallery behind the rooms, clear of the seating."""
    box = site.box
    box(x, -0.85, z, 0.12, 6.80, 6.10 - z, _WALL)
    box(x, -0.85, z, 0.15, 6.80, 0.81, _WOOD)
    box(x, -0.85, z + 0.81, 0.19, 6.80, 0.065, _OAK)
    for y in (-4.22, 2.51):
        box(x, y, z, 0.21, 0.15, 6.10 - z, _CREAM)
        box(x, y, z + 0.81, 0.22, 0.16, 0.07, _GOLD)


def _screen(site, x, z, trim, letter):
    """Panelled backs with a central walk-through to the paddock gallery."""
    box = site.box
    for side in (-1, 1):
        mid = x + side * 3.05
        box(mid, -4.18, z, 3.76, 0.10, 0.90, _WOOD)
        box(mid, -4.18, z + 0.90, 3.76, 0.17, 0.055, _OAK)
        for dx in (-1.11, 1.11):
            box(mid + dx, -4.18, z + 0.95, 0.06, 0.09, 1.14, _CREAM)
        # Folded fabric at each jamb hides the edges of the sliding screens.
        for j in range(4):
            u = x + side * (1.22 + j * 0.098)
            box(u, -4.11, z + 0.06, 0.103, 0.16 if j % 2 else 0.24, 2.04, trim)
        box(x + side * 1.36, -4.11, z + 0.88, 0.41, 0.26, 0.08, _GOLD)
    box(x, -4.18, 5.99, 9.88, 0.22, 0.11, _OAK)
    box(x, -4.18, 6.10, 2.08, 0.15, 0.34, trim)
    site.lettering("BOX " + letter, (x, -4.27, 6.27), -0.055, (0, -0.034), _CREAM)
    site.lettering("ADELAIDE 95", (x, -4.09, 6.27), 0.029, (0, -0.027), _CREAM)


def _fern(site, x, y, z):
    """A flared terracotta pot and two fans of arching leaves."""
    p, mesh = site.p, site.mesh
    angles = [i * pi / 4 for i in range(8)]

    def ring(r, h):
        return [p(x + r * cos(a), y + r * sin(a), z + h) for a in angles]

    rim = ring(0.24, 0.36)
    mesh.rings(ring(0.16, 0), rim, 0xA35737)
    mesh.rings(rim, ring(0.25, 0.43), 0xD38959)
    for j, a in enumerate(angles):
        u, v = cos(a), sin(a)
        h = z + (0.80 if j % 2 else 1.03)
        left = p(x + 0.23 * u - 0.095 * v, y + 0.23 * v + 0.095 * u, h)
        right = p(x + 0.23 * u + 0.095 * v, y + 0.23 * v - 0.095 * u, h)
        mesh.quad(p(x - 0.04 * v, y + 0.04 * u, z + 0.34), left, right,
                  p(x + 0.04 * v, y - 0.04 * u, z + 0.34), 0x306348)
        mesh.quad(left, p(x + 0.40 * u, y + 0.40 * v, h - 0.05),
                  p(x + 0.46 * u, y + 0.46 * v, h - 0.24), right, 0x57934E)


def corporate_boxes(site, deck, pavilion):
    """One enclosed lounge and an open viewing bay beneath each green gable."""
    box = site.box
    z = deck + 0.018
    box(0, -1.39, deck, 30, 8.10, z - deck, _CARPET)
    for x in (-14.89, -5, 5, 14.89):
        _partition(site, x, z)

    # Run the windows across the paddock side of the access gallery.
    box(0, -5.43, deck, 30, 0.18, 0.92, _CREAM)
    box(0, -5.43, deck + 0.92, 30, 0.26, 0.08, _OAK)
    box(0, -5.43, 5.98, 30, 0.17, 0.12, _WALL)
    # Close the walkway at the gap between neighbouring pavilions.
    for u in (-14.93, 14.93):
        box(u, -4.81, deck, 0.12, 1.16, 0.92, _CREAM)
        box(u, -4.81, deck + 0.92, 0.14, 1.16, 0.08, _OAK)
    for u in (-15, -5, 5, 15):
        box(u * 0.995, -5.43, deck + 1, 0.135, 0.15, 5.98 - deck - 1, _CREAM)
    for j, (x, letter) in enumerate(zip(CENTRES, _BLOCKS[pavilion], strict=True)):
        trim = _TRIM[(j + pavilion) % len(_TRIM)]
        _gable(site, x, trim, letter)
        _screen(site, x, z, trim, letter)
        for dx in (-1.78, 1.78):
            box(x + dx, -5.43, deck + 1, 0.08, 0.13, 5.98 - deck - 1, _CREAM)
        for dx in (-3.89, 3.89):
            _flowers(site, x + dx, deck + 0.34)
        # Separate the lounge from its balcony with two short returns.
        # The serving hatch occupies the wider one, leaving the centre open.
        box(x + HATCH, 0.44, z, 3.42, 0.15, 6.10 - z, _WALL)
        box(x + 4.24, 0.44, z, 1.36, 0.15, 6.10 - z, _WALL)
        for dx in (-1.50, 3.56):
            box(x + dx, 0.44, z, 0.10, 0.21, 6.10 - z, _WOOD)
        box(x + 1.03, 0.44, 5.97, 5.14, 0.21, 0.13, trim)
        box(x, -1.79, 6.43, 1.75, 0.32, 0.075, _CREAM)
        for dx in (-0.65, 0.65):
            box(x + dx, -1.79, 6.505, 0.04, 0.04, 0.17, _INK)
        _monitor(site, x - 2.72, -3.75, z)
        _lounge(site, x + 2.52, z, trim)
        _fern(site, x + 4.22, -3.45, z)
        _fern(site, x - 4.28, 1.81, z)
        # Independent of the garage RNG. Keep the aisle and bar approach open.
        for side in (-1, 1):
            spectators.fan(
                site, x - 2.58 + side * 0.55, -1.64 + side * 0.18, z,
                trim if side < 0 else _CREAM, (0xE8AE7E, 0xB77352, 0xC78D62)[(j + side) % 3],
                _CREAM, side * 1.31, 1 + side * 0.04, standing=True,
            )
