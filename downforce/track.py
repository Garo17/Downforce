"""Paint circuit import, centreline extraction and swept timing gates.

All public geometry is in metres with +x right and +y down. Image arrays are
indexed [row, column]. Each pixel covers a half-open 0.5 m square.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pygame

RUNOFF, ROAD, BARRIER = 0, 1, 2
PX_PER_M = 2
Point = tuple[float, float]


def _image(path: Path, size=None) -> np.ndarray:
    try:
        image = pygame.image.load(str(path))
    except (OSError, pygame.error) as exc:
        raise ValueError(f"Cannot read {path.name} as a PNG.") from exc
    if size is not None and image.get_size() != size:
        raise ValueError(f"{path.name} must be {size[0]} by {size[1]} pixels.")
    rgb = pygame.surfarray.array3d(image).transpose(1, 0, 2)
    if image.get_masks()[3]:
        # Transparent Paint layers should not silently become track or walls.
        rgb[pygame.surfarray.array_alpha(image).T < 128] = (0, 128, 0)
    return rgb


def _thinning_rules():
    """Zhang-Suen two-phase thinning, tabulated for each 8-neighbour mask."""
    bits = (np.arange(256)[:, None] >> np.arange(8)) & 1
    n, e, s, w = bits[:, ::2].T
    count = bits.sum(axis=1)
    edges = (bits != np.roll(bits, 1, axis=1)).sum(axis=1)
    simple = (count >= 2) & (count <= 6) & (edges == 2)
    return simple & ((e & s & (n | w)) == 0), simple & ((n & w & (e | s)) == 0)


_THIN = _thinning_rules()


def _thin(pixels, stride, offsets):
    """Peel from the exposed boundary, avoiding repeated whole-image scans."""
    code = np.zeros_like(pixels)
    start = stride + 1
    stop = pixels.size - start
    for bit, offset in enumerate(offsets):
        code[start:stop] |= pixels[start + offset : stop + offset] << bit
    interior = (pixels == 1) & (code == 255)
    active = np.flatnonzero((pixels == 1) & ~interior)
    while True:
        changed = False
        for rule in _THIN:
            remove = rule[code[active]]
            deleted = active[remove]
            if not deleted.size:
                continue
            changed = True
            pixels[deleted] = 0
            boundary = [active[~remove]]
            for bit, offset in enumerate(offsets):
                # Only these neighbours lost a set bit in the current pass.
                q = deleted - offset
                code[q] ^= 1 << bit
                exposed = q[interior[q]]
                interior[exposed] = False
                boundary.append(exposed)
            active = np.concatenate(boundary)
        if not changed:
            return


def _centre_loop(road: np.ndarray) -> np.ndarray | None:
    """Thin the road, then walk planar faces to discard spurs and pit branches."""
    mask = np.pad(road.astype(np.uint8), 1)
    stride = mask.shape[1]
    pixels = mask.ravel()
    offsets = (-stride, 1 - stride, 1, 1 + stride, stride, stride - 1, -1, -stride - 1)
    _thin(pixels, stride, offsets)

    # Keep only necessary diagonal links. A right angle already connected by
    # two axis-aligned steps must not create a tiny triangular circuit.
    graph = {}
    for p in np.flatnonzero(pixels).tolist():
        graph[p] = [
            p + d
            for i, d in enumerate(offsets)
            if pixels[p + d]
            and not (i % 2 and (pixels[p + offsets[i - 1]] or pixels[p + offsets[(i + 1) % 8]]))
        ]
    leaves = [p for p, adj in graph.items() if len(adj) < 2]
    while leaves:
        p = leaves.pop()
        for q in graph.pop(p):
            graph[q].remove(p)
            if len(graph[q]) == 1:
                leaves.append(q)

    seen = set()
    best = []
    for start, neighbours in graph.items():
        for next_pixel in neighbours:
            u, v = start, next_pixel
            walk = []
            while (u, v) not in seen:
                seen.add((u, v))
                walk.append(u)
                adj = graph[v]
                u, v = v, adj[adj.index(u) - 1]
            if len(walk) > len(best) and len(set(walk)) == len(walk):
                best = walk
    if len(best) < 24:
        return None
    y, x = np.divmod(best, stride)
    # Padded index 1 is centred at source pixel 0.5.
    points = (np.column_stack((x, y)) - 0.5) / PX_PER_M
    if np.sum(x * np.roll(y, -1) - y * np.roll(x, -1)) < 0:
        points = points[::-1]
    return points


def _sample_loop(points: np.ndarray, spacing: float) -> tuple[np.ndarray, float]:
    closed = np.vstack((points, points[:1]))
    distances = np.hypot(*np.diff(closed, axis=0).T)
    s = np.r_[0, np.cumsum(distances)]
    length = float(s[-1])
    if not np.isfinite(length) or length < 12:
        raise ValueError("Mark a longer circuit before setting the start.")
    samples = np.linspace(0, length, max(24, round(length / spacing)), endpoint=False)
    return np.column_stack([np.interp(samples, s, axis) for axis in closed.T]), length


@dataclass(frozen=True)
class Gate:
    center: Point
    forward: Point
    a: Point
    b: Point
    elevation: float | None = None

    def crossing(self, start: Point, end: Point):
        """Return (fraction through this step, forwards) or None."""
        dx, dy = self.forward
        cx, cy = self.center
        before = (start[0] - cx) * dx + (start[1] - cy) * dy
        after = (end[0] - cx) * dx + (end[1] - cy) * dy
        # Count the line itself as the forward side, avoiding duplicate
        # crossings when a physics update ends exactly on the line.
        if (before < 0) == (after < 0):
            return None
        t = before / (before - after)
        x = start[0] + t * (end[0] - start[0])
        y = start[1] + t * (end[1] - start[1])
        if (x - self.a[0]) * (x - self.b[0]) + (y - self.a[1]) * (y - self.b[1]) <= 1e-8:
            return t, before < 0
        return None


class Track:
    """A painted or authored circuit. An empty route needs manual routing."""

    def __init__(self, path):
        self.path = Path(path)
        self.length = 0.0
        self.route: list[Point] = []
        self.gates: list[Gate] = []
        self.spawn = None
        self.reverse = False
        self.layers = {}
        self._kerbs = None
        self.decks = ()
        self.route_elevations = self._base_elevations = None
        self.design_half_width = None
        self.timing_widths = None
        self.works_markers: tuple[Point, ...] = ()
        self.wall_gap = None
        self.turns = None
        self._base = None
        self.adelaide = False
        if self.path.suffix.lower() == ".json":
            from . import adelaide
            from .designed_track import load_layout

            layout = load_layout(self.path, PX_PER_M)
            self.cells, self.ground_cells = layout.cells, layout.ground
            rows, cols = self.cells.shape
            self.width, self.height = cols / PX_PER_M, rows / PX_PER_M
            self._base, self._base_elevations = layout.route, layout.elevations
            self.length, self.decks = layout.length, layout.decks
            self.design_half_width = layout.half_width
            self.wall_gap = layout.wall_gap
            self.turns = layout.turns
            if self.path.resolve() == adelaide.CIRCUIT and len(self._base) == 3780 and self.wall_gap is not None:
                self.adelaide = True
                adelaide.configure(self)
            else:
                self._load_layer("bumps", 0.1)
            self.set_start(*self._base[0])
            return
        rgb = _image(self.path)
        rows, cols = rgb.shape[:2]
        self.width, self.height = cols / PX_PER_M, rows / PX_PER_M
        self.cells = np.zeros((rows, cols), np.uint8)
        self.cells[(rgb >= 200).all(axis=2)] = ROAD
        self.cells[(rgb < 50).all(axis=2)] = BARRIER
        self.ground_cells = self.cells
        del rgb
        road = self.cells == ROAD
        if not road.any():
            raise ValueError("No white road found. Paint a closed white loop.")

        for name, scale, bias in (
            ("height", 100, 0),
            ("surface", 1, 0.5),
            ("bumps", 0.1, 0),
            ("drainage", 1, 0),
        ):
            self._load_layer(name, scale, bias)

        path = _centre_loop(road)
        if path is not None:
            # Smooth pixel stair steps without moving a tight bend off the road.
            for distance in (1, 2, 3):
                smooth = (2 * path + np.roll(path, distance, 0) + np.roll(path, -distance, 0)) / 4
                x, y = (smooth * PX_PER_M).astype(int).T
                path = np.where(road[y, x, None], smooth, path)
            self._base, self.length = _sample_loop(path, 1.0)
            # The longest chord over a fixed distance favours the straights.
            span = min(35, len(self._base) // 8)
            chord = np.roll(self._base, span, 0) - np.roll(self._base, -span, 0)
            anchor = int(np.argmax((chord * chord).sum(axis=1)))
            self.set_start(*self._base[anchor])

    def _load_layer(self, name, scale, bias=0):
        sibling = self.path.with_name(f"{self.path.stem}.{name}.png")
        if sibling.is_file():
            rgb = _image(sibling, self.cells.shape[::-1])
            self.layers[name] = rgb.mean(axis=2, dtype=np.float32) * (scale / 255) + bias

    def surface_at(self, x, y, road_height=None):
        cells = self.cells
        if self.decks and road_height is not None:
            contact = self.deck_contact(x, y, road_height)
            if contact is not None:
                return ROAD if contact[1] else RUNOFF
            cells = self.ground_cells
        if 0 <= x < self.width and 0 <= y < self.height:
            return int(cells[int(y * PX_PER_M), int(x * PX_PER_M)])
        return BARRIER

    def racing_surface_at(self, x, y, road_height=None):
        """Check the racing surface, excluding Adelaide's paved pit apron."""
        if self.surface_at(x, y, road_height) != ROAD:
            return False
        if not self.adelaide:
            return True
        distances = ((self._base - (x, y)) ** 2).sum(axis=1)
        station = int(np.argmin(distances))
        # The half-metre raster and centreline samples round independently.
        return bool(distances[station] <= (self.timing_widths[station, 0] + 0.25) ** 2)

    def deck_contact(self, x, y, reference):
        for deck in self.decks:
            contact = deck.contact(x, y, reference)
            if contact is not None:
                return contact
        return None

    def driving_height(self, x, y, reference):
        contact = self.deck_contact(x, y, reference)
        return contact[0] if contact is not None else self.height_at(x, y)

    def _value(self, name, x, y, default):
        layer = self.layers.get(name)
        if layer is None or not (0 <= x < self.width and 0 <= y < self.height):
            return default
        return float(layer[int(y * PX_PER_M), int(x * PX_PER_M)])

    def grip_at(self, x, y):
        return self._value("surface", x, y, 1.0)

    def height_at(self, x, y):
        return self._value("height", x, y, 0.0)

    def bump_at(self, x, y):
        if self._kerbs is not None and "bumps" not in self.layers:
            if 0 <= x < self.width and 0 <= y < self.height:
                bump = self._kerbs.sample(x, y)
                if bump and self.surface_at(x, y) != BARRIER:
                    return bump
            return 0.0
        return self._value("bumps", x, y, 0.0)

    def drainage_at(self, x, y):
        return self._value("drainage", x, y, 0.5)

    def set_route(self, points):
        """Close a manually traced centreline, with its first point as start."""
        if self.design_half_width is not None:
            raise ValueError("Edit the Track Designer JSON to change this route.")
        p = np.asarray(points, dtype=float)
        if p.ndim != 2 or p.shape[1] != 2 or len(np.unique(p, axis=0)) < 3:
            raise ValueError("Place at least three distinct points on the road.")
        if not all(self.surface_at(*xy) == ROAD for xy in p):
            raise ValueError("Place every route point on white road.")
        samples, _ = _sample_loop(p, 0.25)
        x, y = (samples * PX_PER_M).astype(int).T
        if (self.cells[y, x] != ROAD).any():
            raise ValueError("Route leaves the road. Add points around bends.")
        self._base, self.length = _sample_loop(p, 1.0)
        self.set_start(*p[0])

    def set_start(self, x, y, reverse=False):
        """Snap to the closest centreline sample, relative to the original loop."""
        if self._base is None:
            raise ValueError("Mark the route before setting a start line.")
        anchor = int(np.argmin(((self._base - (x, y)) ** 2).sum(axis=1)))
        if self.decks:
            grid = (anchor + np.arange(-45, 46)) % len(self._base)
            if self._base_elevations[grid].max() > 0.01:
                raise ValueError("Place the starting grid on a ground-level straight away from bridge ramps.")
        self.reverse = reverse
        order = (anchor + (-1 if reverse else 1) * np.arange(len(self._base))) % len(self._base)
        ordered = self._base[order]
        self.route = [tuple(point) for point in ordered.tolist()]
        if self._base_elevations is not None:
            self.route_elevations = self._base_elevations[order]
        count = min(32, max(4, round(self.length / 65)))
        stations = [round(i * len(self.route) / count) for i in range(count)]
        for marker in self.works_markers:
            i = int(np.argmin(((ordered - marker) ** 2).sum(axis=1)))
            margin = round(6 * len(self.route) / self.length)
            if i < margin or i > len(ordered) - margin:
                continue
            stations = [j for j in stations if j == 0 or abs(i - j) >= margin]
            stations.append(i)
        self.gates = [self._gate(i, ordered, order) for i in sorted(stations)]
        start = -max(1, round(min(5, self.length / count * 0.4) * len(self.route) / self.length))
        dx, dy = self._direction(start)
        self.spawn = (*self.route[start], math.atan2(dy, dx))

    def _direction(self, i):
        turn = min(3, len(self.route) // 8)
        ax, ay = self.route[i - turn]
        bx, by = self.route[(i + turn) % len(self.route)]
        span = math.hypot(bx - ax, by - ay)
        if span < 1e-6:
            raise ValueError("Route doubles back. Move the points farther apart.")
        return (bx - ax) / span, (by - ay) / span

    def _gate(self, i, ordered, order):
        x, y = self.route[i]
        dx, dy = self._direction(i)
        if self.design_half_width is not None:
            left = right = self.design_half_width
            if self.timing_widths is not None:
                left, right = self.timing_widths[order[i]]
                if self.reverse:
                    left, right = right, left
            return Gate((x, y), (dx, dy), (x + dy * left, y - dx * left),
                        (x - dy * right, y + dx * right),
                        float(self.route_elevations[i]) if self.decks else None)

        # A broad apron or hand-drawn route may share pavement with the
        # opposite straight. Split that pavement between the two passes
        # instead of accidentally timing the far side of the circuit.
        u, v = (ordered - (x, y)).T
        along = u * dx + v * dy
        side = v * dx - u * dy
        j = np.flatnonzero((along < 0) != np.roll(along < 0, -1))
        j = j[(j != i) & (j != (i - 1) % len(ordered))]
        k = (j + 1) % len(ordered)
        t = along[j] / (along[j] - along[k])
        other = side[j] + t * (side[k] - side[j])

        def edge(sign):
            # Locate the first road edge, then refine to subpixel precision.
            def at(s):
                return x - sign * dy * s, y + sign * dx * s

            limit = float(np.min(sign * other[sign * other > 0], initial=np.inf)) / 2
            hi = 0.2
            while self.surface_at(*at(hi)) == ROAD:
                if hi >= limit:
                    return at(limit)
                hi += 0.2
            lo = hi - 0.2
            for _ in range(10):
                mid = (hi + lo) * 0.5
                if self.surface_at(*at(mid)) == ROAD:
                    lo = mid
                else:
                    hi = mid
            return at(min(hi, limit))

        return Gate((x, y), (dx, dy), edge(-1), edge(1))


class LapTimer:
    """Advance on game time, independently of rendering or the surface type."""

    def __init__(self, track: Track):
        if len(track.gates) < 2:
            raise ValueError("A timed lap needs a route and checkpoints.")
        self.gates = track.gates
        self.elapsed = 0.0
        self.active = self.invalid = False
        self.last = self.best = None
        self.laps = self.next_gate = 0
        self.message = ""
        self.missed_checkpoint = False

    def step(self, old_xy, new_xy, dt, road_height=None):
        """Report 'start', 'lap', 'best', 'invalid', or None on an ordinary tick."""
        self.missed_checkpoint = False
        hits = []
        for i, gate in enumerate(self.gates):
            if gate.elevation is not None and road_height is not None and abs(gate.elevation - road_height) > 1.0:
                continue
            hit = gate.crossing(old_xy, new_xy)
            if hit is not None:
                hits.append((hit[0], i, hit[1]))
        event = None
        previous = 0.0
        for t, i, forward in sorted(hits):
            if self.active:
                self.elapsed += (t - previous) * dt
            previous = t
            if i == 0:
                if forward:
                    event = self._start()
                else:
                    self.invalid, self.active = True, False
                    self.next_gate = 0
                    self.message = "Wrong way across the line"
                    event = "invalid"
            elif forward and self.active and not self.invalid:
                if i == self.next_gate:
                    self.next_gate = (i + 1) % len(self.gates)
                elif 0 < self.next_gate < i:
                    self.invalid = True
                    self.missed_checkpoint = True
                    self.message = f"Missed checkpoint {self.next_gate}"
                    self.next_gate = 0
                    event = "invalid"
        if self.active:
            self.elapsed += (1 - previous) * dt
        return event

    def _start(self):
        if not self.active or self.invalid:
            event, self.message = "start", "Timing started"
        elif self.next_gate:
            self.missed_checkpoint = True
            event, self.message = "invalid", f"Missed checkpoint {self.next_gate}"
        else:
            self.last = self.elapsed
            self.laps += 1
            if self.best is None or self.last < self.best:
                self.best = self.last
                event, self.message = "best", "Personal best"
            else:
                event, self.message = "lap", "Lap complete"
        self.active, self.invalid = True, False
        self.next_gate = 1
        self.elapsed = 0.0
        return event
