"""Road furniture and surface profile for the long 1995 Adelaide course.

Stations are metres clockwise from the original timing line. Keep all the
street features in that frame, even for a reversed or relocated starting grid.
"""

import os
from pathlib import Path

import numpy as np
import pygame as pg

from .adelaide_lane import BOXES
from .adelaide_markings import CROSS_STREETS, street_paint
from .track import BARRIER, PX_PER_M, ROAD, RUNOFF
from .track_design import WALL_THICKNESS_M

CIRCUIT = Path(__file__).resolve().parents[1] / "circuits" / "Adelaide_1995.json"
BLUE = 0x103B88
GOLD = 0xFFBC1E
RED = 0xD52C24
STATE = (GOLD, RED, GOLD, BLUE)

# Station, sealed width (excluding verge) and crown fall in mm per metre.
# Reconstruction, not surveyed kerb lines. The third column is the symmetric
# drainage crown only. The underlying DEM already contains the transverse tilt.
# Open out at the junctions, flatten over their stop bars, narrow through the
# older streets and transition back onto the purpose-built racecourse loop.
_PROFILE = (
    (0, 12, 3),
    (140, 12, 3),
    (180, 11.6, 4),
    (221, 11.4, 4),
    (275, 12, 4),
    (315, 12, 4),
    (355, 13.5, 6),
    (394, 13, 15),
    (590, 13, 16),
    (641, 14, 5),
    (660, 13, 4),
    (692, 11.6, 14),
    (757, 11.6, 17),
    (801, 12.6, 4),
    (819, 12.4, 5),
    (851, 11.5, 17),
    (907, 11.5, 17),
    (948, 12.8, 4),
    (965, 12.6, 5),
    (993, 11.6, 16),
    (1074, 11.6, 17),
    (1108, 12.6, 6),
    (1146, 11.6, 16),
    (1190, 11.5, 15),
    (1244, 12.2, 9),
    (1315, 11.6, 14),
    (1390, 11.6, 14),
    (1434, 13.2, 4),
    (1452, 13.2, 5),
    (1492, 12.4, 16),
    (1700, 12.4, 16),
    (1750, 13.1, 6),
    (1806, 12.5, 8),
    (1860, 13.3, 11),
    (1940, 13.6, 15),
    (2095, 13.6, 15),
    (2132, 14, 5),
    (2176, 13.6, 15),
    (2304, 13.6, 15),
    (2345, 14, 5),
    (2387, 13.6, 15),
    (2610, 13.6, 15),
    (2688, 14.4, 4),
    (2727, 13.7, 5),
    (2778, 12.4, 14),
    (2830, 12.4, 14),
    (2876, 13, 5),
    (2935, 12, 9),
    (2974, 11.6, 4),
    (3140, 12, 4),
    (3360, 12, 4),
    (3425, 13.4, 3),
    (3460, 13, 3),
    (3500, 12, 3),
)

# Offsets from the centre of the straight. Negative stations precede the line.
PIT_IN, PIT_OUT = -212, 48
PIT_WALL = 7.25
_APRON = (
    (-296, 0),
    (-268, 5),
    (-235, 10.5),
    (-214, 11.9),
    (35, 11.9),
    (68, 9),
    (112, 4.8),
    (148, 0),
)


def _profile(values, column=1):
    data = np.transpose(values)
    return np.interp(np.arange(3780), data[0], data[column], period=3780)


def half_widths():
    return _profile(_PROFILE) * 0.5


def pit_apron():
    """Extra drivable width on the pit side, including the two blend zones."""
    return _profile(_APRON)


