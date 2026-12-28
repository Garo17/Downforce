"""Outside broadcast helicopter. Metres, +Y nose, +X port, +Z up, origin under the mast."""

from functools import lru_cache
from itertools import pairwise

import numpy as np

from .car_mesh import _circle, _Mesh
from .human_mesh import INK, METAL
from .tv_mesh import _BLUE, _GOLD, _NAVY, _RED, _ident

MAIN_HUB = (0, 0, 1.69)
TAIL_HUB = (0.34, -6.82, 0.63)
CAMERA_PIVOT = (0, 2.24, -1.103)
_WHITE, _GLASS, _BLACK = 0xFCFAED, 0x254960, 0x101621


def _pipe(m, path, radius, colour, across, n=8, shine=0.44):
    """Sweep a round section through mitred bends with continuous highlights."""
    points = np.asarray(path)
    direction = np.diff(points, axis=0)
    direction /= np.linalg.norm(direction, axis=1)[:, None]
    tangent = np.vstack((direction[0], direction[1:] + direction[:-1], direction[-1]))
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    side = np.cross(tangent, across)
    side /= np.linalg.norm(side, axis=1)[:, None]
    up = np.cross(tangent, side)
    circle = np.asarray(_circle(n))
    normal = side[:, None] * circle[:, :1] + up[:, None] * circle[:, 1:]
    loops = points[:, None] + radius * normal
    for j in range(1, len(loops)):
        for i in range(n):
            ids = ((j - 1, i - 1), (j - 1, i), (j, i), (j, i - 1))
            m.face(colour, [loops[k] for k in ids], shine, [normal[k] for k in ids])
    m.face(colour, loops[0][::-1], shine)
    m.face(colour, loops[-1], shine)


# Station boundaries double as panel edges. The glass is cut directly out
# of this surface, so its rubber seals fit even at the corners of the nose.
_SECTIONS = (
    # height, half beam, stern, nose, finish up to this section
    (-0.76, 0.52, -0.92, 1.67, _NAVY),
    (-0.73, 0.67, -1.11, 1.93, _NAVY),
    (-0.66, 0.80, -1.33, 2.20, _NAVY),
    (-0.56, 0.89, -1.51, 2.41, _BLUE),
    (-0.47, 0.93, -1.65, 2.52, _RED),
    (-0.41, 0.95, -1.73, 2.57, _GOLD),
    (-0.39, 0.955, -1.76, 2.58, _WHITE),
    (-0.135, 0.988, -2.02, 2.635, _BLUE),
    (-0.095, 0.99, -2.055, 2.63, _WHITE),
    (-0.047, 0.99, -2.09, 2.62, INK),
    (0.085, 0.986, -2.18, 2.57, _GLASS),
    (0.230, 0.976, -2.24, 2.475, _GLASS),
    (0.380, 0.961, -2.255, 2.35, _GLASS),
    (0.500, 0.940, -2.213, 2.204, _GLASS),
    (0.602, 0.910, -2.130, 2.04, _GLASS),
    (0.642, 0.888, -2.055, 1.96, INK),
    (0.716, 0.82, -1.90, 1.774, _WHITE),
    (0.783, 0.70, -1.72, 1.52, _WHITE),
    (0.814, 0.51, -1.51, 1.26, _WHITE),
)
_STEPS = 3


@lru_cache(maxsize=1)
def _skin():
    """Round the waterlines through the door posts and screen mullions."""
    rings = []
    for z, w, aft, nose, _ in _SECTIONS:
        side = [
            (0, aft, z),
            (0.45 * w, 0.912 * aft, z),
            (0.82 * w, 0.688 * aft, z),
            (0.972 * w, 0.396 * aft, z),
            (w, -0.09, z),
            (w, 0.38, z),
            (0.985 * w, 0.46 * nose, z),
            (0.914 * w, 0.655 * nose, z),
            (0.762 * w, 0.838 * nose, z),
            (0.456 * w, 0.962 * nose, z),
            (0, nose, z),
        ]
        rings.append(side + [(-x, y, z) for x, y, z in side[-2:0:-1]])
    # Periodic Catmull-Rom. Preserve the endpoints to locate the trim.
    b = np.asarray(rings)
    a, c, d = (np.roll(b, shift, axis=1) for shift in (1, -1, -2))
    points = np.stack(
        [
            b
            + 0.5
            * t
            * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))
            for t in np.arange(_STEPS) / _STEPS
        ],
        axis=2,
    ).reshape(len(rings), -1, 3)
    across = np.roll(points, -1, axis=1) - np.roll(points, 1, axis=1)
    normals = np.cross(across, np.gradient(points, points[:, 0, 2], axis=0))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    return points, normals


def _panels(m, glass):
    points, normals = _skin()
    count = points.shape[1]
    for j, (_, _, _, _, finish) in enumerate(_SECTIONS):
        if j == 0:
            continue
        for i in range(count):
            panel = min(i, count - 1 - i) // _STEPS
            if glass != (finish == _GLASS and panel >= 5):
                continue
            colour = finish
            if j >= 7 and panel < 3:
                colour = _WHITE
            elif finish == _GLASS and j == 14:
                colour = 0x123B57
            k = (i + 1) % count
            ids = ((j - 1, i), (j - 1, k), (j, k), (j, i))
            polish = 0.95 if finish == _GLASS else 0.47
            if glass:
                polish = 0.68 if j == 14 else 0.245
            m.face(colour, [points[p] for p in ids], polish, [normals[p] for p in ids])


