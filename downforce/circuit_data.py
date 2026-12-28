"""Sample circuit geometry at the microphone. Only numeric readings cross the audio pipe."""

from dataclasses import dataclass
from math import cos, hypot, sin, tau

import numpy as np

from .crowd_data import stand_positions
from .distant_audio import DistantCar
from .engine_specs import is_1989
from .raceway_map import layout
from .track import BARRIER, PX_PER_M


@dataclass(frozen=True, slots=True)
class Surface:
    """One-way range in metres, reflected pressure and stereo bearing."""

    distance: float = 0.0
    level: float = 0.0
    pan: float = 0.0


@dataclass(frozen=True, slots=True)
class Space:
    left: Surface = Surface()
    right: Surface = Surface()
    stand: Surface = Surface()
    building: Surface = Surface()
    roof: Surface = Surface()
    hill: Surface = Surface()
    excitation: float = 1.0  # The lab cuts its source to expose the decay.


# Fixed world bearings keep the probes still as a camera turns. Use sub-pixel
# steps for thin walls, then a few longer probes for rising ground.
_ANGLES = np.arange(16) * tau / 16
_DX, _DY = np.cos(_ANGLES), np.sin(_ANGLES)
_RANGES = np.arange(0.5, 35, 0.375)
_HILLS = np.array([16, 26, 38, 52, 68, 86])
_RAYS = np.outer(_DX, _RANGES), np.outer(_DY, _RANGES)
_SLOPES = np.outer(_DX, _HILLS), np.outer(_DY, _HILLS)


def _probe(layer, x, y, offsets, outside):
    rows, cols = layer.shape
    ix = np.floor((x + offsets[0]) * PX_PER_M).astype(int)
    iy = np.floor((y + offsets[1]) * PX_PER_M).astype(int)
    valid = (ix >= 0) & (ix < cols) & (iy >= 0) & (iy < rows)
    return np.where(valid, layer[iy.clip(0, rows - 1), ix.clip(0, cols - 1)], outside)


def _walls(cells, x, y, pan, hard):
    hits = _probe(cells, x, y, _RAYS, 0) == BARRIER
    distances = np.where(hits.any(axis=1), _RANGES[hits.argmax(axis=1)], 35)
    # Select broadside returns ahead of grazing ones. Painted rails are less
    # reflective than a street circuit's continuous concrete.
    strength = (1 - distances / 35) ** 1.5 * (0.51 if hard else 0.28)

    def side(direction):
        weighted = strength * np.maximum(0, pan * direction)
        i = weighted.argmax()
        if not weighted[i]:
            return Surface()
        return Surface(float(distances[i]), float(weighted[i]), float(pan[i]) * 0.85)

    return side(-1), side(1)


def _hill(heights, x, y, z, pan):
    rise = _probe(heights, x, y, _SLOPES, z) - z
    slope = (rise - 1.5) / _HILLS
    i, j = np.unravel_index(slope.argmax(), slope.shape)
    return Surface(float(_HILLS[j]), float(np.clip(slope[i, j], 0, 0.3)), float(pan[i]))


def _shadow(track, x, y, z, source, source_z):
    """A ridge across the line of sight muffles a remote car."""
    dx, dy = source.x - x, source.y - y
    if not 5 < hypot(dx, dy) < 140:
        return 0.0
    dz = source_z + 0.6 - z
    excess = max(
        track.height_at(x + t * dx, y + t * dy) - (z + dz * t)
        for t in (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875)
    )
    return min(1.0, max(0.0, excess / 1.8))


def _landmarks(track):
    """Resolve fixed scenery once, using the original grid for Adelaide."""
    buildings, bridges = [], []
    if track.adelaide:
        from .adelaide import cross_sections

        road, normal, _ = cross_sections(track)
        for i, offset in [(i, 24) for i in range(-184, 18, 32)] + [
            (1413, -31),
            (1376, -28),
            (1860, -35),
        ]:
            buildings.append(tuple(road[i] + offset * normal[i]))
        bridges = [road[i] for i in (32, 731, 1158, 1360, 2218, 2800, 3202)]
    elif track.gates:
        # Estimate the pit frontage on the home straight of generic layouts.
        (x, y), (dx, dy) = track.gates[0].center, track.gates[0].forward
        buildings = [
            (x + s * dx - 27 * dy, y + s * dy + 27 * dx) for s in (-42, -14, 14)
        ]
    plan = layout(track)
    tunnel = (plan.world(666, 1399), plan.world(1032, 1509)) if plan else None
    return buildings, bridges, tunnel


