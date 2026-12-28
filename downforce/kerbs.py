"""Corner kerb geometry shared by the circuit art and GP1 wheel contacts."""

from collections import defaultdict
from dataclasses import dataclass
from math import floor

import numpy as np
from pygame import Vector2

from .track import BARRIER, ROAD

_SPACING = 1.2
_HALF_LENGTH = 0.76
WIDTH = 1.05
HEIGHT = 0.020
RAMP = 0.38
_END_RAMP = 0.16
_BUCKET = 4.0
RED = (174, 73, 46)
CREAM = (238, 225, 182)


def _sample_route(route):
    points = [Vector2(p) for p in route]
    yield points[0]
    to_go = _SPACING
    for a, b in zip(points, points[1:] + points[:1]):
        length = (b - a).length()
        if length < 1e-6:
            continue
        while to_go <= length:
            yield a + (b - a) * (to_go / length)
            to_go += _SPACING
        to_go -= length


def _direction(points, index):
    span = points[(index + 4) % len(points)] - points[(index - 4) % len(points)]
    return span.normalize() if span.length_squared() else Vector2(1, 0)


@dataclass(frozen=True, slots=True)
class Patch:
    index: int
    x: float
    y: float
    dx: float
    dy: float
    side: int

    @property
    def colour(self):
        return RED if (self.index // 3) % 2 else CREAM

    def point(self, along, across):
        return (
            self.x + self.dx * along - self.side * self.dy * across,
            self.y + self.dy * along + self.side * self.dx * across,
        )

    def corners(self):
        return tuple(self.point(s, t) for s, t in (
            (-_HALF_LENGTH, 0), (-_HALF_LENGTH, WIDTH),
            (_HALF_LENGTH, WIDTH), (_HALF_LENGTH, 0),
        ))

    def end(self, across, side, neighbour):
        """Join adjacent mesh panels at their midpoint instead of overlapping."""
        if (neighbour is not None and self.side == neighbour.side
                and neighbour.index == self.index + side):
            ax, ay = self.point(side * _SPACING / 2, across)
            bx, by = neighbour.point(-side * _SPACING / 2, across)
            if (ax - bx) ** 2 + (ay - by) ** 2 < 1:
                return (ax + bx) / 2, (ay + by) / 2
        return self.point(side * _HALF_LENGTH, across)

    def rise(self, x, y):
        x, y = x - self.x, y - self.y
        end = _HALF_LENGTH - abs(x * self.dx + y * self.dy)
        offset = self.side * (y * self.dx - x * self.dy)
        edge = min(offset, WIDTH - offset)
        if end <= 0 or edge <= 0:
            return 0.0
        up, fade = min(1.0, edge / RAMP), min(1.0, end / _END_RAMP)
        return HEIGHT * up * up * (3 - 2 * up) * fade * fade * (3 - 2 * fade)


def _patches(track):
    if not track.route:
        return
    points = list(_sample_route(track.route))
    if len(points) < 12:
        return
    directions = [_direction(points, i) for i in range(len(points))]
    for i, p in enumerate(points):
        bend = directions[i - 7].cross(directions[(i + 7) % len(points)])
        if abs(bend) < 0.15:
            continue
        side = 1 if bend > 0 else -1
        forward = directions[i]
        normal = forward.rotate(90 * side)
        # Find the actual raster edge, including wide aprons and pit branches.
        t = 0.0
        while t < 20 and track.surface_at(*(p + normal * t)) == ROAD:
            t += 0.25
        if t < 2 or t >= 20 or track.surface_at(*(p + normal * (t + 0.4))) == BARRIER:
            continue
        x, y = p + normal * (t - 0.5)
        yield Patch(i, x, y, forward.x, forward.y, side)


def painted(track):
    """Return kerbs in paint order. Prepared venues keep one set in world metres."""
    return track._kerbs.patches if track._kerbs is not None else _patches(track)


def _on_deck(track, patch):
    # Wheel bump queries have no deck reference. Leave the overlap and its
    # ramps to the authored bridge surfaces.
    for deck in track.decks:
        along, across = deck.local(patch.x, patch.y)
        if abs(along) <= deck.bridge.extent + 2 and abs(across) <= deck.half_width + 3:
            return True
    return False


class _Contacts:
    def __init__(self, patches):
        self.patches = patches
        buckets = defaultdict(list)
        for patch in patches:
            xx, yy = zip(*patch.corners(), strict=True)
            for i in range(floor(min(xx) / _BUCKET), floor(max(xx) / _BUCKET) + 1):
                for j in range(floor(min(yy) / _BUCKET), floor(max(yy) / _BUCKET) + 1):
                    buckets[i, j].append(patch)
        self.buckets = dict(buckets)

    def sample(self, x, y):
        patches = self.buckets.get((floor(x / _BUCKET), floor(y / _BUCKET)))
        if patches is None:
            return 0.0
        rise = 0.0
        for patch in patches:
            rise = max(rise, patch.rise(x, y))
        return rise


def prepare(track):
    """Install gentle corner kerbs on a GP1 circuit after its venue works."""
    if track.adelaide or track._kerbs is not None or "bumps" in track.layers:
        return
    patches = tuple(patch for patch in _patches(track) if not _on_deck(track, patch))
    if not patches:
        return
    # The compact layer participates in both circuit fingerprints. Contacts
    # use a local index, so storage scales with kerb length and not canvas area.
    data = [(WIDTH, _HALF_LENGTH, HEIGHT, RAMP, _END_RAMP)]
    data.extend((p.x, p.y, p.dx, p.dy, p.side) for p in patches)
    layer = np.asarray(data, dtype="<f8")
    layer.flags.writeable = False
    track._kerbs = _Contacts(patches)
    track.layers["kerbs"] = layer
