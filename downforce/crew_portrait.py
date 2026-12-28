"""Pit mechanics sculpted in millimetres, with +Y towards the face."""

from bisect import bisect_right
from itertools import pairwise
from math import copysign, cos, exp, pi, sin, tau

import numpy as np

from .car_mesh import _circle, _unit

_RUBBER = 0x242629
_STEEL = 0x85867F
_FRONT = (0, 0.10, 0.22, 0.41, 0.63, 0.82, 1)


def _tint(colour, target, strength):
    return sum(
        round(((colour >> shift) & 255) * (1 - strength)
              + ((target >> shift) & 255) * strength) << shift
        for shift in (16, 8, 0)
    )


def _mix(a, b, t):
    return a + (b - a) * t


def _normals(rings):
    across = np.roll(rings, -1, axis=1) - np.roll(rings, 1, axis=1)
    normals = np.cross(across, np.gradient(rings, axis=0))
    return normals / np.linalg.norm(normals, axis=2, keepdims=True)


def _gradient(m, points, normals, colours, shine):
    rows = [(*p, *n, *((c >> i & 255) / 255 for i in (16, 8, 0)), shine)
            for p, n, c in zip(points, normals, colours, strict=True)]
    for i in range(2, len(rows)):
        m.vertices.extend((rows[0], rows[i - 1], rows[i]))


def _shell(m, rings, colours, shine, gap=None):
    """Sweep a closed contour up from the lower edge, blending the normals."""
    rings = np.array(rings, dtype=float)
    normals = _normals(rings)
    for j, (a, b) in enumerate(pairwise(rings)):
        for i in range(len(a)):
            if gap is not None and (j, i) in gap:
                continue
            indices = ((j, i - 1), (j, i), (j + 1, i), (j + 1, i - 1))
            _gradient(m, (a[i - 1], a[i], b[i], b[i - 1]),
                      (normals[k] for k in indices), (colours[k] for k in indices), shine)
    return normals