def circuit_inputs(view, listener, car, sources):
    """Read the current view without modifying the circuit, cars or race clock."""
    track = view.track
    if not isinstance(getattr(track, "cells", None), np.ndarray):
        return {}
    if getattr(view, "_acoustic_track", None) is not track:
        view._acoustic_landmarks = _landmarks(track)
        view._acoustic_track = track
    buildings, bridges, tunnel = view._acoustic_landmarks
    angle = (
        0 if getattr(view.cam, "overview", False) or getattr(view, "overview", False) else view.cam.angle
    )
    # Physics updates road_height only on circuits with bridge decks.
    # Sample both ends of the sound path on a single-level height map,
    # including cars on the grid before the first physics tick.
    elevations = {}
    if not track.decks and "height" in track.layers:
        elevations[car] = track.height_at(car.x, car.y)
    road_z = elevations.get(car, car.road_height)
    x, y, z = car.x, car.y, road_z + 0.7
    if listener.station is not None:
        x, y, dz = listener.station
        z = listener.world_z if listener.world_z is not None else road_z + 0.54 + dz
        if listener.bearing is not None:
            angle = listener.bearing
    ca, sa = cos(angle), sin(angle)
    pan = _DX * ca - _DY * sa

    def nearest(points, gain):
        best = Surface()
        for px, py in points:
            dx, dy = px - x, py - y
            d = hypot(dx, dy, 4)
            level = gain * max(0, 1 - d / 82) ** 2
            if level > best.level:
                best = Surface(d, level, float((dx * ca - dy * sa) / d))
        return best

    roof = Surface()
    for px, py in bridges:
        strength = 0.35 * max(0, 1 - hypot(px - x, py - y) / 13)
        if strength > roof.level:
            roof = Surface(5, strength)
    if tunnel:
        (a, b), (c, d) = tunnel
        if a <= x <= c and b <= y <= d:
            roof = Surface((d - b) / 2, 0.65)
    cells = track.ground_cells
    for deck in track.decks:
        along, across = deck.local(x, y)
        if abs(along) > deck.bridge.extent or abs(across) > deck.half_width + 1.2:
            continue
        clearance = deck.elevation(along) - deck.bridge.deck_depth - z
        if clearance > 0:
            roof = Surface(clearance, 0.56)
        else:
            cells = track.cells

    left, right = _walls(cells, x, y, pan, track.wall_gap is not None)
    hill, obstruction = Surface(), {}
    if "height" in track.layers:
        hill = _hill(track.layers["height"], x, y, z, pan)
        for source in sources:
            if elevations and source is not car:
                elevations[source] = track.height_at(source.x, source.y)
            source_z = elevations.get(source, source.road_height)
            shadow = _shadow(track, x, y, z, source, source_z)
            if shadow:
                obstruction[source] = shadow

    inputs = {
        "space": Space(
            left,
            right,
            nearest(stand_positions(view), 0.48),
            nearest(buildings, 0.55),
            roof,
            hill,
        ),
        "obstruction": obstruction,
        "elevations": elevations,
    }
    # The rest of the grid shares an exhaust mixer. Keep their drive-bys
    # audible even if the detailed voices are all occupied by nearer cars.
    # Other race types already send all their running cars.
    race = getattr(view, "race", None)
    if (
        listener.mode in ("trackside", "broadcast")
        and hasattr(race, "pilots")
        and is_1989(getattr(view, "team_engine", None))
        and not view.countdown
    ):
        inputs["distant"] = tuple(
            DistantCar.sample(other, race.pilots[i].gas, other.engine_spec, pass_by=1.0)
            for i in race.active
            if (other := race.cars[i]) not in sources
        )
    return inputs
