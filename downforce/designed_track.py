"""Compile Track Designer layouts to Downforce coordinates and separate road decks."""

import json
import math
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
import pygame as pg

from .track import BARRIER, PX_PER_M, ROAD, RUNOFF
from .track_design import WALL_THICKNESS_M, Bridge, build_track


@dataclass(frozen=True, slots=True)
class Deck:
    bridge: Bridge
    x: float
    y: float
    dx: float
    dy: float
    half_width: float

    def local(self, x, y):
        x, y = x - self.x, y - self.y
        return x * self.dx + y * self.dy, y * self.dx - x * self.dy

    def point(self, along, across):
        return (
            self.x + along * self.dx - across * self.dy,
            self.y + along * self.dy + across * self.dx,
        )

    def elevation(self, along):
        return self.bridge.elevation(self.bridge.over_station + along)

    def contact(self, x, y, reference):
        along, across = self.local(x, y)
        if abs(along) > self.bridge.extent or abs(across) > self.half_width + 1.2:
            return None
        z = self.elevation(along)
        # A car can join a ramp at ground level. At the crossing its previous
        # contact height distinguishes the upper surface from the underpass.
        return (
            (z, abs(across) <= self.half_width) if reference + 0.10 >= z / 2 else None
        )

    def walls_near(self, x, y, radius, reference, cells_per_m):
        along, across = self.local(x, y)
        rail = self.half_width + 0.25
        if (
            abs(along) > self.bridge.extent + radius
            or abs(abs(across) - rail) > radius
            or reference + 0.10 < self.elevation(along) / 2
        ):
            return ()
        walls = []
        for i in range(
            math.floor((x - radius) * cells_per_m),
            math.ceil((x + radius) * cells_per_m),
        ):
            for j in range(
                math.floor((y - radius) * cells_per_m),
                math.ceil((y + radius) * cells_per_m),
            ):
                point = (i + 0.5) / cells_per_m, (j + 0.5) / cells_per_m
                s, q = self.local(*point)
                if abs(s) <= self.bridge.extent and abs(abs(q) - rail) <= 0.25:
                    walls.append(point)
        return walls

    def add_mesh(self, mesh):
        """A sloped slab with a clear opening below the central span."""
        b = self.bridge
        samples = sorted(
            set(np.linspace(-b.extent, b.extent, math.ceil(b.extent) + 1))
            | {-b.half_deck, b.half_deck}
        )

        def at(s, side, dz=0):
            return (*self.point(s, side), max(0.0, self.elevation(s) + dz))

        w = self.half_width
        for a, c in pairwise(samples):
            left, right = -w, w
            mesh.quad(at(a, left), at(c, left), at(c, right), at(a, right), 0x63625B)
            mesh.quad(
                at(a, right, -b.deck_depth),
                at(c, right, -b.deck_depth),
                at(c, left, -b.deck_depth),
                at(a, left, -b.deck_depth),
                0x686660,
            )
            for side in (-1, 1):
                edge = side * w
                outside = side * (w + 0.42)
                inner_line = side * (w - 0.19)
                mesh.quad(
                    at(a, edge, -b.deck_depth),
                    at(c, edge, -b.deck_depth),
                    at(c, edge),
                    at(a, edge),
                    0x8B8981,
                )
                mesh.quad(
                    at(a, edge),
                    at(c, edge),
                    at(c, edge, 0.83),
                    at(a, edge, 0.83),
                    0x9EA29B,
                    0.14,
                )
                mesh.quad(
                    at(a, edge, 0.83),
                    at(c, edge, 0.83),
                    at(c, outside, 0.83),
                    at(a, outside, 0.83),
                    0xC3C1B1,
                    0.14,
                )
                mesh.quad(
                    at(a, outside, 0.83),
                    at(c, outside, 0.83),
                    at(c, outside),
                    at(a, outside),
                    0x868B83,
                    0.14,
                )
                e, i = sorted((edge, inner_line))
                mesh.quad(
                    at(a, e, 0.015),
                    at(c, e, 0.015),
                    at(c, i, 0.015),
                    at(a, i, 0.015),
                    0xE0DCC9,
                )


@dataclass(slots=True)
class Layout:
    route: np.ndarray
    elevations: np.ndarray
    cells: np.ndarray
    ground: np.ndarray
    decks: tuple[Deck, ...]
    length: float
    half_width: float
    wall_gap: float | None
    turns: int