class _Face:
    def __init__(self, m, head):
        nose = head.nose - 125
        jaw = head.jaw
        brow = (head.brow - 142) * 0.55
        # Width and depth at the chin, mandible, mouth, nostril, lower lid,
        # socket, brow ridge, forehead and skull. The outer eye sits behind
        # the upper cheek in profile, with the bridge rising between the eyes.
        sections = (
            (0, 33, 12, (80, 79, 77, 73, 65, 52)),
            (12, jaw - 11, -14, (94, 94, 92, 88, 80, 64)),
            (29, jaw, -35, (95, 94, 92, 87, 80, 62)),
            (45, jaw + 3, -51, (102, 102, 100, 92, 83, 65)),
            (57, jaw + 5, -66, (104, 103, 101, 95, 86, 69)),
            (69, jaw + 8, -81, (100, 100, 99, 96, 89, 73)),
            (77, 75, -88, (113 + nose, 115 + nose, 108, 96, 90, 76)),
            (87, 78, -94, (128 + nose, 123 + nose, 108, 95, 92, 78)),
            (97, 80, -97, (123 + nose, 113, 99, 95, 94, 80)),
            (109, 81, -100, (117 + nose * 0.6, 106, 96, 96, 94, 78)),
            (122, 81, -102, (112 + nose * 0.4, 103, 94, 92, 86, 72)),
            (133 + brow, 81, -103, (111, 106, 100, 99, 94, 77)),
            (145 + brow, 82, -103, (104, 104, 103, 101, 95, 81)),
            (168, 83, -99, (100, 100, 99, 96, 89, 77)),
            (196, 78, -88, (87, 87, 86, 82, 75, 64)),
            (216, 62, -72, (64, 64, 63, 60, 53, 45)),
            (230, 32, -45, (30, 30, 29, 26, 21, 15)),
            (234, 13, -23, (10, 10, 9, 8, 6, 3)),
        )
        rings = []
        colours = []
        for z, w, back, front in sections:
            w += 0.25 * (jaw - 64) * max(0, 1 - abs(105 - z) / 42)
            y_at_ear = _mix(20, 1, min(1, z / 112)) if z < 216 else -4
            side = [(f * w, y, z) for f, y in zip(_FRONT, (*front, y_at_ear), strict=True)]
            side.extend(((0.89 * w, _mix(y_at_ear, back, 0.57), z),
                         (0.56 * w, _mix(y_at_ear, back, 0.88), z), (0, back, z)))
            ring = [side[0], *((-x, y, z) for x, y, z in side[1:-1]), side[-1],
                    *side[-2:0:-1]]
            rings.append(ring)
            cheek = {69: 0.035, 77: 0.075, 87: 0.13, 97: 0.10, 109: 0.04}.get(z, 0)
            palette = [head.skin] * len(side)
            for i in (4, 5):
                palette[i] = _tint(head.skin, 0xCB6A5B, cheek)
            if z < 57:
                for i in range(2, 9):
                    palette[i] = _tint(head.skin, 0x755950, 0.07 + 0.01 * i)
            if z in (77, 87):
                palette[0:2] = [_tint(head.skin, 0xC56C5A, 0.10)] * 2
            if z == 122:
                for i in (2, 3, 4):
                    palette[i] = _tint(head.skin, 0x825D55, 0.15)
            colours.append([*palette, *palette[-2:0:-1]])
        self.z = tuple(row[0] for row in sections)
        self.rings = np.array(rings)
        normals = _shell(m, rings, np.array(colours), 0.075)
        # Positive x, from the nose ridge toward the temple. Face details use
        # the same triangles as the skin so they sit on the sculpted contour.
        indices = (0, -1, -2, -3, -4, -5, -6)
        self.front = self.rings[:, indices, :]
        self.normals = normals[:, indices, :]
        m.face(head.skin, rings[0][::-1], 0.06)
        m.face(head.skin, rings[-1], 0.06)

    def surface(self, x, z, lift):
        j = min(bisect_right(self.z, z) - 1, len(self.z) - 2)
        t = (z - self.z[j]) / (self.z[j + 1] - self.z[j])
        points = _mix(self.front[j], self.front[j + 1], t)
        across = abs(x)
        i = min(bisect_right(points[:, 0], across) - 1, len(_FRONT) - 2)
        left, right = points[i:i + 2]
        n_left, n_right = _mix(self.normals[j, i:i + 2], self.normals[j + 1, i:i + 2], t)
        split = _mix(self.front[j, i + 1], self.front[j + 1, i], t)
        n_split = _mix(self.normals[j, i + 1], self.normals[j + 1, i], t)
        if across > split[0] and t > 0:
            left, n_left = split, n_split
        elif t < 1 and split[0] > left[0]:
            right, n_right = split, n_split
        u = (across - left[0]) / (right[0] - left[0])
        normal = _mix(n_left, n_right, u)
        normal[0] *= -1 if x < 0 else 1
        return (x, _mix(left[1], right[1], u) + lift, z), _unit(normal)

    def relief(self, m, colour, outline, lift, shine=0.035):
        points, normals = zip(*(self.surface(x, z, lift) for x, z in outline), strict=True)
        m.face(colour, points, shine, normals)


def _eyes(m, face, head):
    shadow = _tint(head.skin, 0x674138, 0.35)
    lash = _tint(head.hair, 0x342128, 0.48)
    for side in (-1, 1):
        spacing = (head.jaw - 64) * 0.19

        def relief(colour, outline, lift, shine=0.035):
            face.relief(m, colour, [((x + spacing) * side, z) for x, z in outline], lift, shine)

        relief(shadow, ((15, 118), (24, 128), (39, 132), (55, 125),
                        (45, 114), (29, 112)), 2.0)
        relief(0xE4CFB7, ((17, 118), (26, 126), (40, 129), (52, 124),
                          (44, 117), (34, 114.5), (25, 115.5)), 3.6, 0.12)
        # The upper lid crosses the iris. Its warm top edge remains legible in
        # profile even when a cap's peak puts the eye in shade.
        relief(head.iris, [(34 + 5.6 * x, 122 + 5.2 * z) for x, z in _circle(9)], 4.7)
        relief(0x231D1D, [(34 + 2.5 * x, 122 + 2.8 * z) for x, z in _circle(7)], 5.3)
        relief(0xEBDFCB, [(33 + 1.15 * x, 124 + 1.15 * z) for x, z in _circle(5)], 6.0)
        relief(lash, ((17, 118), (26, 127), (40, 130), (52, 124), (40, 128), (27, 125)), 5.4)
        relief(_tint(head.skin, 0x9A6256, 0.40),
               ((18, 117), (32, 114.5), (43, 116.5), (51, 122), (44, 114.5), (32, 113)), 4.2)
        brow = head.brow - 142
        guides = ((13, 135, 138), (22, 136 + brow, 141 + brow),
                  (38, 137 + brow, 142 + brow), (53, 134 + brow, 139 + brow),
                  (59, 133 + brow, 134 + brow))
        for (x, lo, hi), (xx, low, high) in pairwise(guides):
            relief(_tint(head.hair, head.skin, 0.13),
                   ((x, lo), (x, hi), (xx, high), (xx, low)), 2.8)
        relief(_tint(head.skin, 0x613B32, 0.72),
               ((9, 76.5), (13, 80), (18, 80.5), (21, 77.3), (16, 75.6)), 1.65)