@lru_cache(maxsize=1)
def glazing():
    """The near side of the wraparound canopy gets a sky reflection after the crew draw."""
    m = _Mesh()
    _panels(m, glass=True)
    return m.finish()


def _cabin(m):
    _panels(m, glass=False)
    rings, normals = _skin()
    # Triangle fans from the interior keep the slightly convex door skins
    # from producing slivers along the roof and belly.
    for j, colour, sign in ((0, _NAVY, -1), (15, INK, -1), (-1, _WHITE, 1)):
        loop = rings[j, ::sign]
        centre = (0, 0, loop[0, 2])
        for k, p in enumerate(loop):
            m.face(colour, (centre, loop[k - 1], p))
    # Slim central windscreen bar, rubber-lined pillars and door shuts.
    _pipe(m, rings[8:16, 10 * _STEPS], 0.023, INK, (1, 0, 0))
    for s in (-1, 1):
        for col, radius, trim in (
            (3, 0.035, _WHITE),
            (5, 0.046, _WHITE),
            (7, 0.03, INK),
        ):
            i = s * col * _STEPS
            _pipe(m, rings[8:16, i], radius, trim, (0, 1, 0))
            # Door joints continue below the windows, curling into the sill.
            _pipe(m, rings[3:9, i], 0.008, _NAVY, (0, 1, 0), n=5, shine=0.1)
            if col != 7:
                _pipe(m, rings[9:16, i + s], 0.012, INK, (0, 1, 0), n=5)
        for j in (9, 14):
            brow = rings[j, 3 * _STEPS : 10 * _STEPS + 1] * (s, 1, 1)
            _pipe(m, brow, 0.014, INK, (0, 0, 1), n=5)
        # Narrow quarter-light with a sliding vent in the rear door.
        _pipe(m, rings[9:15, s * 4 * _STEPS], 0.016, INK, (0, 1, 0), n=6)
        for y in (0.23, 0.53):
            m.box((s * 0.975, y, -0.215), (0.042, 0.163, 0.058), _NAVY)
            m.box((s * 1.001, y, -0.207), (0.028, 0.125, 0.023), METAL)
        for j in (6, 8):
            a = rings[j, s * 7 * _STEPS]
            m.rod(a - (0, 0, 0.038), a + (0, 0, 0.038), 0.021, METAL, caps=True)
        _ident(
            m,
            lambda u, v, s=s: (
                s * (0.964 + 0.024 * v),
                1.025 - s * 0.243 * u,
                -0.361 + 0.193 * v,
            ),
            (s, 0, 0),
        )
        # Recessed filler cap on the fairing behind the window.
        centre = rings[11, s * (3 * _STEPS - 1)]
        normal = normals[11, s * (3 * _STEPS - 1)]
        for r, h, colour in (
            (0.089, 0.012, _NAVY),
            (0.074, 0.017, METAL),
            (0.046, 0.021, _RED),
        ):
            m.rod(
                centre - 0.02 * normal, centre + h * normal, r, colour, n=16, caps=True
            )
        m.rod(
            centre + 0.018 * normal - (0, 0, 0.032),
            centre + 0.018 * normal + (0, 0, 0.032),
            0.011,
            INK,
            caps=True,
        )
        # Paired wipers follow the curve of the screen.
        blade = (
            0.62 * rings[9, 24:30] + 0.38 * rings[10, 24:30] + 0.017 * normals[9, 24:30]
        )
        blade *= (s, 1, 1)
        base = (s * 0.15, 2.635, -0.113)
        m.rod(
            (base[0], 2.58, base[2]), (base[0], 2.657, base[2]), 0.031, INK, caps=True
        )
        m.rod(base, blade[3], 0.012, INK)
        _pipe(m, blade, 0.012, _BLACK, (0, 0, 1), n=5)
        _lamp(m, s)
    _ident(m, lambda u, v: (-0.33 * u, 0.76 - 0.66 * v, -0.766), (0, 0, -1))


def _lamp(m, s):
    x = s * 0.133
    for y, r, colour in (
        (2.64, 0.096, _NAVY),
        (2.65, 0.076, METAL),
        (2.655, 0.062, INK),
    ):
        m.rod((x, 2.53, -0.259), (x, y, -0.259), r, colour, caps=True, n=14)
    m.ball((x, 2.653, -0.259), (0.054, 0.021, 0.054), 0xFFEABE, 0.98, n=12, m=6)


