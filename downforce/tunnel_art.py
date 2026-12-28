"""A side elevation of the DF-01 in the test section.

The model uses the same hardware and paint as the racing car. The smoke
traces illustrate the selected setup and are independent of the force readout.
"""

from functools import lru_cache
from math import cos, exp, sin

import numpy as np
import pygame as pg

from .aerodynamics import Wing
from .car_mesh import body_mesh, suspension_mesh, wheel_mesh
from .identity import current

_SIZE = 684, 250
_ORIGIN = 348, 195
_PPM = 91
_WHEELS = ((1.42, 0.306), (-1.03, 0.344))
_LIGHT = np.array((0.33, -0.55, 0.77), dtype=np.float32)
_FRAME = (102, 146, 150)
_GLOW = (184, 227, 212)
_X_IN, _X_OUT = 28, 655

# A shallow front three-quarter elevation leaves the louvres, cockpit and
# foil chord visible above the near side, with the nose facing upstream.
_CY, _SY = cos(0.21), sin(0.21)
_CE, _SE = cos(0.15), sin(0.15)
_VIEW = np.array((_SY * _CE, -_CY * _CE, _SE), dtype=np.float32)
_PROJECTION = np.array(
    ((-_CY, _SY * _SE), (-_SY, -_CY * _SE), (0, -_CE)), dtype=np.float32
)
_HALF_VECTOR = _LIGHT + _VIEW
_HALF_VECTOR /= np.linalg.norm(_HALF_VECTOR)


@lru_cache(maxsize=1)
def _chamber():
    """Build the glazed wall, deck and instrumentation outside the test stream."""
    w, h = _SIZE
    wall = pg.Surface(_SIZE)
    x = np.arange(w, dtype=np.float32)[:, None]
    y = np.arange(h, dtype=np.float32)[None, :]
    spill = np.exp(-((x - 344) / 260) ** 2 - ((y - 102) / 117) ** 2)
    overhead = np.exp(-((x - 350) / 236) ** 4 - ((y - 25) / 13) ** 2)
    light = spill[..., None] * (12, 29, 34) + overhead[..., None] * (8, 22, 25)
    pg.surfarray.blit_array(wall, (light + (13, 32, 44)).astype(np.uint8))

    # Panel joints and reticle ticks sit behind the smoke.
    for i in range(44, w - 30, 24):
        major = (i - 44) % 96 == 0
        pg.draw.line(wall, (37, 71, 81) if major else (32, 65, 77), (i, 27), (i, 178))
        if major:
            for j in (35, 83, 131, 175):
                pg.draw.line(wall, (69, 105, 111), (i - 2, j), (i + 2, j))
    for j in range(35, 178, 24):
        pg.draw.line(wall, (39, 75, 84) if (j - 35) % 48 == 0 else (33, 68, 80),
                     (26, j), (658, j))

    # A steel deck supports a darker moving belt with clearance beneath the car.
    pg.draw.polygon(wall, (29, 55, 63), [(25, 178), (659, 178), (677, 221), (7, 221)])
    pg.draw.polygon(wall, (17, 33, 38), [(75, 184), (608, 184), (640, 217), (44, 217)])
    for j in (179, 182, 217):
        pg.draw.line(wall, (66, 101, 105) if j == 217 else (42, 70, 75),
                     (24 if j < 200 else 44, j), (659 if j < 200 else 639, j))
    for i in (38, 82, 168, 254, 340, 426, 512, 598, 643):
        end = round(i + 0.07 * (i - 342))
        pg.draw.line(wall, (38, 59, 61), (i, 184), (end, 217))
        pg.draw.line(wall, (97, 129, 118), (end, 220), (end + 3, 220))
    pg.draw.line(wall, (105, 140, 138), (22, 222), (660, 222))
    pg.draw.rect(wall, (16, 31, 36), (8, 223, 668, 22))
    pg.draw.line(wall, (39, 65, 69), (22, 243), (660, 243))

    # Recessed honeycombs mark the inlet and the downstream collector.
    for left in (True, False):
        x0 = 13 if left else 659
        pg.draw.rect(wall, (11, 26, 33), (x0, 27, 12, 154))
        for y0 in range(31, 180, 6):
            for dx in (2, 7):
                j = y0 + (2 if dx == 7 else 0)
                pg.draw.lines(wall, (34, 61, 69), False,
                              [(x0 + dx - 1, j + 2), (x0 + dx + 1, j), (x0 + dx + 3, j + 2)])
        pg.draw.line(wall, _FRAME, (x0 + (12 if left else 0), 33), (x0 + (12 if left else 0), 181))

    pg.draw.polygon(wall, (19, 34, 41), [(8, 8), (676, 8), (659, 23), (25, 23)])
    pg.draw.line(wall, (69, 104, 111), (25, 23), (659, 23))
    for i in (122, 304, 486):
        pg.draw.rect(wall, (38, 66, 71), (i - 5, 15, 92, 7), border_radius=2)
        pg.draw.line(wall, _GLOW, (i, 19), (i + 81, 19))
    for i in (18, 666):
        for j in (15, 235):
            pg.draw.circle(wall, (93, 114, 98), (i, j), 2)
            pg.draw.line(wall, (27, 47, 47), (i - 1, j), (i + 1, j))

    # The inner line follows the chamfer on the tunnel inspection window.
    rim = [(10, 2), (674, 2), (681, 9), (681, 240), (674, 247), (10, 247), (2, 240), (2, 9)]
    pg.draw.lines(wall, (8, 23, 29), True, rim, 4)
    pg.draw.aalines(wall, _FRAME, True, rim)
    return wall