def hills_mesh():
    """Distant terrain in the same east, south, up frame as the streets."""
    with np.load(CIRCUIT.with_suffix(".hills.npz")) as data:
        x, y = data["x"], data["y"]
        z = data["decimetres"].astype("f4") * 0.1
    # The city apron extends at its edge elevation, while the ground east
    # of it already rises towards the hills. Tuck the inner ring of the DEM
    # below the apron so low cameras cannot see sky through the difference.
    # Retain the surveyed slopes for shading and the whole distant skyline.
    dy, dx = np.gradient(z, y, x)
    radius = np.hypot(x - 561.5, y[:, None] - 580.25)
    overlap = np.clip((1450 - radius) / 220, 0, 1)
    z -= overlap * np.maximum(z - 25, 0)
    vertices = np.ones((*z.shape, 6), dtype="f4")
    vertices[..., 0] = x
    vertices[..., 1] = y[:, None]
    vertices[..., 2] = z
    vertices[..., 3] = -dx
    vertices[..., 4] = -dy
    # Leave the streets and immediate surroundings to the finer LiDAR mesh.
    cols = len(x)
    outer = radius > 1050
    start = np.arange(z.size, dtype="u4").reshape(z.shape)[:-1, :-1][outer[:-1, :-1]]
    indices = start[:, None] + np.array([0, 1, cols, cols, 1, cols + 1], dtype="u4")
    # The three Mt Lofty TV towers are only about one pixel wide in the
    # cockpit. Tapered silhouettes face the city, rooted in the same DEM.
    masts = []
    for px, py, height in ((8959, 6325, 136), (8908, 6572, 150), (8934, 6726, 154)):
        foot = z[np.abs(y - py).argmin(), np.abs(x - px).argmin()] - 4
        for level, width in ((foot, 9), (foot + height, 2)):
            for w in (-width, width):
                masts.append([px + 0.57 * w, py - 0.82 * w, level, -0.82, -0.57, 0])
    towers = z.size + np.arange(0, len(masts), 4, dtype="u4")[:, None]
    tops = towers + np.array([0, 1, 2, 2, 1, 3], dtype="u4")
    return np.vstack((vertices.reshape(-1, 6), np.array(masts, "f4"))), np.r_[
        indices.ravel(), tops.ravel()
    ]


# Raised kerbs enter and leave the chicane and Brewery Bend on both sides.
KERBS = {
    -1: (
        (180, 210),
        (232, 258),
        (326, 368),
        (660, 680),
        (786, 826),
        (960, 980),
        (1188, 1268),
        (1344, 1366),
        (1446, 1466),
        (1742, 1774),
        (1826, 1880),
        (2726, 2754),
        (2840, 2894),
        (2934, 2974),
        (3058, 3108),
        (3322, 3348),
        (3474, 3510),
    ),
    1: (
        (162, 186),
        (212, 242),
        (356, 378),
        (630, 672),
        (818, 836),
        (936, 976),
        (1290, 1350),
        (1416, 1458),
        (1768, 1848),
        (2684, 2742),
        (2888, 2910),
        (2966, 2990),
        (3100, 3126),
        (3244, 3334),
        (3424, 3484),
    ),
}

# Estimated metres outside each white line. The right side of the pit straight
# opens for the apron. The city blocks are narrow, with room at intersections.
# The escape areas at Britannia and the final hairpin are on the left.
_VERGES = (
    # station, driver's left, right
    (0, 3.6, 1.0),
    (48, 3.6, 1.0),
    (76, 3.6, 5.2),
    (151, 3.6, 1.0),
    (175, 5, 3),
    (198, 5, 10),
    (212, 7, 7),
    (229, 10, 4.5),
    (265, 3, 4),
    (323, 2.5, 3),
    (351, 2.5, 4),
    (385, 1, 1),
    (600, 1, 1),
    (638, 5, 2.4),
    (653, 6, 2.4),
    (687, 1.3, 1.1),
    (765, 1.3, 1.1),
    (801, 2.4, 4.5),
    (816, 2.4, 4),
    (843, 1.1, 1.1),
    (911, 1.1, 1.1),
    (945, 4.5, 2.4),
    (963, 4, 2.4),
    (991, 1, 1.5),
    (1170, 1, 1.5),
    (1202, 2.5, 2.5),
    (1345, 2.5, 2.5),
    (1380, 1, 1),
    (1425, 5, 2.5),
    (1442, 5, 2.5),
    (1480, 1.1, 1.3),
    (1690, 1.1, 1.3),
    (1750, 3, 2.5),
    (1804, 4, 2.5),
    (1850, 6, 2.5),
    (1915, 1, 1.4),
    (2600, 1, 1.4),
    (2675, 5, 2.5),
    (2710, 12, 2.5),
    (2735, 7, 2.5),
    (2770, 1.1, 1.5),
    (2820, 1.1, 1.5),
    (2855, 2.5, 3.5),
    (2890, 2.5, 4),
    (2957, 2.5, 7),
    (3010, 3, 4),
    (3075, 3, 6),
    (3150, 4, 3),
    (3270, 7, 3),
    (3350, 4, 4),
    (3418, 6, 3),
    (3450, 13, 4),
    (3480, 9, 3),
    (3520, 3.6, 2.5),
    (3580, 3.6, 1),
)