def _mouth(m, face, head):
    lower = _tint(head.skin, 0xA75958, 0.29)
    upper = _tint(head.skin, 0x8B5049, 0.42)
    crease = _tint(head.skin, 0x593430, 0.69)
    for side in (-1, 1):
        width = 1 + (head.jaw - 64) * 0.012

        def relief(colour, outline, lift):
            face.relief(m, colour, [(x * width * side, z) for x, z in outline], lift)

        relief(upper, ((0, 47.5), (0, 52), (8, 54), (16, 52), (28, 47), (14, 48)), 1.8)
        relief(lower, ((0, 47.5), (13, 48), (28, 47), (14, 43), (0, 42.4)), 2.4)
        relief(crease, ((0, 47), (0, 49.2), (12, 49.4), (26, 47.8), (29, 46), (12, 47.5)), 3.7)
        if head.moustache:
            relief(head.hair, ((0, 53), (0, 65), (8, 67), (21, 63),
                               (31, 56), (34, 46), (26, 48), (19, 53), (9, 56)), 5)
            relief(_tint(head.hair, head.skin, 0.19),
                   ((2, 63), (8, 65), (18, 62), (27, 55), (18, 60), (8, 63)), 5.8)


def _ears(m, head):
    # Rounded helix around a recessed concha, with the lobe closest to the jaw.
    outline = ((18, 106), (17, 119), (7, 127), (-6, 128), (-19, 121),
               (-22, 108), (-16, 92), (-8, 80), (2, 76), (11, 83), (13, 94))
    skin = head.skin
    warm = _tint(skin, 0xBE6C5B, 0.24)
    hollow = _tint(skin, 0x75443B, 0.50)
    for side in (-1, 1):
        loops = [[(side * (x + (2 if y < 0 else 0)), _mix(1, y, scale), _mix(103, z, scale))
                  for y, z in outline] for x, scale in ((73, 0.84), (85, 1), (93, 0.72), (84, 0.40))]
        for (a, b), colour in zip(pairwise(loops), (skin, warm, hollow), strict=True):
            for i in range(len(outline)):
                corners = (a[i - 1], a[i], b[i], b[i - 1])
                m.face(colour, corners if side > 0 else corners[::-1], 0.055)
        m.face(hollow, loops[-1] if side > 0 else loops[-1][::-1], 0.045)
        m.ball((side * 87, 11, 101), (5, 7, 8), warm, 0.055, n=6, m=4)