def _crew_helmet(m, x, pilot):
    """Open-face flight helmet with a smoked shield and an outboard intercom boom."""
    head = _Mesh()
    skin = 0xD99061 if pilot else 0xBA734F
    accent = _GOLD if pilot else _RED
    head.ball((0, 0.026, -0.029), (0.093, 0.104, 0.12), skin, 0.08, 10, 6)
    head.ball((0, 0.126, -0.053), (0.021, 0.023, 0.022), skin, 0.08, 6, 4)
    head.rod((-0.026, 0.114, -0.087), (0.026, 0.114, -0.087), 0.005, 0x723F36, n=5)

    # The lower rim sweeps up from the nape to the brow. Recess the visor
    # under this lip and roll its lower edge back into the cheek pads.
    arc = _circle(12)
    shell = []
    for z, w, depth, lift in (
        (-0.112, 0.113, 0.129, 0.156),
        (-0.096, 0.125, 0.144, 0.15),
        (0.051, 0.128, 0.152, 0.03),
        (0.114, 0.101, 0.119, 0),
        (0.15, 0.054, 0.063, 0),
    ):
        shell.append([(c * w, s * depth - 0.005, z + lift * max(0, s)) for c, s in arc])
    around = np.roll(shell, -1, axis=1) - np.roll(shell, 1, axis=1)
    normals = np.cross(around, np.gradient(shell, axis=0))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    head.face(_BLACK, shell[0][::-1])
    head.face(_WHITE, shell[-1])
    for j, (a, b) in enumerate(pairwise(shell)):
        na, nb = normals[j], normals[j + 1]
        for i in range(len(a)):
            head.face(
                _WHITE if j else INK,
                (a[i - 1], a[i], b[i], b[i - 1]),
                0.38,
                (na[i - 1], na[i], nb[i], nb[i - 1]),
            )
    previous = None
    for z, r, colour in (
        (-0.056, 0.86, INK),
        (-0.045, 1, _BLACK),
        (0.022, 1.06, 0x102335),
        (0.046, 1, 0x315975),
        (0.066, 0.81, INK),
    ):
        rim = [
            (0.133 * c, 0.03 + 0.133 * r * s, z * (1 - 0.4 * c * c))
            for c, s in _circle(16)[:9]
        ]
        if previous:
            for i in range(1, len(rim)):
                head.face(
                    colour, (previous[i - 1], previous[i], rim[i], rim[i - 1]), 0.93
                )
        previous = rim
    for s in (-1, 1):
        head.rod(
            (0.094 * s, 0, -0.018), (0.143 * s, 0, -0.018), 0.069, INK, n=10, caps=True
        )
        head.rod(
            (0.14 * s, 0, -0.018), (0.15 * s, 0, -0.018), 0.05, _NAVY, n=8, caps=True
        )
        head.box((0.15 * s, 0, -0.018), (0.006, 0.055, 0.014), accent)
    side = -1 if pilot else 1
    mic = (
        (0.14 * side, 0.03, -0.05),
        (0.12 * side, 0.113, -0.092),
        (0.039 * side, 0.145, -0.09),
    )
    for a, b in pairwise(mic):
        head.rod(a, b, 0.008, _BLACK, n=5)
    head.ball(mic[-1], (0.031, 0.019, 0.021), INK, 0.08, 7, 4)

    # The operator looks down towards the viewfinder while the pilot scans ahead.
    pitch, yaw = (-0.05, -0.12) if pilot else (-0.38, 0.09)
    c, s = np.cos(pitch), np.sin(pitch)
    u, v = np.cos(yaw), np.sin(yaw)
    turn = np.array(((u, -v * c, v * s), (v, u * c, -u * s), (0, s, c)))
    data = head.finish().copy()
    data[:, :3] = data[:, :3] @ turn.T + (x, 1.038 if pilot else 1.092, 0.306)
    data[:, 3:6] = data[:, 3:6] @ turn.T
    m.vertices.extend(data)


