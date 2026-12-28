"""Compile a winter works order into the circuit's in-memory road plan."""

from dataclasses import dataclass
from math import ceil

import numpy as np

from .track import BARRIER, PX_PER_M, ROAD, RUNOFF, _sample_loop

APRON = 1
CHICANE = 2
_SPAN = 80
_SHIFT = 15.0


@dataclass(frozen=True)
class Diversion:
    section: tuple[slice, slice]
    cells: np.ndarray
    route: np.ndarray
    apex: tuple[float, float]
    new_road: np.ndarray
    old_y: np.ndarray
    old_x: np.ndarray


def _repaint(track, route, begin, end, direction, side, width):
    start = route[begin]
    distance = np.linalg.norm(route[end] - start)
    finish = route[end] + side * _SHIFT
    pad = ceil((width + 3) * PX_PER_M)
    corners = np.array([start, route[end], start + side * _SHIFT, finish])
    xmin, ymin = np.maximum(0, (corners.min(axis=0) * PX_PER_M).astype(int) - pad)
    xmax, ymax = np.minimum(track.cells.shape[::-1], (corners.max(axis=0) * PX_PER_M).astype(int) + pad + 1)
    section = (slice(ymin, ymax), slice(xmin, xmax))
    y, x = np.ogrid[ymin:ymax, xmin:xmax]
    dx, dy = (x + .5) / PX_PER_M - start[0], (y + .5) / PX_PER_M - start[1]
    station = dx * direction[0] + dy * direction[1]
    across = dx * side[0] + dy * side[1]
    shift = _SHIFT * np.sin(np.pi * np.clip(station / distance, 0, 1)) ** 4
    old_x = ((x + .5) - shift * side[0] * PX_PER_M).astype(int)
    old_y = ((y + .5) - shift * side[1] * PX_PER_M).astype(int)
    cols, rows = track.cells.shape[::-1]
    sampled_y, sampled_x = old_y.clip(0, rows-1), old_x.clip(0, cols-1)
    source = track.cells[sampled_y, sampled_x]
    # Shift the road and its flanking safety fences together. Walls outside
    # the reconstruction corridor keep their original positions.
    edit = (shift > .25) & (abs(across - shift / 2) <= width + shift / 2)
    cells = track.cells[section]
    shifted = edit & (abs(across - shift) <= width)
    new_road = shifted & (source == ROAD)
    if not (edit & (cells == ROAD) & ~new_road).any():
        return None
    result = cells.copy()
    obsolete = edit & (abs(across) <= width)
    result[obsolete] = RUNOFF
    result[shifted] = source[shifted]
    # Require open runoff between the displaced road and barriers.
    clear = new_road
    for _ in range(4):
        clear = _grow(clear)
    if (clear & (result == BARRIER)).any():
        return None
    middle = route[begin:end+1]
    progress = (middle - start) @ direction / distance
    replaced = middle + (_SHIFT * np.sin(np.pi * progress) ** 4)[:, None] * side
    points = (replaced * PX_PER_M).astype(int)
    if not ((points[:, 0] >= xmin) & (points[:, 0] < xmax) &
            (points[:, 1] >= ymin) & (points[:, 1] < ymax)).all():
        return None
    if (result[points[:, 1] - ymin, points[:, 0] - xmin] != ROAD).any():
        return None
    rejoined = route.copy()
    rejoined[begin:end+1] = replaced
    return Diversion(section, result, rejoined, tuple(replaced[len(replaced) // 2]),
                     new_road, sampled_y[new_road], sampled_x[new_road])


def _grow(mask):
    result = mask.copy()
    result[1:] |= mask[:-1]
    result[:-1] |= mask[1:]
    result[:, 1:] |= mask[:, :-1]
    result[:, :-1] |= mask[:, 1:]
    return result


def _chicane(track):
    from .raceway_map import layout

    # Bridge decks and authored street furniture have fixed collision plans.
    if not track.route or track.decks or track.wall_gap is not None or layout(track):
        return None
    route = np.array(track.route)
    step = track.length / len(route)
    span = round(_SPAN / step)
    if len(route) < span + 220:
        return None
    # Leave the existing grid, pit straight and run-up to the line in place.
    starts = np.arange(135, len(route) - span - 95, max(1, round(3 / step)))
    vectors = route[starts + span] - route[starts]
    lengths = np.linalg.norm(vectors, axis=1)
    for j in np.argsort(-lengths, kind="stable"):
        if lengths[j] < _SPAN * .984:
            break
        begin, end = int(starts[j]), int(starts[j] + span)
        straight = route[begin:end+1]
        direction = vectors[j] / lengths[j]
        normal = direction[::-1] * (-1, 1)
        if abs((straight - straight[0]) @ normal).max() > 2.5:
            continue
        middle = straight[len(straight) // 2]
        # Preserve the entire white strip at the joins. Very wide aprons
        # would leave enough asphalt to drive straight past the new bend.
        half_width = max(
            next((i / 2 for i in range(1, 25)
                  if track.surface_at(*(middle + s * i / 2 * normal)) != ROAD), 13)
            for s in (-1, 1)
        )
        if not 3 <= half_width <= 11:
            continue
        outside = np.vstack((route[:begin], route[end+1:])) - straight[0]
        along, across = outside @ direction, abs(outside @ normal)
        width = half_width + 9
        if ((along > 2) & (along < lengths[j] - 2) & (across < _SHIFT + width + half_width)).any():
            continue
        for side in (normal, -normal):
            plan = _repaint(track, route, begin, end, direction, side, width)
            if plan is not None:
                return plan
    return None


def can_build(track):
    return _chicane(track) is not None


def prepare(track, level):
    """Install a season's fixed level before any grid, renderer or policy sees it."""
    if level == getattr(track, "works_level", 0):
        return
    if type(level) is not int or not 1 <= level <= APRON | CHICANE or getattr(track, "works_level", 0):
        raise ValueError("Invalid circuit works specification.")
    if level & CHICANE:
        plan = _chicane(track)
        if plan is None:
            raise ValueError(f"{track.path.stem} has no safe corridor for its registered chicane.")
        track.cells[plan.section] = plan.cells
        for name in ("surface", "bumps", "drainage"):
            layer = track.layers.get(name)
            if layer is not None:
                layer[plan.section][plan.new_road] = layer[plan.old_y, plan.old_x]
        track.works_markers = (plan.apex,)
        track._base, track.length = _sample_loop(plan.route, 1.0)
        if track.reverse:
            track._base = np.vstack((track._base[:1], track._base[:0:-1]))
        if track._base_elevations is not None:
            track._base_elevations = np.zeros(len(track._base))
        track.set_start(*plan.route[0], reverse=track.reverse)
        if track.turns is not None:
            track.turns += 3
    if level & APRON:
        road = track.ground_cells == ROAD
        apron = road.copy()
        for _ in range(8):
            apron = _grow(apron) & (track.ground_cells != BARRIER)
        track.apron = apron & (track.cells == RUNOFF)
        surface = track.layers.get("surface")
        if surface is None:
            surface = np.ones_like(track.cells, dtype="f4")
            track.layers["surface"] = surface
        # The apron has 0.87 nominal grip against 0.60 for untreated grass.
        surface[track.apron] = np.maximum(surface[track.apron], 1.45)
    track.works_level = level