# Hairlines sampled from centre forehead to centre nape. Narrow sideburns
# sit ahead of the ears. The two longer styles extend below the occiput.
_HAIRCUTS = {
    "temples": ((177, 192, 197, 105, 134, 103, 89, 82), 10, 11, 0.42),
    "receding": ((224, 225, 212, 134, 136, 114, 97, 84), 5, 4, 0.24),
    "side part": ((180, 184, 151, 98, 139, 112, 85, 78), 11, 15, 0.35),
    "crop": ((166, 170, 159, 111, 142, 121, 105, 97), 4, 5, 0.16),
    "swept": ((165, 168, 153, 97, 133, 107, 81, 73), 15, 17, 0.60),
    "wavy": ((161, 167, 147, 96, 128, 92, 75, 66), 15, 13, 0.36),
    "mullet": ((171, 173, 151, 95, 136, 90, 61, 54), 11, 15, 0.55),
}
_HAIRLINE_ANGLES = (0, 0.35, 0.64, 0.97, 1.30, 1.85, 2.55, pi)
_LOCKS = {
    "temples": ((-0.18, 0.37, 0.25, 8), (0.09, 0.30, 0.18, 6)),
    "receding": ((-0.20, 0.33, 0.27, 3),),
    "side part": ((-0.43, 0.40, 0.27, 8), (-0.79, 0.53, 0.22, 6)),
    "crop": ((-0.38, 0.41, 0.16, 6), (-0.06, 0.33, 0.17, 7), (0.28, 0.28, 0.19, 5)),
    "swept": ((0.12, 0.35, 0.21, 10), (0.44, 0.35, 0.19, 14), (0.74, 0.40, 0.21, 8)),
    "wavy": ((-0.48, 0.35, 0.24, 9), (-0.06, 0.48, 0.20, 12), (0.51, 0.25, 0.23, 8)),
    "mullet": ((0.09, 0.33, 0.23, 8), (0.50, 0.34, 0.21, 10), (0.82, 0.42, 0.20, 6)),
}


def _scalp(face, theta, z):
    j = bisect_right(face.z, z) - 1
    t = (z - face.z[j]) / (face.z[j + 1] - face.z[j])
    ring = _mix(face.rings[j], face.rings[j + 1], t)
    x, y = ring[:, 0], ring[:, 1] + 8
    angles = np.arctan2(-x, y) % tau
    return np.interp(theta % tau, np.r_[angles, tau], np.r_[np.hypot(x, y), y[0]])


def _hair(m, face, head):
    line, bulk, height, sweep = _HAIRCUTS[head.haircut]
    rows, columns = (0, 0.12, 0.29, 0.48, 0.66, 0.81, 0.92, 0.99), 36
    locks = _LOCKS[head.haircut]
    if head.cap:
        bulk, height, sweep = 1.5, -3, sweep * 0.2
        rows, columns = (0, 0.20, 0.48, 0.77, 0.99), 24
        locks = ()
    rings, colours = [], []
    for t in rows:
        ring, palette = [], []
        for i in range(columns):
            root = tau * i / columns
            theta = root + sweep * head.part * sin(pi * t) * (0.55 + 0.45 * cos(root))
            arc = min(root, tau - root)
            start = np.interp(arc, _HAIRLINE_ANGLES, line)
            wave = cos(8 * root + 3 * t) + 0.36 * cos(13 * root - 4 * t)
            if head.haircut == "wavy":
                wave *= 1.7
            start += wave * bulk * 0.30 + 5 * sin(root) * head.part
            z = _mix(start, 233, t)
            crown = sin(pi * t / 2)
            # Broad channels follow the sweep of the silhouette. Keep the
            # valleys shallow and break them up with a finer set of strands.
            phase = 12 * root + 2.5 * sin(root) + 3 * t
            rib = cos(phase) + 0.36 * cos(19 * root + 1.8 * t)
            part = exp(-((sin((root - 0.48 * head.part) / 2) / 0.08) ** 2))
            thickness = 2 + (bulk + 1.8 * rib + 1.8 * wave) * sin(pi * t) ** 0.62
            thickness -= min(5, bulk * 0.4) * part * sin(pi * t)
            lift = 0
            for angle, centre, width, crest in locks:
                along = (t - centre) / 0.22
                across = 2 * sin((root - head.part * (angle + sweep * along * 0.32)) / 2)
                lift += crest * exp(-((across / width) ** 2 + along * along))
            thickness += lift
            if head.haircut == "mullet":
                thickness += max(0, (arc - 1.9) / 1.2) * 13 * (1 - t) ** 2
            if not head.cap and head.haircut == "swept":
                z += 7 * exp(-((root - 0.6) / 1.15) ** 2) * sin(pi * t)
            radius = _scalp(face, theta, z) + max(1, thickness)
            ring.append((-radius * sin(theta) - head.part * bulk * 0.7 * crown,
                         radius * cos(theta) - 8, z + height * crown))
            tint = max(0, 0.065 + 0.047 * rib + 0.026 * wave - 0.09 * part + lift * 0.006)
            colour = _tint(head.hair, 0xC39F79, tint)
            if head.haircut in ("temples", "receding"):
                grey = exp(-((arc - 1.04) / 0.45) ** 2) * (1 - t)
                colour = _tint(colour, 0xE3E0D8, grey * (0.83 + 0.12 * rib))
            palette.append(_tint(colour, 0x151415, 0.18 * (1 - t) + 0.18 * part))
        rings.append(ring)
        colours.append(palette)
    normals = _shell(m, rings, np.array(colours), 0.10)
    top = (-head.part * bulk * 0.7, -11, 234 + height)
    for i in range(len(rings[-1])):
        m.face(head.hair, (rings[-1][i - 1], rings[-1][i], top), 0.10,
               (normals[-1, i - 1], normals[-1, i], (0, 0, 1)))