def _flight_deck(m):
    """Pilot at right on cyclic and collective, operator at left on the camera controls."""
    m.box((0, 0.27, 0), (1.69, 0.08, 1.28), _NAVY)
    m.box((0, 0.938, -0.517), (1.36, 1.474, 0.162), _BLACK)
    m.box((0, 1.713, -0.343), (0.74, 0.176, 0.212), _NAVY)
    m.box((-0.156, 0.94, -0.392), (0.09, 0.215, 0.128), INK)
    m.box((0, 1.86, -0.14), (1.26, 0.34, 0.36), INK)
    m.box((0, 1.82, 0.043), (1.31, 0.37, 0.027), 0x303D50)
    m.rod((0, 1.89, 0.042), (0, 1.89, 0.094), 0.054, _BLACK, n=8, caps=True)
    for s in (-1, 1):
        pilot = s < 0
        x = s * 0.41
        m.box((x, 0.721, -0.127), (0.52, 0.145, 0.783), INK)
        m.box((x, 0.73, 0.319), (0.28, 0.142, 0.185), 0x344257)
        m.box((x, 0.769, 0.319), (0.263, 0.112, 0.164), _BLACK)
        m.ball((x, 0.969, -0.112), (0.234, 0.158, 0.322), _BLUE, 0.1, 10, 6)
        m.rod((x, 0.996, 0.108), (x, 1.014, 0.175), 0.096, _NAVY, n=8, caps=True)
        m.rod(
            (x, 1.012, 0.162),
            (x, 1.038, 0.242),
            0.07,
            0xD99061 if pilot else 0xBA734F,
            n=8,
        )
        _crew_helmet(m, x, pilot)
        for d in (-1, 1):
            # Webbing follows the shoulder and meets a metal adjuster on the chest.
            strap = []
            for offset, y, z, dy, dz in (
                (0.127, 0.762, 0.178, 0, 0.008),
                (0.127, 0.997, 0.166, 0.002, 0.008),
                (0.115, 1.075, 0.13, 0.006, 0.006),
                (0.101, 1.105, 0.061, 0.008, 0.002),
                (0.069, 1.124, -0.108, 0.008, 0),
            ):
                mid = x + d * offset
                strap.append(
                    [
                        (mid + u * 0.024, y + v * dy, z + v * dz)
                        for u, v in ((-1, -1), (-1, 1), (1, 1), (1, -1))
                    ]
                )
            for a, b in pairwise(strap):
                for i in range(4):
                    m.face(_GOLD, (a[i - 1], a[i], b[i], b[i - 1]), 0.09)
            m.box((x + d * 0.101, 1.104, 0.062), (0.067, 0.052, 0.038), METAL)
            shoulder = (x + d * 0.174, 0.987, 0.073)
            elbow = (x + d * 0.249, 1.143, -0.135)
            if pilot:
                grip = (x - 0.043, 1.44, 0.029) if d < 0 else (x + 0.254, 1.423, -0.093)
                base = (x, 1.434, -0.47) if d < 0 else (x + 0.254, 0.95, -0.342)
                m.rod(base, grip, 0.024, INK)
            else:
                grip = (x + d * 0.159, 1.453, 0.007)
            m.ball(shoulder, (0.085, 0.084, 0.081), _BLUE, 0.1, 8, 4)
            m.rod(shoulder, elbow, 0.073, _BLUE, shine=0.1)
            m.rod(
                0.69 * np.array(shoulder) + 0.31 * np.array(elbow),
                0.56 * np.array(shoulder) + 0.44 * np.array(elbow),
                0.075,
                _WHITE,
            )
            m.ball(elbow, (0.073, 0.073, 0.073), _BLUE, 0.1, 7, 4)
            m.rod(elbow, grip, 0.056, _BLUE, shine=0.1)
            m.rod(grip, (grip[0], grip[1], grip[2] + 0.074), 0.023, INK, caps=True)
            m.ball(grip, (0.046, 0.054, 0.058), 0x303A4A, 0.13, 7, 4)
            m.ball(
                (grip[0] - d * 0.033, grip[1], grip[2] + 0.027),
                (0.022, 0.046, 0.019),
                INK,
                n=6,
                m=3,
            )
    # Hooded CRT on a pedestal with a grip either side and a red tally light.
    m.box((0.41, 1.576, -0.127), (0.38, 0.306, 0.158), _NAVY)
    m.box((0.41, 1.537, 0.046), (0.246, 0.158, 0.197), INK)
    m.box((0.41, 1.457, 0.056), (0.207, 0.013, 0.132), 0x6B9998)
    m.box((0.41, 1.492, 0.146), (0.26, 0.24, 0.018), _BLACK)
    m.box((0.41, 1.535, 0.16), (0.044, 0.034, 0.014), _RED)
    for x in (0.251, 0.569):
        m.rod((x, 1.453, -0.071), (x, 1.453, 0.006), 0.023, INK)


def _duct(m, sections, *, yaw=0, rake=0, power=1):
    """Rounded sections, nose to tail. Fold the ends back in to form a hollow lip."""
    c, s = np.array(_circle(16)).T
    c, s = np.sign(c) * abs(c) ** power, np.sign(s) * abs(s) ** power
    rings = []
    for y, x, z, w, h, _ in sections:
        rings.append(
            np.stack((x + w * c, y + yaw * w * c + rake * h * s, z + h * s), axis=1)
        )
    around = np.roll(rings, -1, axis=1) - np.roll(rings, 1, axis=1)
    normals = np.cross(around, np.gradient(rings, axis=0))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    m.face(_BLACK, rings[0][::-1], 0.04)
    m.face(_BLACK, rings[-1], 0.04)
    for j, (a, b) in enumerate(pairwise(rings)):
        na, nb = normals[j : j + 2]
        for i in range(len(a)):
            m.face(
                sections[j + 1][-1],
                (a[i - 1], a[i], b[i], b[i - 1]),
                0.45,
                (na[i - 1], na[i], nb[i], nb[i - 1]),
            )


