"""Trackside geometry for painted circuits and the Grand Prix calendar.

All measurements are in metres in the same XY plane as Track.cells. Z is up.
Only the renderer sees this mesh. The painted collision grid stays authoritative.
"""

import math
import random
from copy import copy
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import kerbs, spectators
from .track import BARRIER, PX_PER_M, ROAD, RUNOFF

IVORY = 0xFFF0CB
RED = 0xBC4129
INK = 0x143F43
GOLD = 0xF7BB56
STEEL = 0xB8C2BA
KERB, CONCRETE, CAP = range(3)
FLAG_WIDTH, FLAG_HEIGHT = 2.16, 1.11
PENNANT_WIDTH, PENNANT_DROP = 1.91, 4.5
_CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"

# Block lettering for the enamel signs. Five bits per row, read left to right.
_LETTERS = {
    "0": (14, 17, 17, 17, 17, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "5": (31, 16, 16, 30, 1, 17, 14),
    "9": (14, 17, 17, 15, 1, 1, 14),
    "A": (14, 17, 17, 31, 17, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (15, 16, 16, 16, 16, 16, 15),
    "D": (30, 17, 17, 17, 17, 17, 30),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (15, 16, 16, 23, 17, 17, 15),
    "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "N": (17, 25, 25, 21, 19, 19, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4),
    "Z": (31, 1, 2, 4, 8, 16, 31),
    "W": (17, 17, 17, 21, 21, 21, 10),
    "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4),
}


@dataclass(frozen=True)
class _Venue:
    banner: str
    colour: int
    pines: float
    town: bool = False
    palms: bool = False
    autumn: bool = False


_VENUES = {
    "Adelaide_1995": _Venue("ADELAIDE", 0x164E94, 0.04),
    "High_Tor": _Venue("HIGH TOR", 0xA6322B, 0.94, town=True),
    "Goldstone": _Venue("GOLDSTONE", RED, 0.32),
    "Aleph_Park": _Venue("ALEPH PARK", 0x28644A, 0.08),
    "Farang": _Venue("FARANG", 0xCD602B, 0, palms=True),
    "Villa": _Venue("VILLA", 0x963738, 0.52, town=True),
    "Clementine": _Venue("CLEMENTINE", 0xBE602D, 0.15, town=True),
    "Sandwort": _Venue("SANDWORT", 0x214F77, 0.88),
    "Mozarelli": _Venue("MOZARELLI", 0xAC2323, 0.80, town=True),
    "Marin_Beach": _Venue("MARIN BEACH", 0x11778A, 0.09, palms=True),
    "Azelia": _Venue("AZELIA", 0x9A365A, 0.25, autumn=True),
    "Del_Lago": _Venue("DEL LAGO", 0x295684, 0.38, town=True),
    "Mizuki": _Venue("MIZUKI", 0xA23227, 0.65, autumn=True),
    "Jasmine": _Venue("JASMINE", 0x486E70, 0, town=True, palms=True),
}


class _Mesh:
    def __init__(self, grandstands=None, spectators=None):
        self.faces = []
        self.grandstands = grandstands
        self.spectators = spectators
        self.seats = []
        self.colours = []
        self.finish = []
        self.flex = []
        self.cloth = []
        self.sprays = []
        self.bark_edges = []
        self.foundations = []
        self.posters = []
        self.slabs = []

    def quad(self, a, b, c, d, paint, shine=0):
        self.faces.extend(((a, b, c), (a, c, d)))
        self.colours.extend((paint, paint))
        self.finish.extend((shine, shine))

    def slab(self, kind, start, end, bottom=0, top=1):
        """Map the preceding quad along the road and across the kerb or up the wall.

        Encode half-metre stations, surface and transverse position in the
        unused polish slot. Decode before interpolation, leaving normals and
        printed artwork intact. Keep negative pit stations in the same run.
        """
        # Keep one continuous coordinate across each face, even on a long
        # imported route. The encoded range lies below the first wind tag.
        origin = (min(start, end) + 256) // 8192 * 8192
        u = 16 + 8 * round(2 * (start + 256 - origin)) + 2 * kind
        v = u + 8 * round(2 * (end - start))
        self.slabs.append((len(self.faces) - 2, u + bottom, v + bottom, v + top, u + top))

    def flexible(self, a, b, c, d, paint, start, end, *, cloth=None, hanging=False):
        """Wind weights at the two ends of a strip, from pinned to free.

        In units of 1/1024 of specularity, values below 1 are reserved for
        slabs, 1..2 for foliage and 3..4 for fabric.
        """
        tag = 3 if cloth is not None else 1
        if cloth is not None:
            self.cloth.append((len(self.faces), *cloth, hanging))
        self.flex.append((len(self.faces), (tag + start) / 1024, (tag + end) / 1024))
        self.quad(a, b, c, d, paint)

    def poster(self, a, b, c, d, layer, left=0, right=1):
        """Clockwise from top left. A print may span several curved wall panels."""
        self.posters.append((len(self.faces), layer, left, right))
        self.quad(a, b, c, d, 0)

    def spray(self, a, b, c, d, paint, layer):
        """A two-sided leaf cluster, from the two lower corners upwards."""
        self.sprays.append((len(self.faces), layer))
        self.quad(a, b, c, d, paint)

    def rings(self, bottom, top, paint):
        for j in range(len(top)):
            self.quad(bottom[j - 1], bottom[j], top[j], top[j - 1], paint)

    def bark(self, bottom, top, paint):
        """A tapered limb. Pair adjacent sides to smooth the lighting around it."""
        first = len(self.faces)
        self.rings(bottom, top, paint)
        for face in range(first, len(self.faces), 2):
            self.bark_edges.append((face, face + 2 if face + 2 < len(self.faces) else first))

    def foundation(self, start, x, y):
        self.foundations.append((start, len(self.faces), x, y))

    def vertices(self, terrain=None, *, unit_materials=False):
        if not self.faces:
            return np.empty((0, 10), np.float32)
        xyz = np.asarray(self.faces, np.float32)
        if self.seats:
            # Each group follows the same level foundation as its supporting
            # bench or rail. Freestanding groups follow the terrain individually.
            seats = np.asarray(self.seats, dtype="f4")
            supports = seats[:, 0]
            if terrain is not None:
                lift = terrain.sample(seats[:, 1], seats[:, 2])
        if terrain is not None:
            # Rails and kerbs follow every rise. Structures stay level on a plinth,
            # only the feet of posts extend down to the sloping ground beneath them.
            z = terrain.sample(xyz[:, :, 0], xyz[:, :, 1])
            if self.foundations:
                anchors = np.asarray(self.foundations)[:, 2:]
                heights = terrain.sample(anchors[:, 0], anchors[:, 1])
                for (a, b, _, _), base in zip(self.foundations, heights, strict=True):
                    feet = xyz[a:b, :, 2] == 0
                    base = z[a:b][feet].max(initial=base)
                    z[a:b] = np.where(feet, z[a:b], base)
                    if self.seats:
                        start, end = supports.searchsorted((a, b))
                        # Fans standing on grass follow the slope at their shoes.
                        above_ground = seats[start:end, 3] > 0
                        lift[start:end][above_ground] = base
            xyz[:, :, 2] += z
            if self.seats:
                seats[:, 3] += lift
        if self.seats:
            self.spectators.extend(seats[:, 1:])
        normal = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
        lengths = np.linalg.norm(normal, axis=1, keepdims=True)
        normal /= np.maximum(lengths, 1e-10)
        packed = np.asarray(self.colours, np.uint32)
        rgb = (packed[:, None] >> (16, 8, 0)) & 255
        result = np.empty((*xyz.shape[:2], 10), np.float32)
        result[:, :, :3] = xyz
        result[:, :, 3:6] = normal[:, None, :]
        result[:, :, 6:9] = rgb[:, None, :] / 255
        result[:, :, 9] = np.asarray(self.finish)[:, None]
        if self.bark_edges:
            # Each side ends at the start of the next. Average only around
            # the limb, keeping the bend or flare between rings distinct.
            left, right = np.asarray(self.bark_edges).T
            radial = normal[left] + normal[right + 1]
            radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-10)
            result[left, 1:, 3:6] = radial[:, None]
            result[left + 1, 1, 3:6] = radial
            result[right, 0, 3:6] = result[right + 1, 0, 3:6] = result[right + 1, 2, 3:6] = radial
            # The rigid material follows the foliage and flag weight ranges.
            result[left, :, 9] = result[left + 1, :, 9] = 5 / 1024
        if self.slabs:
            faces, a, b, c, d = np.asarray(self.slabs).T
            index = faces.astype(np.intp)
            result[index, :, 9] = np.column_stack((a, b, c)) / 2**28
            result[index + 1, :, 9] = np.column_stack((a, c, d)) / 2**28
        if self.flex:
            # Both triangles and neighbouring panels share the same edge weights.
            faces, start, end = np.asarray(self.flex).T
            index = faces.astype(np.intp)
            result[index, :, 9] = np.column_stack((start, end, end))
            result[index + 1, :, 9] = np.column_stack((start, end, start))
        if self.cloth:
            # Cloth replaces the flat-shaded normal with its span axis and v.
            # Pack them on the unit sphere to keep the same vertex layout.
            faces, x, y, top, bottom, hanging = np.asarray(self.cloth).T
            index = faces.astype(np.intp)
            axis = np.column_stack((x, y))
            axis /= np.linalg.norm(axis, axis=1, keepdims=True)
            top = np.where(hanging, -0.2 - 0.6 * top, 0.6 * top)
            bottom = np.where(hanging, -0.2 - 0.6 * bottom, 0.6 * bottom)
            a = np.column_stack((axis * np.sqrt(1 - top**2)[:, None], top))
            b = np.column_stack((axis * np.sqrt(1 - bottom**2)[:, None], bottom))
            result[index, :, 3:6] = np.stack((a, a, b), axis=1)
            result[index + 1, :, 3:6] = np.stack((a, b, b), axis=1)
        if self.sprays:
            # Negative polish encodes the texture layer and the two UV bits.
            # Keep the RGB channels available for individual canopy colours.
            index, layer = np.asarray(self.sprays).T
            result[index, :, 9] = -4 * layer[:, None] - (1, 2, 4)
            result[index + 1, :, 9] = -4 * layer[:, None] - (1, 4, 3)
            if unit_materials:
                # Painted circuits keep all material channels in [0, 1].
                # Store the same corner bits in a band above bark and cloth.
                for faces in (index, index + 1):
                    result[faces, :, 9] = (6 - result[faces, :, 9] / 64) / 1024
        # Printed faces carry UV and a negative layer tag in the RGB slot.
        for i, layer, left, right in self.posters:
            result[i : i + 2, :, 6:8] = (
                ((left, 0), (right, 0), (right, 1)),
                ((left, 0), (right, 1), (left, 1)),
            )
            result[i : i + 2, :, 8] = -1 - layer
        if (lengths < 1e-10).any():
            result = result[lengths[:, 0] >= 1e-10]
        return result.reshape(-1, 10)


class _Site:
    """Local X runs along a structure, local +Y faces the track."""

    def __init__(self, mesh, centre, front):
        self.mesh = mesh
        self.ox, self.oy = map(float, centre)
        self.vx, self.vy = map(float, front)

    def p(self, x, y, z):
        return self.ox + self.vy * x + self.vx * y, self.oy - self.vx * x + self.vy * y, z

    def box(self, x, y, z, w, d, h, colour, shine=0):
        a, b = x - w / 2, x + w / 2
        u, v = y - d / 2, y + d / 2
        p = self.p
        top = p(a, u, z + h), p(b, u, z + h), p(b, v, z + h), p(a, v, z + h)
        q = self.mesh.quad
        q(*top, colour, shine)
        for i in range(4):
            f, g = top[i - 1], top[i]
            q((*f[:2], z), (*g[:2], z), g, f, colour, shine)
        if z > 0:
            q(*[(*v[:2], z) for v in reversed(top)], colour, shine)

    def lettering(self, word, centre, dx, dy, colour):
        """Paint strips on a flat or raked sign, using a 5 x 7 stencil."""
        ox, oy, oz = centre

        def at(x, y):
            return self.p(
                ox + dx * (x - (6 * len(word) - 1) / 2), oy + dy[0] * (y - 3.5), oz + dy[1] * (y - 3.5)
            )

        for n, char in enumerate(word):
            for y, row in enumerate(_LETTERS.get(char, ())):
                start = None
                for x in range(6):
                    if x < 5 and row & (16 >> x):
                        if start is None:
                            start = 6 * n + x
                    elif start is not None:
                        end = 6 * n + x
                        self.mesh.quad(
                            at(start, y), at(end, y), at(end, y + 1), at(start, y + 1), colour
                        )
                        start = None

    def sign(self, name, colour, width, base, depth=1.35):
        # A slight rake keeps the sponsor boards legible from overhead.
        p = self.p
        half = width / 2
        h = base + depth
        for x in (-half + 0.36, half - 0.36):
            self.box(x, -0.20, 0, 0.11, 0.11, h - 0.12, 0x5C5442)
        self.mesh.quad(
            p(-half, -0.36, h), p(half, -0.36, h), p(half, 0.36, base), p(-half, 0.36, base), colour
        )
        self.lettering(
            name,
            (0, 0.023, (base + h) / 2),
            min((width - 1) / (6 * len(name) - 1), depth * 0.151),
            (0.079, -depth * 0.11),
            IVORY if colour != IVORY else INK,
        )

    def flag(self, x, y, height, colour):
        self.box(x, y, 0, 0.085, 0.085, height + 0.12, STEEL, 0.25)

        # Three stitched panels. Subdivide along the fly for the shorter ripples.
        def edge(u, v):
            return self.p(x + FLAG_WIDTH * u, y, height - FLAG_HEIGHT * v)

        for i in range(16):
            left, right = i / 16, (i + 1) / 16
            for k, shade in enumerate((colour, IVORY, colour)):
                top, bottom = k / 3, (k + 1) / 3
                self.mesh.flexible(
                    edge(left, top),
                    edge(right, top),
                    edge(right, bottom),
                    edge(left, bottom),
                    shade,
                    left,
                    right,
                    cloth=(self.vy, -self.vx, top, bottom),
                )


def _cell(track, xy):
    """Outside the canvas is neither painted wall nor usable runoff."""
    x, y = np.moveaxis(np.floor(xy * PX_PER_M).astype(np.int32), -1, 0)
    rows, cols = track.cells.shape
    valid = (x >= 0) & (y >= 0) & (x < cols) & (y < rows)
    return np.where(valid, track.cells[y.clip(0, rows - 1), x.clip(0, cols - 1)], 255)


def _borders(track):
    """Probe the raster from both sides. Missing wall samples stay missing."""
    route = np.asarray(track.route)

    def unit_chord(r):
        span = np.roll(route, -r, 0) - np.roll(route, r, 0)
        return span / np.maximum(1e-8, np.linalg.norm(span, axis=1, keepdims=True))

    tangent = unit_chord(6)
    broad = unit_chord(min(12, len(route) // 5))
    into = np.roll(broad, 14, 0)
    out = np.roll(broad, -14, 0)
    bend = into[:, 0] * out[:, 1] - into[:, 1] * out[:, 0]
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    samples = np.arange(0.0, 36, 0.125)
    for side in (-1, 1):
        n = normal * side
        # Bound temporary arrays on larger imports.
        cells = np.empty((len(route), len(samples)), dtype=np.uint8)
        for first in range(0, len(route), 512):
            sl = slice(first, first + 512)
            cells[sl] = _cell(track, route[sl, None, :] + n[sl, None, :] * samples[None, :, None])
        wall = cells == BARRIER
        near = samples[np.argmax(wall, axis=1)] - 0.0625
        rail = route + n * (near + 0.355)[:, None]
        rail[~wall.any(axis=1)] = np.nan
        rail = sum(np.roll(rail, k, 0) for k in range(-2, 3)) * 0.2
        edge = samples[np.argmax(cells != ROAD, axis=1)]
        edge = np.maximum.reduce([np.roll(edge, k) for k in range(-2, 3)]) + 0.38
        # Anti-cut kerbs are optional. Check along and across the whole segment
        # so they cannot jump across a pit branch or a tight hairpin.
        lip = (route + n * edge[:, None])[::2]
        right = lip + 1.20 * n[::2]
        cross = lip[:, None] + (right - lip)[:, None] * np.linspace(0, 1, 7)[None, :, None]
        delta = np.roll(cross, 1, 0) - cross
        curves = (side * bend[::2] > 0.145) & (np.linalg.norm(delta, axis=2).max(axis=1) < 4)
        for u in np.linspace(0, 1, 13):
            curves &= (_cell(track, cross + u * delta) == RUNOFF).all(axis=1)
        yield rail[::2], n[::2], lip, curves


def _closed_rails(track, edges):
    """Only use folded steel rails along continuous bands of black paint."""
    covered = np.zeros_like(track.cells, dtype=bool)
    for rail, _, _, _ in edges:
        if not np.isfinite(rail).all():
            return False
        delta = np.roll(rail, 1, 0) - rail
        if np.linalg.norm(delta, axis=1).max() > 5:
            return False
        path = rail[:, None] + delta[:, None] * np.linspace(0, 1, 17)[None, :, None]
        cells = _cell(track, path)
        if (cells == BARRIER).mean() < 0.98 or (cells == 255).any():
            return False
        x, y = (path.reshape(-1, 2) * PX_PER_M).astype(int).T
        covered[y, x] = True
    # Both rails may look continuous even when a third isolated wall, island
    # or branch is present. Preserve these features with exact extrusion.
    for axis in (0, 1):
        a = np.swapaxes(covered, 0, axis)
        source = a.copy()
        for i in range(1, 5):
            a[i:] |= source[:-i]
            a[:-i] |= source[i:]
    return (
        not (covered & (track.cells == ROAD)).any() and not (~covered & (track.cells == BARRIER)).any()
    )


def _painted_walls(mesh, track):
    """Extrude exposed faces and cap horizontal runs in arbitrary black art.

    Merge adjacent faces, but split long runs on slopes so a crest is preserved.
    No gap, dead end, pit branch or isolated obstacle is inferred from a route.
    """
    wall = track.cells == BARRIER
    step = 4 if "height" in track.layers else wall.size

    def runs(mask):
        rows, x = np.where(np.diff(np.pad(mask, ((0, 0), (1, 1))), axis=1))
        for y, a, b in zip(rows[::2].tolist(), x[::2].tolist(), x[1::2].tolist(), strict=True):
            for start in range(a, b, step):
                yield start / PX_PER_M, min(b, start + step) / PX_PER_M, y / PX_PER_M

    size = 1 / PX_PER_M
    h = 0.90
    for a, b, y in runs(wall):
        mesh.quad((a, y, h), (b, y, h), (b, y + size, h), (a, y + size, h), 0xE7DFCA)
        mesh.slab(CAP, a, b)
    for swap, mask in enumerate((wall, wall.T)):
        padded = np.pad(mask, ((1, 1), (0, 0)))
        for side, adjacent in enumerate((padded[:-2], padded[2:])):
            for a, b, y in runs(mask & ~adjacent):
                y += side * size
                p, q = ((y, a), (y, b)) if swap else ((a, y), (b, y))
                if swap != side:
                    p, q = q, p
                mesh.quad((*p, 0), (*q, 0), (*q, h), (*p, h), 0xA4ACAA, 0.10)
                mesh.slab(CONCRETE, p[swap], q[swap])


def _street_wall(mesh, rail, n, colour):
    """Concrete blocks with a cap and steel catch fencing along the collision strip."""
    reverse = np.linalg.det((rail[1] - rail[0], n[0])) < 0
    front, back = rail - n * 0.24, rail + n * 0.40
    for i, xy in enumerate(rail):
        a, b = (i, i - 1) if reverse else (i - 1, i)
        paint = (IVORY, colour, IVORY, 0xC7C6BB)[i // 6 % 4]
        mesh.quad((*front[a], 0), (*front[b], 0), (*front[b], 1), (*front[a], 1), paint)
        mesh.slab(CONCRETE, 2 * a, 2 * b)
        mesh.quad((*front[a], 1), (*front[b], 1), (*back[b], 1), (*back[a], 1), 0xDEDCCF)
        mesh.slab(CAP, 2 * a, 2 * b)
        mesh.quad((*back[b], 0), (*back[a], 0), (*back[a], 1), (*back[b], 1), 0xA7AAA3)
        mesh.slab(CONCRETE, 2 * b, 2 * a)
        if i % 2 == 0:
            _Site(mesh, xy, -n[i]).box(0, 0, 1, 0.095, 0.095, 2.22, 0x636B71, 0.15)
        for z in (1.46, 2.03, 2.60, 3.16):
            mesh.quad((*rail[a], z), (*rail[b], z), (*rail[b], z + 0.034), (*rail[a], z + 0.034), 0x596165)


def _armco(mesh, rail, n, lip, curves, closed=True, *, legacy_kerbs=True):
    # Galvanised W-section. The folds catch highlights at shallow camera angles.
    section = (
        (0, 0.12, 0x697270),
        (-0.11, 0.22, 0xF1EBDA),
        (-0.11, 0.31, 0xBFC7C0),
        (0, 0.40, 0x616D68),
        (-0.11, 0.50, 0xF1EBDA),
        (-0.11, 0.59, 0xADB8B2),
        (0, 0.68, 0x57645F),
        (-0.09, 0.78, 0xD5D7C8),
        (-0.09, 0.87, 0xE6E5D7),
        (0.09, 0.87, 0x66716C),
        (0.09, 0.12, 0x818A7D),
    )
    points = rail[:, None, :] + n[:, None, :] * np.array([s[0] for s in section])[None, :, None]
    # The two sides of the road require opposite triangle winding.
    reverse = np.linalg.det((lip[1] - lip[0], n[0])) < 0
    for i, (x, y) in enumerate(rail):
        a, b = (i, i - 1) if reverse else (i - 1, i)
        if closed and i % 2 == 0:
            s = _Site(mesh, (x, y), -n[i])
            s.box(0, -0.19, 0, 0.16, 0.19, 0.96, 0x6F7970, 0.18)
            s.box(0, -0.19, 0.96, 0.18, 0.20, 0.03, 0xDED9C8, 0.2)
        for k, (_, z, c) in enumerate(section[:-1] if closed else ()):
            z1 = section[k + 1][1]
            mesh.quad(
                (*points[a, k], z),
                (*points[b, k], z),
                (*points[b, k + 1], z1),
                (*points[a, k + 1], z1),
                c,
                0.23,
            )
        if legacy_kerbs and curves[i]:
            colour = RED if i % 2 else IVORY
            for l, r, za, zb in [
                (0, 0.3, 0.018, 0.105),
                (0.3, 1.05, 0.105, 0.12),
                (1.05, 1.20, 0.12, 0.012),
            ]:
                mesh.quad(
                    (*(lip[a] + l * n[a]), za),
                    (*(lip[b] + l * n[b]), za),
                    (*(lip[b] + r * n[b]), zb),
                    (*(lip[a] + r * n[a]), zb),
                    colour,
                )
                mesh.slab(KERB, 2 * a, 2 * b, l / 1.20, r / 1.20)


def _campaign_kerbs(mesh, patches):
    # A thin painted face sits above the terrain triangles. The little
    # cross-section ramps use the same width as the contact profile.
    profile = ((0, 0.012), (kerbs.RAMP, 0.012 + kerbs.HEIGHT),
               (kerbs.WIDTH - kerbs.RAMP, 0.012 + kerbs.HEIGHT), (kerbs.WIDTH, 0.012))
    neighbours = {patch.index: patch for patch in patches}
    for patch in patches:
        before, after = neighbours.get(patch.index - 1), neighbours.get(patch.index + 1)
        r, g, b = patch.colour
        colour = (r << 16) | (g << 8) | b
        left = [(*patch.end(across, -1, before), z) for across, z in profile]
        right = [(*patch.end(across, 1, after), z) for across, z in profile]
        for i in range(len(profile) - 1):
            quad = (left[i], right[i], right[i + 1], left[i + 1])
            mesh.quad(*(quad if patch.side > 0 else quad[::-1]), colour)
            lo, hi = profile[i][0] / kerbs.WIDTH, profile[i + 1][0] / kerbs.WIDTH
            if patch.side < 0:
                lo, hi = hi, lo
            mesh.slab(KERB, patch.index, patch.index + 1, lo, hi)


def _spectator(site, x, y, z, coat, skin, hat, rng, flag=None):
    size = rng.uniform(0.91, 1.07)
    spectators.fan(site, x, y, z, coat, skin, hat, 3.1 * (size - 0.99), size, flag=flag)


def _parasol(site, x, y, z, colour):
    site.box(x, y, z, 0.036, 0.036, 1.52, STEEL)

    def point(j, r, h):
        a = j * math.tau / 10
        return site.p(x + math.cos(a) * r, y + math.sin(a) * r, z + h)

    for i in range(10):
        site.mesh.quad(
            point(i, 0.72, 1.30),
            point(i + 1, 0.72, 1.30),
            point(i + 1, 0.025, 1.54),
            point(i, 0.025, 1.54),
            colour if i % 2 else IVORY,
        )


def _stand(site, rng, colour):
    """Open bleachers with canvas sunshade, timber seats and a crowd in coats."""
    if site.mesh.grandstands is not None:
        site.mesh.grandstands.append((site.ox, site.oy))
    box = site.box
    coat = (RED, INK, GOLD, IVORY, IVORY, 0x5A84AE, 0x69785A, 0xBB7858, 0x293747, 0x7A7162)
    hats = (IVORY, 0x2A2821, 0xCFA178, 0xAF876B, 0x53372B, 0xE8C396)
    flags = spectators.sections(site, 6, (range(2, 7), range(11, 16), range(21, 26), range(29, 34)))
    for i in range(7):
        y = 2.8 - i * 0.9
        z = 0.55 + i * 0.47
        box(0, y, 0, 30, 0.9, z, 0x8B806C)
        box(0, y - 0.16, z, 29.8, 0.38, 0.35, 0xB89D73)
        for j in range(36):
            if j in (8, 18, 27) or rng.random() < 0.14:
                continue
            x = (j - 17.5) * 0.81 + rng.uniform(-0.06, 0.06)
            parasol = i in (1, 3) and j % 5 == 1
            _spectator(
                site,
                x,
                y - 0.16,
                z + 0.35,
                rng.choice(coat),
                rng.choice((0xD79D6C, 0xA36A46, 0xE6B484)),
                rng.choice(hats),
                rng,
                flag=None if parasol else flags.get((i, j)),
            )
            if parasol and rng.random() < 0.55:
                _parasol(site, x + 0.35, y, z + 0.25, rng.choice((RED, INK, GOLD, 0x6797B6)))
    for x in (-14.7, -7.4, 0, 7.4, 14.7):
        box(x, -3.6, 0, 0.13, 0.14, 6.2, INK)
        box(x, -1.3, 0, 0.09, 0.09, 6.2, STEEL)
        box(x, 3.4, 0, 0.10, 0.10, 1.65, STEEL)
    box(0, 3.4, 1.65, 29.55, 0.08, 0.08, IVORY)
    for i in range(15):
        stripe = colour if i % 2 else IVORY
        box((i - 7) * 2, -2.42, 6.17, 2, 3.22, 0.18, stripe)
        box((i - 7) * 2, -0.82, 5.89, 2, 0.095, 0.28, stripe)
    for x in (-14, 12):
        site.flag(x, -3.65, 8.15, colour)


def _press_box(site):
    box = site.box
    box(0, 0, 0, 10, 5, 3.4, IVORY)
    box(0, 0, 3.4, 11.5, 5.75, 0.23, INK)
    box(0, 0, 3.63, 10, 5, 2.65, 0x476269, 0.45)
    for x in range(-5, 6, 2):
        box(x, 0, 3.63, 0.13, 5.1, 2.65, IVORY)
    box(0, 0, 6.28, 11.4, 5.7, 0.28, RED)
    box(0, 0, 6.56, 11, 5.4, 0.09, IVORY)
    site.lettering("GP1", (0, 0, 6.68), -0.45, (-0.51, 0), INK)
    site.flag(-5, 2.6, 9.4, RED)


def _terrace(site, rng):
    """Two-storey shopfronts with shaded verandas on the city side of East Terrace."""
    box = site.box
    trim = rng.choice((INK, 0x733C35, 0x344A58))
    stone = rng.choice((0xCF9266, 0xE5B888, 0xDEAA70, 0xBD7956))
    box(0, 0, 0, 22, 8, 8.3, stone)
    box(0, 0, 8.3, 22.4, 8.4, 0.32, IVORY)
    box(0, 4, 7.65, 22, 0.35, 0.19, IVORY)
    box(0, 4, 8.6, 7, 0.38, 0.62, stone)
    box(0, 5.5, 3.48, 22, 3.3, 0.24, trim)
    box(0, 7, 3.14, 22, 0.15, 0.36, IVORY)
    for x in range(-10, 11, 4):
        box(x, 4, 0.2, 3.2, 0.14, 2.85, 0x293B42, 0.32)
        box(x, 6.9, 0, 0.16, 0.16, 3.22, trim)
        box(x, 4, 4.4, 1.73, 0.14, 2.45, 0x354A52, 0.28)
        box(x, 4, 4.23, 2.08, 0.5, 0.22, IVORY)
        box(x, 4, 6.85, 2.08, 0.5, 0.22, IVORY)


def _billboard(site, title, colour, width):
    """Twin enamel boards mark the end of the home straight."""
    for sign in (-1, 1):
        x = sign * (width / 2 - 0.7)
        site.box(x, 0, 0, 0.34, 0.34, 6.7, 0x525B59, 0.16)
        site.box(x, 0, 0, 0.76, 0.76, 0.52, 0xBDB5A5)
        site.flag(x, 0, 8.85, colour)
    site.box(0, 0, 2.85, width, 0.52, 3.85, IVORY)
    site.box(0, 0.25, 3.00, width - 0.3, 0.10, 3.55, colour)
    site.lettering(title, (0, 0.323, 4.73), (width - 1.75) / (len(title) * 6 - 1), (0, -0.364), IVORY)
    site.box(0, -0.28, 4.91, width, 0.11, 0.13, 0x5F7166)


def _crown(mesh, rng, x, y, r, base, height, profile, colours, sides):
    phase = rng.random() * math.tau
    angles = [phase + j * math.tau / sides for j in range(sides)]
    prev = None
    for k, (radius, z) in enumerate(profile):
        ring = []
        for angle in angles:
            span = radius * r * rng.uniform(0.83, 1.16)
            ring.append(
                (
                    x + span * math.cos(angle),
                    y + span * math.sin(angle),
                    base + z * height + rng.uniform(-0.12, 0.12),
                )
            )
        if prev:
            for j in range(sides):
                mesh.flexible(
                    prev[j], ring[j], ring[j - 1], prev[j - 1], colours[k - 1],
                    (k - 1) / (len(profile) - 1), k / (len(profile) - 1),
                )
        prev = ring


def _palm(site, rng):
    """Lean the trunk toward a crown of folded, tapering fronds."""
    height = rng.uniform(8, 12)
    lean = rng.uniform(-1.8, 1.8)
    p = site.p

    def ring(z, r):
        return [
            p(
                lean * (z / height) ** 2 + r * math.cos(j * math.pi / 3),
                r * math.sin(j * math.pi / 3),
                z,
            )
            for j in range(6)
        ]

    prev = ring(0, 0.33)
    for f, r in ((0.36, 0.22), (0.80, 0.14), (1, 0.28)):
        end = ring(f * height, r)
        site.mesh.bark(prev, end, 0x896D46)
        prev = end
    for j in range(13):
        angle = j * 2.4
        c, s = math.cos(angle), math.sin(angle)
        span = rng.uniform(2.9, 4.2)
        tip = (j / 12 - 0.56) * 4
        leaf = rng.choice((0x4C793F, 0x517C35, 0x436B37, 0x65894A))
        prev = None
        last = 0
        for d, r, z in [(0, 0.05, 0), (0.37, 0.34, 1), (0.72, 0.48, 0.85), (1, 0.02, -0.65)]:
            line = [
                p(
                    lean + c * span * d - s * v,
                    s * span * d + c * v,
                    height + z + tip * d - abs(v) * 0.75,
                )
                for v in (-r, 0, r)
            ]
            if prev:
                for k in (0, 1):
                    site.mesh.flexible(prev[k], line[k], line[k + 1], prev[k + 1], leaf, last, d)
            prev = line
            last = d


def _house(site, rng, alpine):
    """Stucco houses and tiled roofs beyond the barriers."""
    wall = rng.choice((0xF6D59F, 0xE8A577, 0xF7E5BC, 0xDBB389)) if not alpine else IVORY
    roof = rng.choice((0xA44729, 0xBA5D37, 0x873A24)) if not alpine else 0x5F4536
    shutter = rng.choice((0x285952, 0x28414C, 0x385C67)) if not alpine else 0x623C29
    floors = 2 if alpine else rng.choice((2, 3))
    h = floors * 3.1
    box, p = site.box, site.p
    box(0, 0, 0, 11, 6.2, h, wall)
    box(0, 0, h - 0.24, 11.6, 6.5, 0.24, shutter)
    for side in (1, -1):
        slope = [
            p(-6 * side, side * 3.65, h),
            p(-6 * side, side * 0.1, h + 2.1),
            p(6 * side, side * 0.1, h + 2.1),
            p(6 * side, side * 3.65, h),
        ]
        site.mesh.quad(*slope, roof)
        site.mesh.quad(
            p(side * 5.5, side * -3.1, h),
            p(side * 5.5, side * 3.1, h),
            p(side * 5.5, side * 0.1, h + 2.1),
            p(side * 5.5, side * -0.1, h + 2.1),
            wall,
        )
    box(0, 0, h + 2, 12, 0.32, 0.2, roof)
    box(-3.7, 0.9, h, 0.8, 0.8, 2.9, wall)
    box(-3.7, 0.9, h + 2.9, 1.0, 1.0, 0.22, roof)
    box(0, 3.1, 0, 1.6, 0.24, 2.4, shutter)
    for row in range(floors):
        for x in (-4, -1.35, 1.35, 4):
            z = 0.85 + row * 3.1
            if row == 0 and abs(x) < 2:
                continue
            box(x, 3.1, z, 1.16, 0.1, 1.75, 0x334953, 0.35)
            box(x, 3.1, z, 0.09, 0.16, 1.75, IVORY)
            for dx in (-0.86, 0.86):
                box(x + dx, 3.1, z, 0.54, 0.21, 1.75, shutter)
            box(x, 3.1, z - 0.09, 1.4, 0.38, 0.13, IVORY)
    if alpine:
        box(0, 3.56, 3.1, 11.4, 1.3, 0.24, shutter)
        box(0, 4, 4, 11.4, 0.12, 0.16, shutter)
        for j in range(-13, 14):
            box(j * 0.42, 4, 3.3, 0.24, 0.13, 0.77, shutter)


def _broadleaf(mesh, rng, x, y, r, base, height, colours, sides):
    """Overlapping fans from the shaded forks to the sunlit tips.

    One phase and ten samples per side match the old five rings, so changing
    the silhouette leaves every subsequent species and planting site intact.
    """
    phase = rng.random() * math.tau
    for j in range(sides):
        level = j / (sides - 1)
        angle = phase + 2.4 * j + rng.uniform(-0.28, 0.28)
        u, v = math.cos(angle), math.sin(angle)
        reach = r * rng.uniform(0.22, 0.49) * (1.15 - level)
        cx, cy = x + reach * u, y + reach * v
        slope = r * rng.uniform(0.39, 0.69) * (-0.75 if j % 3 == 1 else 1.0)
        width = r * rng.uniform(0.81, 1.09)
        head = width * rng.uniform(0.76, 0.98)
        lower = base + height * (rng.uniform(1.14, 2.04) + 2.2 * level)
        upper = base + height * (rng.uniform(6.18, 7.56) + 2.2 * level)
        roll = height * rng.uniform(-0.95, 0.95)
        ink = colours[min(3, int(2.65 * level + rng.random()))]
        layer = int(rng.random() * 4)
        mesh.spray(
            (cx + u * slope + v * width, cy + v * slope - u * width, lower - roll),
            (cx + u * slope - v * width, cy + v * slope + u * width, lower + roll),
            (cx - u * slope - v * head, cy - v * slope + u * head, upper + roll),
            (cx - u * slope + v * head, cy - v * slope - u * head, upper - roll),
            ink,
            layer,
        )


def _grove(mesh, track, rng, reserved, venue):
    """Keep even the tallest trees clear of the track in the oblique view."""
    if min(track.width, track.height) < 16:
        return
    from .adelaide_trees import branch as limb

    occupied = np.zeros_like(track.cells, dtype=bool)
    leaves = random.Random(1977)
    road = track.cells == ROAD
    # A boundary belt gives the chase view a continuous tree line.
    belt = [(x, y) for x in range(8, int(track.width) - 8, 6) for y in (8, track.height - 8)]
    belt += [(x, y) for y in range(8, int(track.height) - 8, 6) for x in (8, track.width - 8)]
    if track.wall_gap is None:
        inner = [(rng.uniform(7, track.width - 7), rng.uniform(7, track.height - 7)) for _ in range(680)]
    else:
        # Keep the park trees alongside the roads on large urban layouts.
        # A sparse perimeter still screens the distant horizon.
        belt = belt[::2]
        inner = []
        for i in range(0, len(track.route), 15):
            dx, dy = track._direction(i)
            x, y = track.route[i]
            for side in (-1, 1):
                distance = side * rng.uniform(29, 51)
                px, py = x - dy * distance, y + dx * distance
                if 8 < px < track.width - 8 and 8 < py < track.height - 8:
                    inner.append((px, py))
    for x, y in belt + inner:
        r = rng.uniform(2.8, 5.7)
        if any(math.hypot(cx - x, cy - y) < radius + r for cx, cy, radius in reserved):
            continue
        i, j = int(x * PX_PER_M), int(y * PX_PER_M)
        margin = math.ceil((r + 21) * PX_PER_M)
        if (
            occupied[j, i]
            or track.cells[j, i] != RUNOFF
            or road[max(0, j - margin) : j + margin, max(0, i - margin) : i + margin].any()
        ):
            continue
        occupied[j - 8 : j + 8, i - 8 : i + 8] = True
        first = len(mesh.faces)
        tree = _Site(mesh, (x, y), (0, 1))
        if venue.palms and rng.random() < 0.70:
            _palm(tree, rng)
            mesh.foundation(first, x, y)
            continue
        trunk = [
            (0.27 * math.cos(j * math.tau / 5), 0.27 * math.sin(j * math.tau / 5))
            for j in range(5)
        ]
        mesh.bark(
            [tree.p(u, v, 0) for u, v in trunk],
            [tree.p(u * 0.55, v * 0.55, 4.5) for u, v in trunk],
            0x65513B,
        )
        pine = rng.random() < venue.pines
        height = rng.uniform(1.05, 1.46)
        # Account for the outer corners of the fans at the map boundary.
        r = min(r, .57 * min(x, track.width - x, y, track.height - y))
        if pine:
            profile = [
                (0.09, 1.2),
                (0.9, 1.3),
                (0.43, 3.5),
                (0.74, 3.6),
                (0.30, 5.5),
                (0.62, 5.65),
                (0.22, 7.7),
                (0.38, 7.8),
                (0.01, 10.45),
            ]
            colours = (
                0x233E32,
                0x315442,
                0x325643,
                0x3C6449,
                0x345B45,
                0x416E52,
                0x335F48,
                0x527D55,
            )
            # Keep the shaded core well inside the broken skirt of each
            # whorl. Drooping boughs hide the joins between the tiers.
            _crown(mesh, rng, x, y, r * 0.56, 0, height, profile, colours, 7)
            for tier, reach in enumerate((1.0, 0.82, 0.63, 0.43)):
                span = r * reach
                for k in range(7):
                    angle = k * math.tau / 7 + tier * 2.4 + leaves.uniform(-0.15, 0.15)
                    u, v = math.cos(angle), math.sin(angle)
                    long = span * leaves.uniform(0.94, 1.24)
                    wide = span * leaves.uniform(0.45, 0.62)
                    z = (1.02 + 2.02 * tier + leaves.uniform(-0.38, 0.38)) * height
                    rise = height * leaves.uniform(2.86, 3.62)
                    mesh.spray(
                        (x + long * u - wide * v, y + long * v + wide * u, z),
                        (x + long * u + wide * v, y + long * v - wide * u, z),
                        (x + 0.56 * wide * v, y - 0.56 * wide * u, z + rise),
                        (x - 0.56 * wide * v, y + 0.56 * wide * u, z + rise),
                        colours[tier * 2 + 1],
                        4 + k % 4,
                    )
        else:
            colours = rng.choice(
                (
                    (0x384927, 0x476334, 0x628444, 0x79924B),
                    (0x2F4C36, 0x456843, 0x567C4D, 0x658D54),
                    (0x455428, 0x586D35, 0x7B8F40, 0x8C9A51),
                )
            )
            if venue.autumn:
                colours = rng.choice(
                    ((0x7E3024, 0xAA4123, 0xCA5830, 0xE5903E), (0x896203, 0xBD7A15, 0xD89B23, 0xF3BC62))
                )
            _broadleaf(mesh, rng, x, y, r, 0, height, colours, 7)
            for branch in range(1 if track.wall_gap is not None else 3):
                angle = branch * math.tau / 3 + rng.uniform(-0.6, 0.6)
                tx, ty = x + math.cos(angle) * r * 0.58, y + math.sin(angle) * r * 0.58
                base = rng.uniform(0.3, 3.7)
                limb(
                    mesh,
                    (x, y, 2.52),
                    (tx, ty, base + 2.63 * height),
                    0.145,
                    0.045,
                    0x725A43,
                    3,
                )
                _broadleaf(mesh, rng, tx, ty, r * 0.59, base, height * 0.63, colours, 5)
        mesh.foundation(first, x, y)


def _paint(site, title, width, colour):
    # Ground paint leaves the entire run-off area clear for recovery.
    site.box(0, 0, 0, width, 3.5, 0.013, colour)
    site.lettering(title, (0, 0, 0.020), (width - 2) / (len(title) * 6 - 1), (0.33, 0), IVORY)
    for sign in (-1, 1):
        site.box(sign * (width / 2 - 0.35), 0, 0.013, 0.20, 3.45, 0.007, GOLD)


class _Grounds:
    """Select safe sites from the local gates and the complete road painting."""

    def __init__(self, track, mesh):
        self.track, self.mesh = track, mesh
        self.reserved = []

    def next_to(self, gate, side, distance, offset=0, angle=0):
        g = self.track.gates[gate]
        dx, dy = g.forward
        x, y = g.center
        center = (x - dy * side * distance + offset * dx, y + dx * side * distance + offset * dy)
        front = (
            side * dy * math.cos(angle) - dx * math.sin(angle),
            -side * dx * math.cos(angle) - dy * math.sin(angle),
        )
        return _Site(self.mesh, center, front)

    def place(self, site, w, d, h, draw, *args):
        # Include the complete projected footprint of tall objects at any heading.
        x, y = site.ox, site.oy
        r = math.hypot(w, d) * 0.5
        if any(math.hypot(a - x, b - y) < r + q for a, b, q in self.reserved):
            return False
        dx = (abs(site.vy) * w + abs(site.vx) * d) / 2
        dy = (abs(site.vx) * w + abs(site.vy) * d) / 2
        if x - dx < 0 or x + dx >= self.track.width or y - dy < 0 or y + dy >= self.track.height:
            return False
        reach = h * math.tan(0.94) + 0.45
        x0, y0 = max(0, int((x - dx - reach) * PX_PER_M)), max(0, int((y - dy - reach) * PX_PER_M))
        x1, y1 = math.ceil((x + dx + reach) * PX_PER_M), math.ceil((y + dy + reach) * PX_PER_M)
        cells = self.track.cells[y0:y1, x0:x1]
        j, i = np.nonzero(cells != RUNOFF)
        u, v = (i + x0 + 0.5) / PX_PER_M - x, (j + y0 + 0.5) / PX_PER_M - y
        along = np.maximum(0, abs(u * site.vy - v * site.vx) - w / 2)
        across = np.maximum(0, abs(u * site.vx + v * site.vy) - d / 2)
        if (np.hypot(along, across) < np.where(cells[j, i] == ROAD, reach, 0.39)).any():
            return False
        self.reserved.append((x, y, r))
        first = len(self.mesh.faces)
        draw(site, *args)
        if draw is not _paint:
            self.mesh.foundation(first, x, y)
        return True


def _sponsor(board, title, colour, width):
    board.sign(title, colour, width, 0.91)
    board.flag(-7.3, -0.25, 4.35, colour)


def _post(site, colour):
    """Track marshals, extinguisher and canvas-roofed observation shelter."""
    b = site.box
    for x in (-1.55, 1.55):
        for y in (-0.83, 0.83):
            b(x, y, 0, 0.1, 0.1, 2.32, INK)
    b(0, -0.84, 0, 3.2, 0.09, 1.30, colour)
    b(0, 0, 2.32, 3.64, 2.23, 0.1, IVORY)
    for j in range(9):
        b((j - 4) * 0.4, 1.08, 2.08, 0.4, 0.08, 0.25, colour if j % 2 else IVORY)
    for x, jacket in ((-0.77, 0xEA6D2A), (0.28, IVORY)):
        for leg in (-0.12, 0.12):
            b(x + leg, 0.14, 0, 0.17, 0.26, 0.82, 0x354249)
            b(x + leg, 0.18, 0, 0.19, 0.34, 0.13, INK)
            b(x + leg * 2, 0.24, 0.81, 0.11, 0.22, 0.51, jacket)
        b(x, 0.15, 0.74, 0.4, 0.32, 0.64, jacket)
        b(x, 0.15, 1.14, 0.41, 0.34, 0.075, IVORY if jacket != IVORY else RED)
        b(x, 0.18, 1.38, 0.22, 0.23, 0.28, 0xD69D72)
        b(x, 0.22, 1.60, 0.28, 0.36, 0.11, IVORY)
    b(1, 0.79, 0, 0.25, 0.26, 0.65, RED)
    b(1, 0.79, 0.65, 0.18, 0.18, 0.125, INK)
    b(0, 0.93, 0, 3.31, 0.13, 0.75, 0x9B794A)
    for y in (0.23, 0.66):
        b(0, 1.01, y, 3.31, 0.04, 0.068, IVORY)


def _landmarks(track, mesh, edges, rng, venue):
    grounds = _Grounds(track, mesh)
    place = grounds.place
    site = grounds.next_to
    colour = venue.colour
    gates = len(track.gates)
    # Keep the press box, matching grandstands and large enamel panels together
    # on the home straight, checking the other side if the grid hugs a map edge.
    for side in (1, -1):
        if place(site(0, side, 31), 12, 6, 9.6, _press_box):
            break
    for side, title, paint, width in ((1, "GP1", INK, 9), (-1, venue.banner, colour, 16)):
        for distance, offset in ((33, 57), (34, 57), (31, 57), (33, 48), (35, 41), (31, 32), (34, 71)):
            if place(
                site(0, side, distance, offset, 0.927),
                width + 3,
                1.1,
                9.1,
                _billboard,
                title,
                paint,
                width,
            ):
                break
    for offset, paint in ((-17, colour), (17, INK)):
        place(site(0, -1, 34, offset), 30.5, 8.3, 8.3, _stand, rng, paint)
    stands = 0
    for j in range(1, gates):
        gate = (j * gates) // 6 if j < 6 else j - 5
        for side in (-1, 1):
            if place(site(gate, side, 32), 30.5, 8.3, 8.3, _stand, rng, colour if j % 2 else INK):
                stands += 1
                break
        if stands == 5:
            break
    for k, (rail, n, _, _) in enumerate(edges):
        for i in range(10 + k * 17, len(rail), 37):
            if not np.isfinite(rail[i]).all():
                continue
            title, paint, width = ((venue.banner, INK, 13), ("GP1", colour, 6), ("DOWNFORCE", INK, 13))[
                (i // 37 + k) % 3
            ]
            board = _Site(mesh, rail[i] + n[i] * 2.2, -n[i])
            place(board, 15, 1.1, 4.6, _sponsor, title, paint, width)

    # Braking boards measured back from the entry of each substantial curve.
    marked = []
    for k, (_, _, _, bends) in enumerate(edges):
        for i in np.flatnonzero(bends & ~np.roll(bends, 1)):
            bend = int(i) * 2
            if any(min(abs(bend - j), len(track.route) - abs(bend - j)) < 180 for j in marked):
                continue
            marked.append(bend)
            side = 1 - 2 * k
            for distance in (100, 50):
                index = (bend - round(distance * len(track.route) / track.length)) % len(track.route)
                x, y = track.route[index]
                dx, dy = track._direction(index)
                centre = (x - side * dy * 13.8, y + side * dx * 13.8)
                board = _Site(mesh, centre, (-0.8 * dx + side * 0.6 * dy, -0.8 * dy - side * 0.6 * dx))
                base = 2.5 if track.wall_gap is not None else 0.25
                place(board, 3.45, 0.8, base + 1.15, _Site.sign, str(distance), IVORY, 3.45, base, 1.12)
    for gate in range(0, gates, 3):
        for side in (-1, 1):
            title = (venue.banner, "GP1", "DOWNFORCE")[(gate // 3 + side + 1) % 3]
            width = 19 if len(title) > 4 else 8
            spot = site(gate, side, 15.5, -side * 9)
            if side == 1 and not gate:
                spot = _Site(mesh, (spot.ox, spot.oy), (-spot.vx, -spot.vy))
            place(spot, width, 3.5, 0.1, _paint, title, width, INK if side < 0 else colour)
    if venue.town:
        alpine = venue.banner == "HIGH TOR"
        for gate in range(gates):
            for side in (-1, 1):
                for offset in (-14, 0, 14):
                    place(
                        site(gate, side, 34, offset),
                        12.4,
                        8.6,
                        9.5 if alpine else 12.5,
                        _house,
                        rng,
                        alpine,
                    )
    for gate in range(1, gates, 2):
        side = 1 if gate % 4 == 1 else -1
        for span in (17, 19, 21, 23):
            if place(site(gate, side, span, 6), 3.7, 2.3, 2.5, _post, colour):
                break
    _grove(mesh, track, rng, grounds.reserved, venue)


def scenery_mesh(track, terrain=None, *, grandstands=None, television=None, park_trees=None,
                 spectators=None):
    """Nonindexed XYZ, outward normal, sRGB and specularity for one static GPU upload."""
    from .raceway_map import layout

    # Fixed landmarks stay put even when the grid is moved or reversed.
    path = track.path.resolve()
    if path == _CIRCUITS / "Goldstone.png" and track.route and track.surface_at(288.12, 49.75) == ROAD:
        track = copy(track)
        track.set_start(288.12, 49.75)
    if terrain is None and "height" in track.layers:
        from .terrain import Terrain

        terrain = Terrain(track)
    plan = layout(track)
    patches = track._kerbs.patches if track._kerbs is not None else ()
    if plan:
        from .raceway_scenery import build

        if grandstands is not None:
            grandstands.append(plan.world(136, 900))
        furniture = build(plan, terrain, spectators=spectators)
        if not patches:
            return furniture
        mesh = _Mesh()
        _campaign_kerbs(mesh, patches)
        return np.concatenate((furniture, mesh.vertices(terrain)))
    venue = _VENUES.get(track.path.stem, _Venue("DOWNFORCE", RED, 0.35))
    mesh = _Mesh(grandstands, spectators)
    rng = random.Random(1968)
    if track.adelaide:
        from .adelaide_scenery import build

        planted = build(track, mesh, rng, television=television, terrain=terrain)
        if park_trees is not None:
            park_trees.extend(planted)
        return mesh.vertices(terrain)
    edges = list(_borders(track)) if track.route else []
    street = track.wall_gap is not None and all(
        np.isfinite(edge[0]).all() for edge in edges
    )
    closed = bool(edges) and not street and _closed_rails(track, edges)
    if not closed and not street:
        _painted_walls(mesh, track)
    for edge in edges:
        if street:
            _street_wall(mesh, edge[0], edge[1], venue.colour)
        _armco(mesh, *edge, closed=closed, legacy_kerbs=not patches)
    if patches:
        _campaign_kerbs(mesh, patches)
    if track.gates:
        _landmarks(track, mesh, edges, rng, venue)
    for deck in getattr(track, "decks", ()):
        deck.add_mesh(mesh)
    return mesh.vertices(
        terrain if terrain is not None and not terrain.flat else None,
        unit_materials=True,
    )