@lru_cache(maxsize=1)
def _stand():
    """The low-profile balance mount and the shadow of the model on the belt."""
    shadow = pg.Surface(_SIZE, pg.SRCALPHA)
    for i in range(8):
        pg.draw.ellipse(shadow, (4, 12, 17, 20 + 8 * i),
                        (130 + 6 * i, 180 + i, 425 - 12 * i, 34 - 2 * i))
    for x in (233, 452):
        pg.draw.ellipse(shadow, (5, 12, 14, 170), (x - 28, 194, 56, 14))
    pg.draw.polygon(shadow, (52, 80, 79),
                    [(324, 213), (334, 207), (367, 207), (380, 213), (371, 217), (332, 217)])
    pg.draw.line(shadow, (113, 141, 130), (331, 214), (372, 214))
    pg.draw.polygon(shadow, (50, 77, 77), [(335, 210), (343, 174), (352, 174), (358, 210)])
    pg.draw.polygon(shadow, (103, 136, 130), [(335, 210), (343, 174), (346, 174), (343, 210)])
    pg.draw.polygon(shadow, (30, 48, 47), [(348, 178), (352, 174), (358, 210), (351, 210)])
    for x in (333, 368):
        pg.draw.circle(shadow, _GLOW, (x, 212), 1)
    return shadow


@lru_cache(maxsize=1)
def _wheel_geometry():
    geometry = []
    axles = []
    for front, (x, z) in zip((True, False), _WHEELS):
        for y in (-0.72, 0.72):
            offset = x, y, z
            wheel = wheel_mesh(front).copy()
            wheel[:, :3] += offset
            geometry.append(wheel)
            axle = np.eye(4, dtype=np.float32)
            axle[:3, 3] = offset
            axles.append(axle)
    return np.concatenate(geometry), np.stack(axles)