def _turbine(m):
    """Rolled gearbox fairing, twin ram intakes and heat-stained turbine outlet."""
    # Y, X, height, half width, half height, finish
    _duct(
        m,
        (
            (0.93, 0, 0.77, 0.17, 0.035, _BLUE),
            (0.75, 0, 0.78, 0.27, 0.124, _BLUE),
            (0.29, 0, 0.88, 0.35, 0.28, _BLUE),
            (0.08, 0, 0.90, 0.43, 0.33, _BLUE),
            (-0.30, 0, 0.92, 0.57, 0.34, _BLUE),
            (-0.61, 0, 0.92, 0.604, 0.332, _BLUE),
            (-1.15, 0, 0.92, 0.604, 0.294, _BLUE),
            (-1.54, 0, 0.88, 0.525, 0.263, _BLUE),
            (-1.83, 0, 0.79, 0.37, 0.213, _BLUE),
            (-1.97, 0, 0.74, 0.19, 0.13, _NAVY),
        ),
        power=0.72,
    )
    for s in (-1, 1):
        _duct(
            m,
            (
                (0.225, s * 0.53, 0.966, 0.13, 0.093, _BLACK),
                (0.352, s * 0.53, 0.966, 0.13, 0.093, INK),
                (0.383, s * 0.53, 0.966, 0.149, 0.109, METAL),
                (0.36, s * 0.53, 0.966, 0.175, 0.14, _WHITE),
                (0.15, s * 0.53, 0.958, 0.19, 0.16, _WHITE),
                (-0.19, s * 0.49, 0.932, 0.183, 0.145, _WHITE),
                (-0.55, s * 0.45, 0.90, 0.11, 0.083, _WHITE),
            ),
            yaw=-s * 0.62,
            power=0.68,
        )
        # Recessed vanes follow the outward cant of each intake mouth.
        for i in range(-2, 3):
            x, y = s * (0.53 + 0.047 * i), 0.316 - 0.029 * i
            m.rod((x, y, 0.865), (x, y, 1.068), 0.009, 0x697583, n=4)
        m.box((s * 0.585, -0.875, 0.953), (0.048, 0.51, 0.178), _NAVY)
        m.box((s * 0.61, -0.875, 0.953), (0.007, 0.484, 0.15), _BLACK)
        for i in range(7):
            y = -0.668 - 0.062 * i
            m.rod(
                (s * 0.614, y, 1.03), (s * 0.614, y - 0.04, 0.875), 0.013, 0x506386, n=5
            )
        for y in (-0.58, -1.16):
            m.box((s * 0.589, y, 0.841), (0.038, 0.059, 0.082), METAL)
    _duct(
        m,
        (
            (-1.355, 0, 0.949, 0.285, 0.24, INK),
            (-1.689, 0, 1.002, 0.272, 0.233, 0x465267),
            (-1.715, 0, 1.006, 0.268, 0.225, METAL),
            (-1.74, 0, 1.01, 0.246, 0.205, INK),
            (-1.898, 0, 1.05, 0.231, 0.195, METAL),
            (-2.055, 0, 1.103, 0.22, 0.187, 0x8E837D),
            (-2.09, 0, 1.115, 0.22, 0.187, METAL),
            (-2.09, 0, 1.115, 0.198, 0.165, METAL),
            (-1.967, 0, 1.075, 0.202, 0.168, INK),
        ),
        rake=0.32,
    )
    # The hydraulic jacks carry the fixed lower race of the swashplate.
    for z, top, radius, colour in (
        (1.12, 1.26, 0.255, _NAVY),
        (1.26, 1.29, 0.234, METAL),
        (1.29, 1.336, 0.18, INK),
        (1.336, 1.69, 0.083, METAL),
        (1.39, 1.43, 0.215, INK),
    ):
        m.rod((0, 0, z), (0, 0, top), radius, colour, n=12, caps=True)
    for c, s in _circle(3):
        joint = (0.24 * c, 0.24 * s, 1.299)
        m.rod((0.313 * c, 0.313 * s, 1.058), joint, 0.038, 0x536275, caps=True)
        m.rod(joint, (0.185 * c, 0.185 * s, 1.42), 0.022, METAL)


def _tail_boom(y):
    """Height and skin radius of the tapered tube aft of its root fairing."""
    return 0.63 - 0.077 * (y + 6.82), 0.129 + 0.04 * (y + 6.82)


def _registration(m, side):
    """VH-DTV. Wrap the white strokes over the rising, tapered boom."""

    def point(u, v):
        y = -4.05 - side * (u - 2.58 + 0.1 * v) * 0.247
        z, r = _tail_boom(y)
        h = (v - 0.5) * 0.216
        x = side * (r * r - h * h) ** 0.5
        normal = np.array((x, 0.077 * h - 0.04 * r, h))
        return (x + side * 0.005, y, z + h), normal / np.linalg.norm(normal)

    def bar(x, width, lo=0, hi=1, shift=0):
        # Follow the arc in short strips so tall strokes don't cut the skin.
        rows = np.linspace(lo, hi, 1 + int(np.ceil((hi - lo) * 5)))
        for a, b in pairwise(rows):
            start, end = (x + shift * (v - lo) / (hi - lo) for v in (a, b))
            quad = (
                point(start, a),
                point(start + width, a),
                point(end + width, b),
                point(end, b),
            )
            points, normals = zip(*quad)
            m.face(_WHITE, points, 0.13, normals)

    for x in (0, 4.32):
        bar(x + 0.28, 0.20, shift=-0.28)
        bar(x + 0.42, 0.20, shift=0.28)
    bar(1.04, 0.19)
    bar(1.59, 0.19)
    bar(1.23, 0.36, 0.41, 0.59)
    bar(1.93, 0.43, 0.41, 0.59)
    bar(2.52, 0.19)
    bar(2.71, 0.35, 0, 0.18)
    bar(2.71, 0.35, 0.82, 1)
    bar(3.06, 0.19, 0.18, 0.82)
    bar(2.87, 0.19, 0, 0.18, 0.19)
    bar(3.06, 0.19, 0.82, 1, -0.19)
    bar(3.39, 0.77, 0.81, 1)
    bar(3.68, 0.19, 0, 0.81)


def _tail_foil(m, sections, side=0, x=0):
    """Tapered fins and tailplanes, with a rolled leading edge and a sharp trailing edge."""
    profile = (
        (0, 0),
        (0.15, 1),
        (0.81, 1),
        (0.957, 0.73),
        (1, 0),
        (0.957, -0.73),
        (0.81, -1),
        (0.15, -1),
    )
    rings = []
    for span, aft, nose, width, colour in sections:
        ring = []
        for u, v in profile:
            y = aft + u * (nose - aft)
            if side:
                ring.append((side * span, y, 0.51 + 0.067 * span + width * v))
            else:
                ring.append((x + width * v, y, span))
        rings.append(ring)
    # The mirrored plane and the upright fins have opposite windings.
    step = -side if side else 1
    m.face(sections[0][-1], rings[0][::-step])
    for (_, _, _, _, colour), (a, b) in zip(sections[1:], pairwise(rings)):
        for i in range(len(a)):
            m.face(colour, (a[i - 1], a[i], b[i], b[i - 1])[::step], 0.43)
    m.face(colour, rings[-1][::step])


