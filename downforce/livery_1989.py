"""Period colour breaks on the DF-89 body and painted marks from the circuit."""

from typing import NamedTuple

from .car_mesh import _unit
from .constructors_1989 import BLACK, BLUE, GOLD, GREEN, NAVY, RED, WHITE
from .wheel_1989_mesh import _LETTERS


# Paint the shell itself. Each cut takes the portion ax + bz >= d, and
# passes the rest to the next colour. Adjacent panels share the same edge.
class Finish(NamedTuple):
    base: int
    cuts: tuple = ()

    def at(self, x, z):
        for a, b, d, colour in self.cuts:
            if a * x + b * z >= d:
                return colour
        return self.base

    def face(self, m, points, shine, normals):
        vertices = list(zip(points, normals))
        for a, b, d, colour in self.cuts:
            dist = [a * p[0] + b * p[2] - d for p, _ in vertices]
            if max(dist) <= 1e-6:
                continue
            if min(dist) >= -1e-6:
                m.face(colour, points, shine, normals)
                return
            paint, rest = [], []
            for i, v in enumerate(vertices):
                u, w = dist[i - 1], dist[i]
                if (u < -1e-6 and w > 1e-6) or (u > 1e-6 and w < -1e-6):
                    t = u / (u - w)
                    p, n = vertices[i - 1]
                    cross = (
                        tuple(x + t * (y - x) for x, y in zip(p, v[0])),
                        _unit(tuple(x + t * (y - x) for x, y in zip(n, v[1]))),
                    )
                    paint.append(cross)
                    rest.append(cross)
                if w >= -1e-6:
                    paint.append(v)
                if w <= 1e-6:
                    rest.append(v)
            p, n = zip(*paint)
            m.face(colour, p, shine, n)
            vertices = rest
            points, normals = zip(*rest)
        m.face(self.base, points, shine, normals)


class Paint(NamedTuple):
    nose: Finish
    cockpit: Finish
    pods: Finish
    cowl: Finish
    mirror: int


def paint_for(team):
    b, t = team.base, team.trim
    plain = Finish(b)
    match team.code:
        case "FW13":
            belt = Finish(
                WHITE, ((0.029, 1, 0.5635, GOLD), (0.029, 1, 0.4825, NAVY), (0, -1, -0.165, RED))
            )
            nose = Finish(
                WHITE, ((0.187, 1, 0.641, GOLD), (0.187, 1, 0.56, NAVY), (0, -1, -0.165, RED))
            )
            return Paint(nose, belt, Finish(WHITE), belt, GOLD)
        case "B189":
            pods = Finish(0x14458B, ((0, 1, 0.503, t), (1, -0.52, -0.236, RED)))
            return Paint(Finish(b, ((1, 0.36, 1.799, RED),)), plain, pods, Finish(t), b)
        case "BT58":
            nose = Finish(b, ((1, 0, 1.68, t), (0, 1, 0.470, t)))
            return Paint(
                nose, plain, Finish(t, ((0, 1, 0.362, b),)), Finish(b, ((0.23, 1, 0.81, t),)), t
            )
        case "ORE-1":
            return Paint(
                plain,
                Finish(b, ((0, 1, 0.566, b), (0, 1, 0.537, t))),
                plain,
                Finish(b, ((0, 1, 0.831, b), (0, 1, 0.680, WHITE), (0, 1, 0.655, t))),
                b,
            )
        case "A11":
            sill = ((0, -1, -0.185, t), (0, -1, -0.205, b), (0, -1, -0.234, NAVY))
            nose = Finish(
                b, ((1, 0.18, 1.783, t), (1, 0.18, 1.756, b), (1, 0.18, 1.714, NAVY), *sill)
            )
            tail = Finish(b, ((-1, 0.24, 1.026, t), (-1, 0.24, 1.005, b), (-1, 0.24, 0.978, NAVY)))
            return Paint(nose, Finish(b, sill), Finish(b, sill), tail, WHITE)
        case "CG891":
            return Paint(
                Finish(b, ((1, 0, 2.05, GREEN),)),
                plain,
                plain,
                Finish(b, ((0, 1, 0.762, GREEN),)),
                b,
            )
        case "M189":
            body = Finish(t, ((1, 0.68, 0.346, WHITE), (1, 0.68, -0.16, b)))
            return Paint(Finish(WHITE, ((1, -0.67, 0.475, t),)), Finish(WHITE), body, body, WHITE)
        case "BMS189":
            return Paint(
                plain, plain, plain, Finish(b, ((0, 1, 0.801, b), (0, 1, 0.671, WHITE))), b
            )
        case "LC89":
            lower = Finish(BLUE, ((0, 1, 0.497, b),))
            nose = Finish(BLUE, ((1, 0, 1.70, t), (0, 1, 0.496, b)))
            tail = Finish(t, ((0, 1, 0.805, b), (0.04, -1, -0.502, RED)))
            return Paint(nose, lower, Finish(BLUE), tail, BLUE)
        case "MP4/5":
            nose = Finish(b, ((1, 0, 1.69, b), (0, -1, -0.359, BLACK), (1, -0.76, 0.448, t)))
            return Paint(
                nose,
                Finish(b, ((0, -1, -0.368, BLACK),)),
                Finish(b, ((-1, 0.54, 0.367, t),)),
                Finish(b, ((-1, -0.65, 0.585, t),)),
                t,
            )
        case _:
            return Paint(plain, plain, plain, plain, b)


