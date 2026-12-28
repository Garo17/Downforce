"""Build optional DOWNFORCE circuits from the supplied 2400 px Peardian map.

Run with the path to MarioKart64-FlowerCup-MarioRaceway.jpg. Only the GP
version goes into the garage. The original scale is for solo time trials.
"""

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pygame as pg

from downforce.raceway_map import DIVIDER, GP, INFIELD, PERIMETER, SAND, SOLO
from downforce.track import PX_PER_M, Track, _centre_loop, _sample_loop

START = np.array([296, 834])


def _expand(mask, operation):
    for axis in (0, 1):
        for _ in range(4):
            sides = operation(np.roll(mask, -1, axis), np.roll(mask, 1, axis))
            mask = operation(mask, sides)
    return mask


def _smooth(line, n):
    return sum(np.roll(line, i, axis=0) for i in range(-n, n + 1)) / (2 * n + 1)


def trace(source):
    """Find the road through both the pipe shadow and the striped hairpin."""
    image = pg.image.load(str(source))
    if image.get_size() != (2400, 2400):
        raise ValueError("Expected Peardian's 2400 × 2400 Mario Raceway overhead map.")
    rgb = pg.surfarray.array3d(image).transpose(1, 0, 2)
    high = rgb.max(axis=2)
    road = (high - rgb.min(axis=2) <= 30) & (high >= 30) & (high < 240)
    road[:230] = road[:, :233] = False  # legend and grandstand
    # Bridge small breaks from item icons and remove isolated specks.
    for op in (np.maximum, np.minimum, np.minimum, np.maximum):
        road = _expand(road, op)
    path = _centre_loop(road)
    if path is None:
        raise ValueError("Could not find a closed road on this map.")
    pts, _ = _sample_loop(_smooth(path * PX_PER_M, 16), 1)

    # Refine the medial axis by measuring both road edges along each normal.
    tangent = np.roll(pts, -12, 0) - np.roll(pts, 12, 0)
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    normal /= np.linalg.norm(tangent, axis=1)[:, None]
    distances = np.arange(-55, 55.01, 0.25)
    samples = (pts[:, None, :] + distances[None, :, None] * normal[:, None, :]).astype(int)
    inside = road[samples[:, :, 1], samples[:, :, 0]]
    left = distances[inside.argmax(1)]
    right = -distances[inside[:, ::-1].argmax(1)]
    pts += normal * (left + right)[:, None] * 0.5

    # The violet sign obscures part of the outside edge of the back straight.
    x, y = pts.T
    sign = (x > 2000) & (y > 1907) & (y < 1954)
    i = np.arange(len(pts))
    x[sign] = np.interp(i[sign], i[~sign], x[~sign])
    line, length = _sample_loop(_smooth(_smooth(pts, 11), 11), 1)
    if abs(length - 7350) > 10 or np.linalg.norm(line - START, axis=1).min() > 3:
        raise ValueError("The traced lap does not match the supplied Mario Raceway map.")
    return line


def road_cells(size, line, radius):
    """Cover pixels by distance from the unrounded centreline."""
    mask = np.zeros((size, size), bool)
    delta = np.arange(-np.ceil(radius), np.ceil(radius) + 1, dtype=int)
    for section in np.array_split(line, 40):
        x, y = section.T
        i = np.rint(x).astype(int)[:, None] + delta
        j = np.rint(y).astype(int)[:, None] + delta
        dx2 = np.square(i - x[:, None])
        dy2 = np.square(j - y[:, None])
        a, b, c = np.nonzero(dx2[:, :, None] + dy2[:, None, :] <= radius**2)
        mask[i[a, b], j[a, c]] = True
    return mask


def relief(size, scale, offset):
    """Estimated terrain in metres. The map provides no surveyed elevations."""
    u = np.arange(size) + 0.5
    x = (u[:, None] - offset[0]) / scale
    y = (u[None, :] - offset[1]) / scale

    def hill(cx, cy, rx, ry):
        return np.exp(-(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2))

    # The big grass hill sits inside the long left, with a gentle crest
    # approaching it and a raised outer shoulder on the following hairpin.
    z = 15 * hill(1350, 445, 308, 275) + 4 * hill(820, 325, 325, 315)
    radius = np.hypot(x - 1976, y - 694)
    bank = np.clip((radius - 98) / 106, 0, 1)
    z += 1.45 * bank * np.clip((x - 1880) / 140 + (695 - y) / 150, 0, 1)
    z *= np.clip((1320 - y) / 400, 0, 1)
    # Track reads mean RGB over a 100 m range. Spread the remainder over
    # three channels to give 13 cm steps instead of 39 cm.
    total = np.rint(z * (scale / 0.30923) * 765 / 100).astype(np.uint16)
    return pg.surfarray.make_surface(((total[:, :, None] + np.arange(3)) // 3).astype("u1"))


def build(line, folder, *, solo=False):
    # Subpixel registration is calibrated against Track's half-metre grid.
    # At GP scale the automatic start falls on the source chequered line.
    if solo:
        name, radius = "Mario_Raceway_567m", 36.13
        scale, offset = SOLO
    else:
        name, radius = "Mario_Raceway", 36.40
        scale, offset = GP
    size = round(2400 * scale)

    def project(points):
        return np.rint(np.asarray(points) * scale + offset - 0.5).astype(int).tolist()

    course = pg.Surface((size, size))
    course.fill("#599446")
    pg.draw.polygon(course, "#e1ba81", project(SAND))
    # Leave the bore clear. A roof painted onto the collision layer would
    # break the return straight, so only the two pipe sides are solid.
    walls = [(PERIMETER, 33), (INFIELD, 36), (DIVIDER, 36)]
    walls.extend(([(666, y), (1032, y)], 13) for y in (1392, 1516))
    for wall, width in walls:
        path = project(wall)
        thick = max(2, round(width * scale))
        pg.draw.lines(course, "black", wall is PERIMETER, path, thick)
        for pt in path:
            pg.draw.circle(course, "black", pt, thick // 2)
    pg.draw.circle(course, "black", project([2002, 672]), round(52 * scale))
    road = road_cells(size, line * scale + offset - 0.5, radius * scale)
    cells = pg.surfarray.pixels3d(course)
    if np.any((cells[:, :, 0] == 0) & road):
        raise ValueError("A wall intersects the road.")
    cells[road] = 255
    grip = pg.Surface(course.get_size())
    grip.fill((127, 128, 128))
    pixels = pg.surfarray.pixels3d(grip)
    pixels[cells[:, :, 0] == 225] = (77, 77, 77)
    del pixels, cells
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / (name + ".png")
    pg.image.save(course, str(file))
    pg.image.save(grip, str(file.with_suffix(".surface.png")))
    pg.image.save(relief(size, scale, offset), str(file.with_suffix(".height.png")))
    track = Track(file)
    if not track.route or round(track.length) != (567 if solo else 1134):
        raise ValueError("Check the imported centreline and lap length.")
    if not solo:
        start = (START * scale + offset) / PX_PER_M
        if np.linalg.norm(start - track.route[0]) > 1 or track.gates[0].forward[1] > -0.99:
            raise ValueError("Check start position and direction in the garage.")
    return track


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "circuits")
    parser.add_argument("--solo", type=Path, default=ROOT / "output" / "Mario Raceway" / "Solo")
    args = parser.parse_args()
    route = trace(args.map)
    for destination, small in ((args.output, False), (args.solo, True)):
        track = build(route, destination, solo=small)
        print(f"{track.path}   {track.length:.1f} m   {len(track.gates) - 1} checkpoints")