def _rasterize(projected, depth, triangles, size):
    """Rasterize a static model with per-pixel depth for decals and rods."""
    width, height = size
    origin = projected[:, 0]
    ab, ac = (projected[:, 1:] - origin[:, None]).transpose(1, 0, 2)
    area = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
    inv_area = np.divide(1, area, out=np.zeros_like(area), where=np.abs(area) > 1e-5)
    # Rows recover the weights of B and C from a pixel relative to A.
    transform = np.stack((ac[:, 1], -ac[:, 0], -ab[:, 1], ab[:, 0])) * inv_area

    first = np.maximum(0, np.ceil(projected.min(axis=1))).astype(np.int32)
    last = np.minimum((width - 1, height - 1), np.floor(projected.max(axis=1))).astype(np.int32)
    extent = last - first + 1
    box_w, box_h = extent.T
    count = np.where((box_w > 0) & (box_h > 0) & (inv_area != 0), box_w * box_h, 0)
    packed = np.zeros(width * height, dtype=np.int64)
    ids = len(triangles) + 1

    def weights(face, px, py):
        x = px.astype(np.float32) - origin[face, 0]
        y = py.astype(np.float32) - origin[face, 1]
        xx, xy, yx, yy = transform[:, face]
        return xx * x + xy * y, yx * x + yy * y

    # Batch triangles with similar bounds. Encode depth and triangle index in
    # one integer so overlapping pixels can choose the nearest triangle.
    limit = 1
    max_count = count.max()
    while limit // 2 < max_count:
        group = np.flatnonzero((count > limit // 2) & (count <= limit))
        k = np.arange(limit)
        for faces in np.array_split(group, max(1, len(group) * limit // 160_000 + 1)):
            row, sample = np.nonzero(k < count[faces, None])
            face = faces[row]
            py, px = np.divmod(sample.astype(np.int32), box_w[face])
            px += first[face, 0]
            py += first[face, 1]
            u, v = weights(face, px, py)
            inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.000001)
            face, u, v = face[inside], u[inside], v[inside]
            a, b, c = depth[face].T
            z = a + (b - a) * u + (c - a) * v
            encoded = ((z + 8) * 1_000_000).astype(np.int64) * ids + face + 1
            np.maximum.at(packed, py[inside] * width + px[inside], encoded)
        limit *= 2

    hit = np.flatnonzero(packed)
    face = packed[hit] % ids - 1
    py, px = np.divmod(hit, width)
    u, v = weights(face, px, py)
    normals = np.einsum("ijk,ij->ik", triangles[face, :, 3:6], np.column_stack((1 - u - v, u, v)))
    normals /= np.maximum(1e-6, np.linalg.norm(normals, axis=1, keepdims=True))
    diffuse = np.maximum(0, normals @ _LIGHT)
    shine = np.maximum(0, normals @ _HALF_VECTOR) ** 14 * triangles[face, 0, 9]
    colour = triangles[face, 0, 6:9] * (0.53 + diffuse * 0.72)[:, None]
    colour += shine[:, None] * (0.55, 0.58, 0.53) + (0.019, 0.033, 0.038)
    rgba = np.zeros((height * width, 4), dtype=np.uint8)
    rgba[hit, :3] = np.minimum(colour, 1) * 255
    rgba[hit, 3] = 255
    return pg.image.frombytes(rgba.tobytes(), size, "RGBA")


@lru_cache(maxsize=24)
def _model(number, paint, stage, front, rear, skirt, clearance):
    """Render the established model once for each visible setup."""
    body = body_mesh(number, paint, Wing(stage, front, rear), skirt).copy()
    pose = np.eye(4, dtype=np.float32)
    if skirt:
        drop = (clearance - 32) / 1000
        body[:, 2] += drop
        pose[2, 3] = drop
    wheels, axles = _wheel_geometry()
    gear = suspension_mesh(pose, axles, 0)
    triangles = np.concatenate((body, gear, wheels)).reshape(-1, 3, 10)
    normals = triangles[..., 3:6].mean(axis=1)
    triangles = triangles[normals @ _VIEW > -0.02]
    positions = triangles[..., :3]

    crop = pg.Rect(103, 59, 459, 149)
    shift = np.array((_ORIGIN[0] - crop.x, _ORIGIN[1] - crop.y), dtype=np.float32)
    projected = (positions @ _PROJECTION * _PPM + shift) * 2
    image = _rasterize(projected, positions @ _VIEW, triangles, (crop.w * 2, crop.h * 2))
    # Filter colour and alpha together so the thin pale tubes stay bright.
    model = pg.transform.smoothscale(image, crop.size)
    return model, crop.topleft


def _bubble(x, centre, reach):
    return exp(-((x - centre) / reach) ** 2)


def _wake(x, edge):
    """A smooth turn downstream that subsides as the smoke leaves the test section."""
    advance = max(0.0, x - edge)
    return advance / 44 * exp(1 - advance / 44)


def _displacement(x, y, stage, front, rear, speed, seal):
    # Higher smoke lines clear the cockpit. Lower lines reveal the wheel
    # wakes, while the skirted floor pulls the bottom line into its throat.
    height = (y - 52) / 146
    body = _bubble(x, 331, 122)
    offset = -body * 23 * height if y < 145 else body * (195 - y) * 0.31
    if front:
        distance = _bubble(y, 168, 34)
        offset -= front * 3.55 * speed * distance * _wake(x, 148)
    if rear:
        level = 128 if stage == 3 else 77
        distance = _bubble(y, level, 35)
        offset -= rear * 5.4 * speed * distance * _wake(x, 473)
    if seal and y > 177:
        amplitude = (y - 177) / 19
        offset += 7 * seal * amplitude * _bubble(x, 337, 89)
        offset -= 8 * seal * amplitude * _wake(x, 454)
    return offset


@lru_cache(maxsize=48)
def _paths(stage, front, rear, speed, floor):
    velocity = 0.65 + speed / 490
    seal = 0.0
    if floor and floor.active:
        reading = floor.sample(speed / 3.6)
        seal = 0.25 + 0.75 * reading.seal
    paths = []
    for y in (47, 61, 76, 92, 110, 126, 144, 163, 181, 193):
        line = tuple((x, y + _displacement(x, y, stage, front, rear, velocity, seal))
                     for x in range(_X_IN, _X_OUT + 1, 3))
        paths.append(line)
    return paths


def _stream(dst, paths, speed, elapsed, running):
    """Trace particles move with velocity along stationary guide lines."""
    for i, points in enumerate(paths):
        colour = (59, 112, 126) if i % 2 else (52, 98, 115)
        pg.draw.aalines(dst, colour, False, points)
        if not running:
            continue
        reach = 91 + (i % 4) * 11
        travel = elapsed * (38 + speed * 0.44) + i * 28
        tail = 4 + round(speed / 48)
        for head in range(int(travel / 3) % (reach // 3), len(points), reach // 3):
            if head < 2:
                continue
            start = max(0, head - tail)
            pg.draw.aalines(dst, (78, 150, 154), False, points[start:head + 1])
            pg.draw.aalines(dst, (146, 215, 201), False, points[max(start, head - 3):head + 1])
            if i % 3 == 1:
                x, y = points[head]
                pg.draw.aalines(dst, _GLOW, False, [(x - 5, y - 2), (x, y), (x - 5, y + 2)])


def draw_section(dst, rect, wing, number, speed, elapsed, *, floor=None, running=True):
    """Draw the 684 × 250 test-section inset at rect, with speed measured in km/h."""
    section = _chamber().copy()
    stage = wing.stage if wing.fitted else 0
    if floor and not floor.active:
        floor = None
    paths = _paths(stage, wing.front, wing.rear, speed, floor)
    section.blit(_stand(), (0, 0))
    _stream(section, paths, speed, elapsed, running)
    skirt, clearance = (floor.skirt, floor.height_mm) if floor else (None, 0)
    model, origin = _model(number, current().paint, stage, wing.front, wing.rear, skirt, clearance)
    section.blit(model, origin, special_flags=pg.BLEND_PREMULTIPLIED)
    dst.blit(section, pg.Rect(rect))