# Reuse the tyre stencil, with a few extra strokes for the sponsors.
_STENCIL = {
    **_LETTERS,
    "B": (
        (0, 0, 1.3, 6),
        (1.3, 0, 4.3, 1.1),
        (1.3, 2.45, 4.3, 3.55),
        (1.3, 4.9, 4.3, 6),
        (3.7, 1.1, 5, 2.45),
        (3.7, 3.55, 5, 4.9),
    ),
    "H": ((0, 0, 1.4, 6), (3.6, 0, 5, 6), (1.4, 2.4, 3.6, 3.6)),
    "D": ((0, 0, 1.4, 6), (1.4, 0, 4.3, 1.3), (1.4, 4.7, 4.3, 6), (3.6, 1.3, 5, 4.7)),
    "E": ((0, 0, 1.4, 6), (1.4, 0, 5, 1.3), (1.4, 2.4, 4.4, 3.6), (1.4, 4.7, 5, 6)),
    "F": ((0, 0, 1.4, 6), (1.4, 2.4, 4.4, 3.6), (1.4, 4.7, 5, 6)),
    "G": (
        (0, 0, 5, 1.3),
        (0, 1.3, 1.4, 4.7),
        (0, 4.7, 5, 6),
        (3.6, 1.3, 5, 3.3),
        (2.4, 2.4, 3.6, 3.3),
    ),
    "M": ((0, 0, 1.3, 6), (3.7, 0, 5, 6), (2, 1.8, 3, 6, -1), (2, 1.8, 3, 6, 1)),
    "O": ((0, 0, 5, 1.3), (0, 1.3, 1.4, 4.7), (0, 4.7, 5, 6), (3.6, 1.3, 5, 4.7)),
    "P": ((0, 0, 1.4, 6), (1.4, 4.7, 5, 6), (3.6, 3.3, 5, 4.7), (1.4, 2, 5, 3.3)),
    "T": ((0, 4.7, 5, 6), (1.75, 0, 3.25, 4.7)),
    "U": ((0, 0, 5, 1.3), (0, 1.3, 1.4, 6), (3.6, 1.3, 5, 6)),
    "V": ((1.7, 0, 3.2, 6, -1.8), (1.8, 0, 3.3, 6, 1.8)),
    "W": ((0, 0, 1.3, 6), (3.7, 0, 5, 6), (1, 0, 2, 4, 1), (3, 0, 4, 4, -1)),
}


def lettering(m, name, ink, point, normal, slant=0.12):
    widths = [3 if c == "I" else 6 for c in name]
    length = sum(widths) - 1
    pos = 0
    for c, width in zip(name, widths):
        for x0, y0, x1, y1, *shift in _STENCIL[c]:
            d = shift[0] if shift else 0
            quad = ((x0, y0), (x1, y0), (x1 + d, y1), (x0 + d, y1))
            pts = [
                point((x + pos + (width - 6) / 2 + slant * (y - 3)) / length - 0.5, y / 6 - 0.5)
                for x, y in quad
            ]
            m.face(ink, pts, 0.37, [normal] * 4)
        pos += width


# The local circuit sponsors stand in for each car's original decals.
# Top of the footwell and side of the roll hoop, with inks set for the
# individual panel rather than the car's main colour.
_LABELS = {
    "FW13": ("WREN", NAVY, "WREN", NAVY),
    "640": ("VELA", WHITE, "VELA", WHITE),
    "B189": ("TORO", WHITE, None, None),
    "101": ("SOTTO", NAVY, "SOTTO", NAVY),
    "BT58": ("CRUDE", WHITE, "TORO", NAVY),
    "ORE-1": ("PMS", NAVY, "TORO", BLACK),
    "A11": ("TORO", 0x861935, "TORO", 0x861935),
    "CG891": ("RIVIERA", NAVY, "PMS", WHITE),
    "M189": ("CASH", BLACK, "CASH", WHITE),
    "JS33": ("SOTTO", WHITE, "SOTTO", WHITE),
    "BMS189": ("CURVA", WHITE, "TORO", BLACK),
    "LC89": ("CURVA", WHITE, "CRUDE", WHITE),
    "MP4/5": ("FOSSIL", WHITE, "TORO", BLACK),
}