def _tail(m):
    """Swept empennage, faired torque tube, reduction box and tail skid."""
    sections = (
        (-1.62, 0.22, 0.483, _WHITE),
        (-2.03, 0.252, 0.369, _WHITE),
        (-2.38, *_tail_boom(-2.38), _WHITE),
        (-2.47, *_tail_boom(-2.47), _NAVY),
        (-2.56, *_tail_boom(-2.56), _WHITE),
        (-2.91, *_tail_boom(-2.91), _GOLD),
        (-3.23, *_tail_boom(-3.23), _RED),
        (-6.82, *_tail_boom(-6.82), _BLUE),
    )
    rings = [[(r * c, y, z + r * s) for c, s in _circle(24)] for y, z, r, _ in sections]
    around = np.roll(rings, -1, axis=1) - np.roll(rings, 1, axis=1)
    normals = np.cross(around, np.gradient(rings, axis=0))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    for j, (a, b) in enumerate(pairwise(rings), 1):
        na, nb = normals[j - 1], normals[j]
        for i in range(len(a)):
            m.face(
                sections[j][-1],
                (a[i - 1], a[i], b[i], b[i - 1]),
                0.48,
                (na[i - 1], na[i], nb[i], nb[i - 1]),
            )

    # White drive cover follows the top of the tube to the gearbox.
    start, end = (0, -1.82, 0.577), (0, -6.82, 0.762)
    m.rod(start, end, 0.058, _WHITE, n=10)
    for y in (-2.43, -3.25, -4.68, -5.8, -6.51):
        z = 0.762 - 0.037 * (y + 6.82)
        m.rod((0, y, z), (0, y - 0.035, z + 0.0013), 0.064, METAL, n=10, caps=True)

    _tail_foil(
        m,
        (
            (-0.36, -6.91, -6.52, 0.033, _RED),
            (-0.25, -6.93, -6.47, 0.037, _RED),
            (0.37, -7.02, -6.03, 0.065, _WHITE),
            (0.56, -7.05, -5.96, 0.066, _BLUE),
            (0.85, -7.14, -6.2, 0.057, _BLUE),
            (1.57, -7.38, -6.60, 0.057, _BLUE),
            (1.69, -7.42, -6.67, 0.052, _GOLD),
            (1.89, -7.48, -6.79, 0.046, _RED),
            (1.94, -7.48, -6.87, 0.042, _WHITE),
        ),
    )
    m.rod((0, -7.22, 1.92), (0, -7.22, 1.97), 0.076, _NAVY, n=10, caps=True)
    m.ball((0, -7.22, 1.969), (0.066, 0.066, 0.061), 0xFF2415, n=10, m=5)
    for s in (-1, 1):
        _registration(m, s)
        _ident(
            m,
            lambda u, v, s=s: (
                0.061 * s,
                -6.77 - s * 0.22 * u - 0.13 * v,
                1.057 + 0.287 * v,
            ),
            (s, 0, 0),
        )
        _tail_foil(
            m,
            (
                (0, -5.34, -4.77, 0.058, _WHITE),
                (1.17, -5.48, -5.07, 0.032, _WHITE),
                (1.5, -5.52, -5.16, 0.026, _GOLD),
            ),
            side=s,
        )
        _tail_foil(
            m,
            (
                (0.47, -5.53, -5.26, 0.02, _RED),
                (0.60, -5.53, -5.15, 0.026, _RED),
                (0.78, -5.58, -5.37, 0.014, _RED),
            ),
            x=1.5 * s,
        )
        m.ball((1.5 * s, -5.20, 0.615), (0.054, 0.122, 0.054), _NAVY, n=8, m=4)
        m.ball(
            (1.5 * s, -5.11, 0.615),
            (0.047, 0.073, 0.046),
            0x00FD93 if s < 0 else 0xFF1510,
            0.95,
            n=8,
            m=4,
        )

    # Swept radio blade sits beneath the root, clear of the transmission.
    _tail_foil(
        m,
        (
            (-0.275, -2.928, -2.817, 0.014, _NAVY),
            (-0.224, -2.907, -2.769, 0.017, _NAVY),
            (0.072, -2.78, -2.514, 0.023, _WHITE),
        ),
    )
    hub = TAIL_HUB
    m.ball((0, *hub[1:]), (0.18, 0.249, 0.194), _BLUE, n=12, m=6)
    m.rod((-0.187, *hub[1:]), (0.235, *hub[1:]), 0.131, _NAVY, n=12, caps=True)
    m.rod((0.225, *hub[1:]), (0.263, *hub[1:]), 0.108, METAL, n=12, caps=True)
    m.rod((0.253, *hub[1:]), hub, 0.065, INK, n=10)
    foot = (0, -7.58, -0.54)
    m.rod((0, -6.78, -0.27), foot, 0.023, _NAVY)
    m.rod((0, -6.07, 0.53), foot, 0.023, _NAVY)
    m.rod((0, -7.49, -0.536), (0, -7.69, -0.562), 0.029, METAL, caps=True)