def _cap(m, head):
    direction, colour, peak = head.cap, head.cap_colour, head.peak
    angles = _circle(28)
    # A low six-panel cotton crown, rounded over the seams and higher at
    # the button. The lower back folds away under the adjuster strap.
    rings = []
    colours = []
    for j, (width, depth, z) in enumerate(((91, 110, 158), (94, 113, 164),
                                            (93, 112, 183), (88, 106, 208),
                                            (72, 81, 230), (48, 53, 243), (17, 21, 249))):
        ring, palette = [], []
        for i, (c, s) in enumerate(angles):
            panel = cos(6 * tau * i / len(angles))
            fold = 1 - 0.012 * panel
            depth_curve = copysign(abs(c) ** (0.83 if j < 4 else 1), c)
            ring.append((-direction * s * width * fold, direction * (depth_curve * depth * fold - 4),
                         z + max(0, 1 - j / 4) * (2.5 * c + 1.5 * c * c)))
            palette.append(_tint(colour, 0x342B31, 0.09 if j == 0 else 0.022 * (1 + panel)))
        rings.append(ring)
        colours.append(palette)
    gap = {(1, i) for i in range(13, 17)}
    _shell(m, rings, np.array(colours), 0.05, gap)
    m.face(colour, rings[-1], 0.05)
    m.rod((0, -direction * 6, 248), (0, -direction * 6, 252), 7, colour,
          n=8, shine=0.055, caps=True)

    seam = _tint(colour, 0x483638, 0.17)
    for i in (0, 5, 9, 14, 19, 23):
        c, s = angles[i]
        profile = rings[2:] if i == 14 else rings
        points = [(x - 1.1 * direction * s, y + 1.1 * direction * c, z)
                  for x, y, z in (ring[i] for ring in profile)]
        for a, b in pairwise(points):
            m.face(seam, (a, b, (b[0] + c * 1.4, b[1] + s * 1.4, b[2]),
                          (a[0] + c * 1.4, a[1] + s * 1.4, a[2])), 0.055,
                   [_unit((-direction * s, direction * c, 0.31))] * 4)

    # The crescent brim has a curved top, darker underside and a thin edge.
    sections = ((-87, 46, 88), (-75, 65, 129), (-58, 78, 156),
                (-30, 88, 174), (0, 91, 179), (30, 88, 174),
                (58, 78, 156), (75, 65, 129), (87, 46, 88))

    def brim(x, y, offset):
        return direction * x, direction * y, 173 - 0.10 * y - 0.0011 * x * x + offset

    top = [(brim(x, start, 1), brim(x, end, 1)) for x, start, end in sections]
    bottom = [(brim(x, start, -4), brim(x, end, -4)) for x, start, end in sections]
    underside = _tint(peak, 0x24252A, 0.42)
    for (a, b), (c, d) in zip(pairwise(top), pairwise(bottom), strict=True):
        m.face(peak, (a[0], b[0], b[1], a[1]), 0.057)
        m.face(underside, (c[1], d[1], d[0], c[0]), 0.045)
        m.face(head.trim, (a[1], b[1], d[1], c[1]), 0.065)
        m.face(underside, (a[0], c[0], d[0], b[0]), 0.045)
    a, b = top[0], bottom[0]
    m.face(underside, (a[0], a[1], b[1], b[0]), 0.045)
    a, b = top[-1], bottom[-1]
    m.face(underside, (a[1], a[0], b[0], b[1]), 0.045)
    if head.chevrons:
        for side in (-1, 1):
            outer = ((1, 108, 173), (1, 109, 181), (28, 103, 195), (25, 105, 185))
            m.face(peak, [(side * direction * x, direction * y, z)
                          for x, y, z in outer[::side]], 0.04,
                   [(0, direction, 0)] * len(outer))
    # Back fastener remains visible with the visor reversed.
    m.box((direction * 10, -direction * 119, 165), (29, 3, 7), seam, 0.07)
    m.box((direction * 29, -direction * 116, 165), (10, 4, 9), 0x8C8980, 0.22)