def visor_mark(m, team, ink, point):
    """Repeat the nose sponsor on the curved sun strip."""
    name = _LABELS[team.code][0]
    lettering(m, name, ink, point, _unit((1, 0, 0.22)))


def nose_marks(m, team, rows):
    name, ink, _, _ = _LABELS[team.code]
    a, b = rows[3:5]
    slope = (b[3] - a[3]) / (b[0] - a[0])
    gap = 0.005 if team.code == "ORE-1" else 0.002

    def top(u, v):
        x = 1.256 - v * 0.099
        return x, -u * 0.265, a[3] + (x - a[0]) * slope + gap

    lettering(m, name, ink, top, _unit((-slope, 0, 1)))
    # Small trade decals below the cockpit, on the inward taper of the tub.
    if team.pods.inlet > 0.65:
        return
    a, b = rows[1:3]
    taper = (a[1] - b[1]) / (b[0] - a[0])
    for s in (-1, 1):

        def flank(u, v, s=s):
            x = 0.745 + s * u * 0.190
            return x, s * (a[1] - (x - a[0]) * taper + 0.002), 0.288 + v * 0.057

        colour = NAVY if team.code in ("FW13", "101", "BT58", "A11") else WHITE
        lettering(m, "SLICK", colour, flank, _unit((taper, s, 0)))


def cover_marks(m, team, side):
    _, _, name, ink = _LABELS[team.code]
    y = side * (team.cover.scoop + 0.010)
    z = 0.714 if team.code == "CG891" else 0.736
    lettering(
        m, name, ink, lambda u, v: (-0.372 + side * u * 0.275, y, z + v * 0.081), (0, side, 0)
    )


# x, z, width, height of marks on the flat part of the radiator fairing.
# The black panels on the Ferrari and McLaren break up the long side view.
_MARKS = {
    "FW13": ("SONITEC", RED, -0.088, 0.236, 0.620, 0.146),
    "640": ("CRUDE", BLACK, -0.142, 0.222, 0.272, 0.073),
    "B189": ("SOTTO", WHITE, -0.258, 0.264, 0.265, 0.113),
    "101": ("SONITEC", NAVY, -0.143, 0.220, 0.511, 0.118),
    "BT58": ("AUTOLOGIC", WHITE, -0.143, 0.216, 0.529, 0.115),
    "ORE-1": ("PMS", WHITE, -0.078, 0.230, 0.245, 0.121),
    "A11": ("TORO", WHITE, -0.115, 0.131, 0.202, 0.054),
    "CG891": ("RIVIERA", NAVY, -0.103, 0.207, 0.553, 0.104),
    "M189": ("CASH", WHITE, -0.104, 0.224, 0.280, 0.094),
    "JS33": ("PMS", WHITE, -0.093, 0.226, 0.283, 0.117),
    "BMS189": ("CURVA", WHITE, -0.106, 0.235, 0.385, 0.105),
    "LC89": ("CURVA", GOLD, -0.089, 0.228, 0.393, 0.100),
    "MP4/5": ("FOSSIL", BLACK, -0.038, 0.226, 0.278, 0.085),
}


def side_marks(m, team, side):
    code = team.code
    name, ink, cx, cz, width, height = _MARKS[code]
    normal = (0, side, 0)
    y = side * (team.pods.span + 0.002)
    if code in ("640", "MP4/5"):
        a, b = (0.064, 0.163) if code == "640" else (0.112, 0.139)
        m.face(
            BLACK,
            [(x, y, z) for x, z in ((a, 0.107), (b, 0.107), (b, 0.312), (a, 0.312))],
            0.18,
            [normal] * 4,
        )
    if code == "640":
        # Yellow shield with a V for Vela Corse on each shoulder.
        m.face(
            GOLD,
            [
                (x, y, z)
                for x, z in (
                    (0.223, 0.357),
                    (0.359, 0.357),
                    (0.338, 0.251),
                    (0.291, 0.204),
                    (0.244, 0.251),
                )
            ],
            0.52,
            [normal] * 5,
        )
        lettering(
            m,
            "V",
            BLACK,
            lambda u, v: (0.291 + side * u * 0.079, y + side * 0.0015, 0.299 + v * 0.074),
            normal,
        )
        m.face(
            GOLD,
            [
                (x, y, z)
                for x, z in ((-0.299, 0.152), (0.015, 0.152), (0.015, 0.292), (-0.299, 0.292))
            ],
            0.42,
            [normal] * 4,
        )
        y += side * 0.0015
    if code == "B189":
        lettering(
            m, "TORO", WHITE, lambda u, v: (0.077 + side * u * 0.218, y, 0.271 + v * 0.112), normal
        )
    lettering(m, name, ink, lambda u, v: (cx + side * u * width, y, cz + v * height), normal)