def _skids(m):
    """Continuous bent tubes, split saddles, wear shoes and boarding steps."""
    for s in (-1, 1):
        x = s * 1.081
        for y in (-0.775, 1.19):
            arch = [
                (s * 0.37, y, -0.647),
                (s * 0.673, y, -0.79),
                (s * 0.807, y, -0.89),
                (s * 0.889, y, -0.997),
                (s * 0.946, y, -1.10),
                (x, y, -1.422),
            ]
            _pipe(m, arch, 0.058, _WHITE, (0, 1, 0), n=10)
            m.rod(
                (x, y - 0.112, -1.416),
                (x, y + 0.112, -1.416),
                0.084,
                _NAVY,
                n=10,
                caps=True,
            )
            for d in (-1, 1):
                a = y + d * 0.079
                m.rod(
                    (x, a - 0.013, -1.416), (x, a + 0.013, -1.416), 0.087, METAL, n=10
                )
            m.box((x, y, -1.5), (0.097, 0.325, 0.024), _BLACK)
            m.box((s * 1.02, y, -1.087), (0.174, 0.064, 0.067), _NAVY)
        path = (
            (-1.72, -1.389),
            (-1.53, -1.428),
            (1.58, -1.428),
            (1.716, -1.413),
            (1.847, -1.37),
            (1.973, -1.294),
            (2.101, -1.169),
        )
        _pipe(m, [(x, y, z) for y, z in path], 0.061, _NAVY, (1, 0, 0), n=10)
        m.rod((x, 2.067, -1.202), (x, 2.155, -1.116), 0.067, _GOLD, n=12, caps=True)
        m.rod((x, -1.735, -1.386), (x, -1.676, -1.398), 0.066, METAL, n=12, caps=True)
        m.box((s * 1.031, 0.2075, -1.056), (0.18, 2.11, 0.044), INK)
        m.box((s * 1.12, 0.2075, -1.056), (0.01, 2.112, 0.032), _GOLD)
        for i in range(12):
            m.box(
                (s * 1.033, -0.701 + 0.164 * i, -1.032), (0.128, 0.026, 0.006), 0x465161
            )


@lru_cache(maxsize=1)
def fuselage():
    m = _Mesh()
    _cabin(m)
    _flight_deck(m)
    _turbine(m)
    _tail(m)
    _skids(m)
    # Rubber isolation blocks between the nose plate and stabilised gimbal.
    x, y, z = CAMERA_PIVOT
    m.rod((x, y, -0.49), (x, y, z + 0.39), 0.173, _NAVY, n=16, caps=True)
    for c, s in _circle(6):
        u, v = x + 0.13 * c, y + 0.13 * s
        m.rod((u, v, z + 0.35), (u, v, z + 0.391), 0.031, INK)
    m.rod((x, y, z + 0.35), (x, y, z + 0.39), 0.094, METAL, n=12)
    m.rod((x, y, z + 0.317), (x, y, z + 0.36), 0.157, _WHITE, n=16, caps=True)
    return m.finish()


@lru_cache(maxsize=1)
def yoke():
    """The outer pan stage, with a trunnion bearing on either side of the sphere."""
    m = _Mesh()
    m.rod((0, 0, 0.281), (0, 0, 0.342), 0.129, INK, n=16, caps=True)
    for s in (-1, 1):
        path = (
            (0.054, 0.31),
            (0.213, 0.288),
            (0.294, 0.235),
            (0.323, 0.148),
            (0.323, 0),
        )
        _pipe(m, [(s * x, 0, z) for x, z in path], 0.037, _NAVY, (0, 1, 0))
        for a, b, r, colour in (
            (0.25, 0.326, 0.102, INK),
            (0.314, 0.358, 0.112, _WHITE),
            (0.358, 0.366, 0.084, _BLUE),
            (0.366, 0.37, 0.048, METAL),
        ):
            m.rod((s * a, 0, 0), (s * b, 0, 0), r, colour, n=14, caps=True)
    return m.finish()


@lru_cache(maxsize=1)
def camera():
    """Gimballed broadcast camera with a recessed multi-coated zoom lens."""
    m = _Mesh()
    # Turn the case, aperture, hood and glass around the optical axis. At
    # the lip the radius decreases and the profile returns into the barrel.
    profile = (
        (-0.28, 0.073, _NAVY),
        (-0.253, 0.132, _WHITE),
        (-0.191, 0.207, _WHITE),
        (-0.12, 0.257, _WHITE),
        (-0.045, 0.281, _WHITE),
        (-0.028, 0.283, _NAVY),
        (0.056, 0.28, _WHITE),
        (0.122, 0.257, _WHITE),
        (0.197, 0.205, _WHITE),
        (0.215, 0.196, METAL),
        (0.234, 0.196, INK),
        (0.252, 0.197, _RED),
        (0.287, 0.197, _NAVY),
        (0.311, 0.204, INK),
        (0.311, 0.17, 0x3E4856),
        (0.28, 0.159, _BLACK),
        (0.28, 0.142, METAL),
        (0.265, 0.14, _BLACK),
        (0.275, 0.118, 0x225B74),
        (0.281, 0.09, 0x112845),
        (0.285, 0.06, 0x081225),
    )
    x, z = np.asarray(_circle(24)).T

    def section(y, r):
        return np.column_stack((r * x, np.full(len(x), y), r * z))

    def normal(dy, dr):
        return section(-dr, dy) / np.hypot(dy, dr)

    # Smooth only the round housing, leaving the lip and retaining rings sharp.
    shell = [
        normal(*slope) for slope in np.gradient(np.array(profile[:9])[:, :2], axis=0)
    ]
    for j, ((a, r, _), (b, t, colour)) in enumerate(pairwise(profile)):
        first, last = section(a, r), section(b, t)
        if j < len(shell) - 1:
            front, back = shell[j], shell[j + 1]
        else:
            front = back = normal(b - a, t - r)
        for i in range(len(x)):
            m.face(
                colour,
                (first[i - 1], first[i], last[i], last[i - 1]),
                0.9 if t < 0.15 else 0.5,
                (front[i - 1], front[i], back[i], back[i - 1]),
            )
    m.face(_BLACK, last[::-1])
    m.rod((0, -0.291, 0), (0, -0.265, 0), 0.086, INK, caps=True, n=12)
    for c, s in _circle(8):
        x, z = 0.186 * c, 0.186 * s
        m.rod((x, 0.31, z), (x, 0.313, z), 0.009, METAL, caps=True)
    for x, z, r, colour in (
        (0.043, 0.059, 0.031, 0x8CD6E6),
        (-0.049, -0.075, 0.014, 0x497ABD),
    ):
        m.ball((x, 0.285, z), (r, 0.006, r * 0.64), colour, n=8, m=4)
    return m.finish()