# Small changes of surface at junctions and transitions onto the public roads.
_JOINTS = (
    316,
    363,
    612,
    670,
    784,
    826,
    930,
    978,
    1165,
    1269,
    1351,
    1406,
    1464,
    1734,
    1847,
    2122,
    2338,
    2635,
    2765,
    2848,
    2936,
    2973,
)


def cross_sections(track):
    """One sample per metre. Positive lateral offsets are to the right."""
    road = track._base
    along = np.roll(road, -1, axis=0) - np.roll(road, 1, axis=0)
    normal = np.column_stack((-along[:, 1], along[:, 0]))
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    gap = [_profile(_VERGES, column) for column in (1, 2)]
    gap[1] = np.maximum(gap[1], pit_apron() + 0.72)
    return road, normal, gap


def wall_distances(track):
    """Outer perimeter, including the garage face behind the pit divider."""
    return tuple(half_widths() + gap for gap in cross_sections(track)[2])


def _pavement(track, road, normal, half, apron, heights):
    """Project half-metre cell centres onto the strip once for all consumers.

    Sweep short cross-sections at subpixel spacing to find candidate pixels.
    Then use the local tangent to interpolate the actual station and signed
    lateral distance. A rectangular map-wide nearest-point search is costly.
    """
    mask = np.zeros_like(track.cells)
    drainage = np.full(mask.shape, 0.5, dtype="f2")
    crown = _profile(_PROFILE, 2) * 0.001
    offsets = np.arange(-12, 12.1, 0.25)
    for first in range(0, len(road), 180):
        stations = np.arange(first, first + 180, 0.25)
        k = stations.astype(int)
        fraction = (stations - k)[:, None]
        j = (k + 1) % len(road)
        centre = road[k] + fraction * (road[j] - road[k])
        n = normal[k] + fraction * (normal[j] - normal[k])
        distances = np.arange(-12, 19.5, 0.25) if apron[k].any() else offsets
        xy = centre[:, None] + n[:, None] * distances[None, :, None]
        x, y = np.moveaxis((xy * PX_PER_M).astype(int), -1, 0)
        cells, index = np.unique(y * mask.shape[1] + x, return_index=True)
        y, x = np.divmod(cells, mask.shape[1])
        k = k[index // len(distances)]
        delta = (np.stack((x, y), axis=1) + 0.5) / PX_PER_M - road[k]
        along = delta[:, 0] * normal[k, 1] - delta[:, 1] * normal[k, 0]
        across = np.sum(delta * normal[k], axis=1)
        j = (k + np.sign(along).astype(int)) % len(road)

        def sample(values, k=k, j=j, along=along):
            return values[k] + np.abs(along) * (values[j] - values[k])

        width = sample(half)
        extra = sample(apron)
        inward = width - abs(across) + np.where(across > 0, extra, 0)
        # Define both white edges of the island continuously in metres.
        # Deriving those lines from diagonal collision pixels makes them
        # ripple on camera, especially alongside the garages.
        s = (k + along + len(road) / 2) % len(road) - len(road) / 2
        beside = np.maximum(width - across, across - 9.05)
        past = np.maximum(PIT_IN - s, s - PIT_OUT)
        inward = np.minimum(inward, np.maximum(beside, past))
        mask[y, x] = np.rint(255 * np.clip(0.5 + inward, 0, 1)).astype("u1")
        # Round the ridge across the central metre. Fade out the added
        # crown beyond the gutters, preserving the surveyed centre level.
        edge = np.minimum(abs(across), width)
        fall = sample(crown)
        blend = np.clip(1 - (abs(across) - width) / 4, 0, 1)
        # Use the pristine level even where adjacent blocks overlap.
        heights[y, x] = track.layers["height"][y, x] - fall * blend * (
            np.sqrt(edge * edge + 0.25) - 0.5
        )
        drainage[y, x] = 0.48 + 12 * fall - 0.25 * (edge / width) ** 3
    track.layers["height"] = heights
    track.layers["drainage"] = drainage
    return mask


def configure(track):
    """Build grip, bump, drainage, timing and barrier geometry together."""
    track.adelaide_parody = os.getenv("DOWNFORCE_ADELAIDE_ADS", "").strip().lower() != "historical"
    road, normal, gaps = cross_sections(track)
    half, apron = half_widths(), pit_apron()
    track.timing_widths = np.column_stack((half, half + apron))
    rows, cols = track.cells.shape
    wall = pg.Surface((cols, rows), depth=8)
    for side, gap in zip((-1, 1), gaps, strict=True):
        inner = road + (half + gap)[:, None] * side * normal
        outer = inner + WALL_THICKNESS_M * side * normal
        strip = np.concatenate((inner, inner[:1], outer[:1], outer[::-1]))
        pg.draw.polygon(wall, BARRIER, np.rint(strip * PX_PER_M - 0.5).astype(int).tolist())
    ends = np.array([PIT_IN, PIT_OUT])
    # Include the full faces in half-metre collision cells even where a
    # diagonal falls exactly between pixel centres.
    axis = normal[0, ::-1] * [1, -1]
    caps = road[ends] + np.array([[-0.35], [0.35]]) * axis
    divider = [caps + normal[ends] * d for d in (PIT_WALL - 0.20, PIT_WALL + 1)]
    corners = np.vstack((divider[0], divider[1][::-1]))
    pg.draw.polygon(wall, BARRIER, np.rint(corners * PX_PER_M - 0.5).astype(int).tolist())
    barriers = pg.surfarray.array2d(wall).T == BARRIER
    # Reuse the scratch surface. Centimetre-scale seams affect wheel loads and audio.
    wall.fill(0)
    for i in _JOINTS:
        a, b = (road[i] + normal[i] * half[i] * np.array([[-1], [1]])) * PX_PER_M
        pg.draw.line(wall, 8 if i in (316, 1165, 1847, 2936) else 4, a, b, 2)
    # A wheel crossing the lip unloads briefly. The bump layer stores an
    # effective step, not the full height of the ramped kerb.
    for side, sections in KERBS.items():
        for first, last in sections:
            edge = slice(first, last + 1)
            lip = road[edge] + side * (half[edge, None] + 0.78) * normal[edge]
            kick = 24 if 1740 < first < 1900 else 16
            pg.draw.lines(wall, kick, False, (lip * PX_PER_M).tolist(), 2)
    track.layers["bumps"] = pg.surfarray.array2d(wall).T.astype("f2") * np.float16(0.001)
    # The survey samples include both map edges. The physics raster samples
    # pixel centres, halfway between boundaries at half-metre intervals.
    survey = np.loadtxt(CIRCUIT.with_suffix(".csv"), delimiter=",", dtype="f4")
    heights = survey
    for axis, size in enumerate((rows, cols)):
        data = heights.swapaxes(axis, 0)
        q = (np.arange(size) + 0.5) * ((len(data) - 1) / size)
        i = q.astype(int)
        t = (q - i).astype("f4")[:, None]
        heights = (data[i] + (data[i + 1] - data[i]) * t).swapaxes(axis, 0)
    track.layers["height"] = heights
    mask = _pavement(track, road, normal, half, apron, heights.copy())
    mask[barriers] = 0
    track.adelaide_mask = mask
    track.cells.fill(RUNOFF)
    track.cells[mask >= 128] = ROAD
    track.cells[barriers] = BARRIER


# Gutter runs between side streets, common to the plan and the 3D channels.
# Match the kerb setback so the inner lip clears whole half-metre road cells.
GUTTER_IN = 0.38
GUTTER_WIDTH = 0.40
GUTTERS = (
    (388, 608),
    (681, 690),
    (705, 767),
    (839, 925),
    (985, 1023),
    (1037, 1100),
    (1116, 1162),
    (1368, 1416),
    (1476, 1729),
    (1880, 2124),
    (2140, 2337),
    (2353, 2644),
    (2760, 2820),
)


def grates(start, end):
    return range(start + 9, end - 1, 39)


def _pit_lines(line, yellow, light):
    """Shared layout for the software map and the close-up 3D paint mask."""
    line(yellow, (-291, 5.8), (-234, 11.6), (-201, 12.9), (30, 12.9), (115, 7.4), width=2)
    line(yellow, (-270, 6), (PIT_IN, 7), (PIT_OUT, 7), width=2)
    # The race-start view shows a small empty island inside the pit-exit
    # chevrons. A broken line continues from the nose into the merge.
    line(yellow, (PIT_OUT, 7), (64, 6.2), (104, 6.2), (64, 10.4), (PIT_OUT, 10.4), width=2)
    for i in range(64, 102, 3):
        w = 0.105 * (104 - i)
        points = [(i, 6.2), (i + 2, 6.2 + w * 0.47), (i, 6.2 + w)]
        if i < 82:
            line(yellow, points[0], (i + 1, 6.2 + w * 0.20), width=2)
            line(yellow, points[-1], (i + 1, 6.2 + w * 0.78), width=2)
        else:
            line(yellow, *points, width=2)
    for i in range(107, 141, 5):
        line(yellow, (i, 6.2), (i + 3, 6.2), width=2)
    for i in range(-195, 22, 8):
        line(light, (i, 17.4), (i, 13.5), (i + 5, 13.5), (i + 5, 17.4))
    for i in BOXES:
        line(yellow, (i - 3, 14.3), (i - 3, 16.8), (i + 3, 16.8), (i + 3, 14.3), width=2)
    line(light, (0, 8.1), (0, 17.8), width=2)


def paint(image, track, ppm, *, classic):
    """Existing city lane paint, sealed joints, pit apron and parkland traps."""
    road, normal, gaps = cross_sections(track)
    from .adelaide_paddock import paint_paddock
    from .adelaide_villages import paint_villages

    paint_villages(image, ppm, classic)
    half = half_widths()
    dark, light = (77, 77, 76), (180, 175, 160)
    yellow = (246, 187, 46)

    def point(s, across):
        i = np.asarray(s) % len(road)
        return (road[i] + normal[i] * np.asarray(across)[..., None]) * ppm

    def strip(a, b, lo, hi, colour):
        stations = np.arange(a, b + 1)
        poly = np.concatenate((point(stations, lo), point(stations, hi)[::-1]))
        pg.draw.polygon(image, colour, poly.tolist())

    def line(colour, *points, width=1):
        # Pixel centres, as in the road mask. Blend thin paint across texels
        # to avoid visible steps on the long diagonals through town.
        path = [point(i, y) for i, y in points]
        if width == 1:
            pg.draw.aalines(image, colour, False, [p - 0.5 for p in path])
        else:
            pg.draw.lines(image, colour, False, path, width)

    # The temporary loop crosses the grass of Victoria Park. Elsewhere tarmac
    # runs almost to the concrete, with the old street markings showing through.
    for side, gap in zip((-1, 1), gaps, strict=True):
        for a, b, paint in (
            (0, 303, (146, 146, 80)),
            (303, 2940, (104, 97, 106)),
            (2940, 3780, (146, 146, 80)),
        ):
            k = np.arange(a, b + 1) % len(road)
            # Carry the sealed shoulder beneath the full width of the city wall.
            outer = half[k] + gap[k] + (0.68 if a == 303 else 0)
            strip(a, b, side * (half[k] + 0.05), side * outer, paint)
        for a, b in (
            [(212, 250), (2682, 2742), (3230, 3300), (3412, 3494)]
            if side < 0
            else [(182, 215), (2934, 2996)]
        ):
            k = slice(a, b + 1)
            strip(a, b, side * (half[k] + 1.8), side * (half[k] + gap[k]), (211, 193, 161))
    for a, b, side in ((180, 208, -1), (218, 242, 1), (3430, 3474, 1)):
        strip(a, b, side * (half[a : b + 1] + 0.25), side * 9.8, (33, 76, 151))

    # Public footpaths on the built-up side and side streets continuing
    # beyond the barriers. The park side remains grass.
    for a, b in ((668, 781), (823, 934), (972, 1416), (1885, 2674)):
        strip(a, b, -8.8, -28, (155, 143, 131))
        strip(a, b, -9.1, -10, (185, 181, 169))
    for first_y, start, end, radius in CROSS_STREETS:
        # Continue below the final kerb of each closed street up to the
        # temporary wall. The east/west axes match the raised footpaths.
        x = np.array((start, end + 1))
        centre = np.column_stack((0.9982 * x, first_y - 0.06 * x)) * ppm
        for w, shade in ((radius + 3.6, (160, 150, 135)), (radius, (101, 95, 101))):
            pg.draw.line(image, shade, *centre, round(2 * w * ppm))
        pg.draw.line(image, light, *centre, max(1, round(0.15 * ppm)))
    for i in (1108, 1360, 2132, 2345):
        for side in (1,) if i == 1108 else (-1, 1):
            strip(i - 6, i + 6, side * 7.8, side * 38, (101, 95, 101))
            line(light, (i, side * 15), (i, side * 26))

    # Staggered patches on the street section and fine sealant at the joins.
    for a, b, lo, hi in (
        (381, 423, -5, 0),
        (670, 691, 0, 5.5),
        (939, 950, -4, 4),
        (1180, 1216, 0, 4),
        (1607, 1638, -3, 0),
        (1863, 1880, -5, 4.5),
        (2205, 2258, 1, 5.5),
        (2625, 2640, -5.2, -1),
        (2760, 2766, -3, 3),
    ):
        strip(a, b, lo, hi, (91, 91, 89))
    for i in _JOINTS:
        line(dark, (i, -half[i]), (i, half[i]))
    if classic:

        def marking(tone, *points, width=0.125):
            # The street stencils include fractional metres at each corner.
            s, y = np.asarray(points).T
            k = s.astype(int)
            t = (s - k)[:, None]
            path = (point(k, y) * (1 - t) + point(k + 1, y) * t - 0.5).tolist()
            v = round(99 + 0.72 * (tone - 128))
            colour = (v, v - 3, v - 12)
            if not width:
                pg.draw.polygon(image, colour, path)
            elif width * ppm < 1.5:
                pg.draw.aalines(image, colour, False, path)
            else:
                pg.draw.lines(image, colour, False, path, round(width * ppm))

        street_paint(marking, half)

        # The 3D scene has its own channel and ironwork above this surface.
        for side in (-1, 1):
            for start, end in GUTTERS:
                inner = half[start : end + 1] + GUTTER_IN
                strip(start, end, side * inner, side * (inner + GUTTER_WIDTH), (139, 134, 122))
                for i in grates(start, end):
                    d = half[i] + GUTTER_IN
                    strip(i, i + 1, side * d, side * (d + GUTTER_WIDTH), (57, 60, 59))
                    y = side * (d + GUTTER_WIDTH / 2)
                    line(light, (i, y), (i + 1, y))

    # Follow the split and merge to the working lane, leaving yellow chevrons
    # on the track side of the pit exit. The blue wall ends between the ramps.
    stations = np.arange(-296, 149)
    outer = 6 + pit_apron()[stations]
    strip(-296, 148, 6, outer, (119, 117, 111))
    # Pave the trolley path from the outside white line to the garage doors.
    strip(-203, 26, 17.9, 47, (144, 140, 129))
    if classic:
        _pit_lines(line, yellow, light)
    paint_paddock(image, ppm, road, normal, classic)

    # Restore the full perimeter over the road paint in the software view.
    # In 3D these features have their own height and cast shadows.
    if classic:
        from .adelaide_surrounds import classic_details

        classic_details(image, track, ppm)
        palette = [pg.Color((c << 8) | 255) for c in STATE]
        stations = np.arange(len(road))
        for side, gap in zip((-1, 1), gaps, strict=True):
            for first, last in KERBS[side]:
                for i in range(first, last, 2):
                    strip(
                        i,
                        i + 2,
                        side * (half[i] + 0.38),
                        side * (half[i] + 1.6),
                        palette[i // 2 % 4],
                    )
            wall = point(stations, side * (half + 0.5 + gap)).tolist()
            pg.draw.lines(image, (29, 42, 58), True, wall, round(ppm * 1.3))
            pg.draw.lines(image, (188, 195, 202), True, wall, round(ppm * 0.55))
            edge = point(stations, side * half).tolist()
            pg.draw.lines(image, (230, 224, 199), True, edge, max(1, round(ppm * 0.26)))
        strip(PIT_IN, PIT_OUT, PIT_WALL, PIT_WALL + 0.8, (28, 58, 137))
        line(light, (PIT_IN, PIT_WALL + 0.4), (PIT_OUT, PIT_WALL + 0.4), width=2)