def street_coverage(track):
    """Fractional metres across the painted edge, centred on 50% coverage."""
    if getattr(track, "adelaide", False):
        return track.adelaide_mask
    # Street straights can run diagonally for hundreds of metres. Use
    # the authored edges for subpixel coverage to avoid a wavering line.
    route = track._base
    tangent = np.roll(route, -1, 0) - np.roll(route, 1, 0)
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    mask = (track.cells == ROAD).astype("u1") * 255
    shifts = np.mgrid[-2:3, -2:3].reshape(2, -1).T
    for side in (-1, 1):
        edge = route + side * track.design_half_width * normal
        pixels = (edge * PX_PER_M).astype(int)[:, None, :] + shifts
        delta = (pixels + 0.5) / PX_PER_M - edge[:, None, :]
        inward = -side * np.einsum("ijk,ik->ij", delta, normal)
        x, y = pixels.transpose(2, 0, 1)
        # Prefer the local tangent over neighbouring tangents in a bend.
        along = np.abs(np.einsum("ijk,ik->ij", delta, tangent))
        order = np.argsort(-along, axis=None)
        coverage = (255 * np.clip(0.5 + inward, 0, 1)).astype("u1")
        mask[y.flat[order], x.flat[order]] = coverage.flat[order]
    return mask


def load_layout(path, cells_per_m):
    design = build_track(json.loads(path.read_text(encoding="utf-8-sig")))
    half = design.width / 2
    samples = [
        (piece, np.linspace(0, piece.length, piece.divisions(half) + 1))
        for piece in design.pieces
    ]
    outline = [piece.at(t) for piece, distances in samples for t in distances]
    pad = math.ceil(half + 32)
    origin_x = math.floor(min(p.x for p in outline)) - pad
    origin_y = math.ceil(max(p.y for p in outline)) + pad
    cols = math.ceil((max(p.x for p in outline) - origin_x + pad) * cells_per_m)
    rows = math.ceil((origin_y - min(p.y for p in outline) + pad) * cells_per_m)
    if cols * rows > 16_000_000 or max(cols, rows) > 8192:
        raise ValueError(
            "Circuit footprint is too large for Downforce. Bring its corners closer together."
        )

    def world(point):
        return point.x - origin_x, origin_y - point.y

    def pixel(point):
        x, y = world(point)
        return round(x * cells_per_m - 0.5), round(y * cells_per_m - 0.5)

    def paint(dst, piece, distances, offset=half, surface=ROAD):
        if len(distances) > 1:
            polygon = [pixel(piece.at(t, offset)) for t in distances]
            polygon.extend(pixel(piece.at(t, -offset)) for t in reversed(distances))
            pg.draw.polygon(dst, surface, polygon)

    decks = []
    cuts = {}
    for bridge in design.bridges:
        straight = design.straights[bridge.over]
        d = bridge.over_station - straight.station
        cuts.setdefault(bridge.over, []).append((d - bridge.extent, d + bridge.extent))
        decks.append(
            Deck(
                bridge,
                *world(straight.at(d)),
                math.cos(straight.heading),
                -math.sin(straight.heading),
                half,
            )
        )

    ground = pg.Surface((cols, rows), depth=8)
    ground.fill(RUNOFF)
    if design.wall_gap is not None:
        # Paint full bands before cutting out the verge and road so adjacent
        # pieces cannot leave transverse walls at their joins.
        inner = half + design.wall_gap
        for offset, surface in ((inner + WALL_THICKNESS_M, BARRIER), (inner, RUNOFF)):
            for piece, distances in samples:
                paint(ground, piece, distances, offset, surface)
    for piece, distances in samples:
        if piece.leg in cuts:
            start = 0.0
            for entry, exit_ in sorted(cuts[piece.leg]):
                paint(ground, piece, (start, entry))
                start = exit_
            paint(ground, piece, (start, piece.length))
        else:
            paint(ground, piece, distances)
    cells = pg.surfarray.array2d(ground).T.copy()
    if decks:
        road = ground.copy()
        for piece, distances in samples:
            if piece.leg in cuts:
                paint(road, piece, (0, piece.length))
        ground_cells, cells = cells, pg.surfarray.array2d(road).T.copy()
    else:
        ground_cells = cells

    count = max(24, round(design.length))
    start = design.start.station + design.start.length / 2
    stations = (start + np.arange(count) * (design.length / count)) % design.length
    ends = [piece.station + piece.length for piece in design.pieces]
    indices = np.searchsorted(ends, stations, side="right")
    route = np.array(
        [
            world(design.pieces[i].at(s - design.pieces[i].station))
            for s, i in zip(stations, indices, strict=True)
        ]
    )
    elevations = np.array(
        [sum(deck.bridge.elevation(s) for deck in decks) for s in stations]
    )
    return Layout(
        route,
        elevations,
        cells,
        ground_cells,
        tuple(decks),
        design.length,
        half,
        design.wall_gap,
        sum(piece.turn != 0 for piece in design.pieces),
    )