def _blade(m, point, sections):
    """Closed, pitched blades. Each station gives radius, chord, rise and paint."""
    previous = None
    for r, w, h, colour in sections:
        rim = [
            point(r, w * y, h + w * z)
            for y, z in ((-0.5, -0.08), (0.29, -0.03), (0.5, 0.06), (0.29, 0.13))
        ]
        if previous is None:
            m.face(colour, rim[::-1])
        else:
            for i in range(4):
                m.face(colour, (previous[i - 1], previous[i], rim[i], rim[i - 1]), 0.13)
        previous = rim
    m.face(colour, rim)


@lru_cache(maxsize=1)
def main_rotor():
    """Three coned blades with feathering grips and links to the rotating swashplate."""
    m = _Mesh()
    m.rod((0, 0, -0.26), (0, 0, -0.216), 0.214, METAL, n=12, caps=True)
    m.rod((0, 0, -0.115), (0, 0, 0.102), 0.166, _NAVY, n=12, caps=True)
    m.rod((0, 0, -0.066), (0, 0, 0.076), 0.225, 0x506073, n=12, caps=True)
    m.ball((0, 0, 0.102), (0.21, 0.21, 0.062), _WHITE, n=12, m=6)
    for c, s in _circle(3):

        def point(r, y=0, z=0, c=c, s=s):
            sweep = 0.42 * max(0, r - 5.09)
            return r * c - (y - sweep) * s, r * s + (y - sweep) * c, z

        m.rod(point(0.17), point(0.44), 0.071, METAL, n=8)
        m.rod(
            point(0.295, 0, -0.084), point(0.295, 0, 0.084), 0.091, INK, n=8, caps=True
        )
        m.rod(point(0.295, 0, 0.083), point(0.295, 0, 0.11), 0.046, METAL, caps=True)
        m.rod(point(0.394), point(0.565), 0.086, _NAVY, n=8, caps=True)
        m.rod(point(0.51), point(0.672), 0.066, METAL, n=8, caps=True)
        horn = point(0.438, -0.156, -0.039)
        m.rod(point(0.438), horn, 0.038, INK, caps=True)
        m.rod(point(0.164, -0.098, -0.238), horn, 0.022, METAL)
        _blade(
            m,
            point,
            (
                (0.602, 0.137, 0, INK),
                (0.856, 0.32, 0.015, _WHITE),
                (0.904, 0.32, 0.017, _RED),
                (4.83, 0.30, 0.176, _BLACK),
                (4.96, 0.30, 0.181, _GOLD),
                (5.09, 0.30, 0.186, _BLACK),
                (5.43, 0.23, 0.20, _GOLD),
            ),
        )
    return m.finish()


@lru_cache(maxsize=1)
def tail_rotor():
    """Two striped anti-torque blades rotating about local X."""
    m = _Mesh()
    m.rod((-0.041, 0, 0), (0.071, 0, 0), 0.092, INK, n=12, caps=True)
    m.rod((0.069, 0, 0), (0.098, 0, 0), 0.081, METAL, n=12, caps=True)
    m.rod((0.098, 0, 0), (0.122, 0, 0), 0.044, _NAVY, caps=True)
    for s in (-1, 1):
        m.rod((0, 0, 0), (0, s * 0.18, 0), 0.041, METAL, n=8)
        m.rod(
            (-0.032, s * 0.137, 0), (0.042, s * 0.137, 0), 0.054, _NAVY, n=8, caps=True
        )
        m.rod((0.079, 0, s * 0.057), (0.024, s * 0.172, s * 0.062), 0.013, METAL)
        _blade(
            m,
            lambda r, y, z, s=s: (z, r * s, (y - 0.3 * max(0, r - 0.835)) * s),
            (
                (0.137, 0.092, 0, INK),
                (0.223, 0.174, 0, METAL),
                (0.583, 0.163, 0, _BLACK),
                (0.71, 0.16, 0, _RED),
                (0.835, 0.16, 0, _WHITE),
                (0.96, 0.141, 0, _RED),
            ),
        )
    return m.finish()