def headset(m, head):
    """An over-head set with swivel-mounted cups, with an optional boom."""
    crown = 252 if head.cap else 236 + _HAIRCUTS[head.haircut][2]
    band = []
    for angle in np.linspace(-1.43, 1.43, 13):
        s, c = sin(angle), cos(angle)
        x, z = (108 + 28 * c) * s, _mix(111, crown, c)
        w = _mix(9, 13, c)
        band.append(((x, -12 + w, z), (x, -12 - w, z),
                     (x + 5 * s, -12 - w, z + 5 * c), (x + 5 * s, -12 + w, z + 5 * c)))
    for a, b in pairwise(band):
        for i, colour in enumerate((0x36383B, 0x272A2F, _RUBBER, 0x44464A)):
            m.face(colour, (a[i - 1], b[i - 1], b[i], a[i]), 0.18)
    for side in (-1, 1):
        # A pair of wire yokes hold the cushions clear of the band hinge.
        for y in (-35, 14):
            yoke = ((side * 106, -11, 144), (side * 116, y, 135), (side * 120, y, 112))
            for a, b in pairwise(yoke):
                m.rod(a, b, 2.5, _STEEL, n=6, shine=0.32, caps=True)
            m.ball(yoke[-1], (5, 4, 5), _RUBBER, 0.20, n=6, m=4)
        shell = head.earcup if head.earcup is not None else 0x34393B
        sections = ((77, 25, 32), (86, 33, 42), (98, 34, 44), (103, 32, 42),
                    (105, 32, 42), (119, 30, 39), (126, 23, 33), (129, 15, 25))
        rings = [[(side * x, -11 + y * c, 108 + z * s) for c, s in _circle(12)[::side]]
                 for x, y, z in sections]
        colours = (_RUBBER, 0x303235, 0x494A49, _RUBBER,
                   shell, shell, _tint(shell, 0xD0CCBE, 0.08))
        for (a, b), colour in zip(pairwise(rings), colours, strict=True):
            for i in range(len(a)):
                m.face(colour, (a[i - 1], a[i], b[i], b[i - 1]), 0.19)
        m.face(shell, rings[-1], 0.20)
        m.box((side * 130, -11, 105), (3.2, 22, 7), head.trim, 0.15)
        m.box((side * 127, -28, 94), (6, 6, 13), _RUBBER, 0.16)
    if head.microphone:
        boom = ((122, 12, 87), (116, 42, 71), (100, 79, 55), (74, 109, 48), (43, 124, 47))
        m.ball(boom[0], (8, 8, 8), _RUBBER, 0.16, n=7, m=4)
        for a, b in pairwise(boom):
            m.rod(a, b, 2.7, _RUBBER, n=6, shine=0.18, caps=True)
        m.ball(boom[-1], (12, 6, 6), 0x24272B, 0.055, n=8, m=5)


def build(m, head):
    """Add the head and return its surface for fitting further facial details."""
    face = _Face(m, head)
    _eyes(m, face, head)
    _mouth(m, face, head)
    _hair(m, face, head)
    if head.cap:
        _cap(m, head)
    if head.headset:
        headset(m, head)
    else:
        _ears(m, head)
    return face
