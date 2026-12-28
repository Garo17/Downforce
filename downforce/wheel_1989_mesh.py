"""DF-89 deep-dish wheels and stencilled sidewalls."""

from itertools import pairwise
from math import cos, pi, sin, tau
from typing import NamedTuple

from .constructors_1989 import team_for


class _Rim(NamedTuple):
    spokes: int
    face: int
    lip: int
    nut: int


# Period cast centres. The outer flange and the central lock can have a
# different finish from the spokes. Share each casting across both axles.
_BLACK = 0x24272C
_GRAPHITE = 0x3B3F44
_ALLOY = 0xD4CFC5
_BRASS = 0xBE9051
_FIVE = _Rim(5, _BLACK, _BLACK, _ALLOY)
_SIX = _Rim(6, _BLACK, _BLACK, _BRASS)
_SMOKE = _Rim(5, _GRAPHITE, _GRAPHITE, _BRASS)
_TURNED = _Rim(5, _BLACK, _ALLOY, _ALLOY)
_YELLOW = _Rim(6, _BLACK, 0xFFCF18, _ALLOY)
_RIMS = {
    "FW13": _SMOKE,
    "640": _FIVE,
    "B189": _FIVE,
    "101": _YELLOW,
    "BT58": _TURNED,
    "ORE-1": _SIX,
    "A11": _FIVE,
    "CG891": _SIX,
    "M189": _SIX,
    "JS33": _SIX,
    "BMS189": _FIVE,
    "LC89": _YELLOW,
    "MP4/5": _SIX,
}


def rim_for(number):
    """Cache wheel geometry by casting, independently of the race number."""
    return _RIMS[team_for(number).code]


def pull_rods(number):
    """Front and rear rocker layouts. The four assemblies can be shared."""
    code = team_for(number).code
    both = code in ("BT58", "A11", "BMS189")
    return both or code in ("101", "MP4/5"), both or code in ("FW13", "LC89")


def profile(r, hot, rim, servicing=False):
    # Both axles use the same rim diameter. Only the rubber scales with the
    # rolling radius. The disc sits back in the barrel behind the spokes.
    # Loose wheels have a bevelled through-bore. The spindle stays on the
    # upright and the centre nut travels with the wheel gun.
    bore = [(0.0, 0.022 / r, _BLACK, 0.18), (0.73, 0.022 / r, 0x474A4D, 0.42)]
    return (bore if servicing else []) + [
        (0.76, 0.024 / r, 0x191C20, 0.25),
        (0.76, 0.043 / r, rim.face, 0.57),
        (0.70, 0.050 / r, 0x474A4D, 0.64),
        (0.40, 0.054 / r, rim.face, 0.35),
        (0.40, 0.129 / r, 0xFF5912 if hot else 0x292A2D, 0.15),
        (0.50, 0.139 / r, 0x0E1116, 0.23),
        (0.82, 0.150 / r, rim.face, 0.48),
        (0.91, 0.156 / r, rim.lip, 0.70),
        (0.91, 0.165 / r, rim.lip, 0.85),
        (0.84, 0.171 / r, rim.face, 0.55),
        (0.89, 0.60, 0x121416, 0.07),
        (0.978, 0.71, 0x1A1D21, 0.12),
        (0.978, 0.79, 0x222428, 0.10),
        (0.978, 0.87, 0x222428, 0.10),
        (0.95, 0.94, 0x1D2023, 0.10),
    ]


# Strokes in a five by six grid, with optional horizontal displacement at
# the top of a stroke. Project them onto each sidewall in wheel space.
_LETTERS = {
    "S": ((0, 0, 5, 1.3), (3.6, 1.3, 5, 2.4), (0, 2.4, 5, 3.6), (0, 3.6, 1.4, 4.7), (0, 4.7, 5, 6)),
    "L": ((0, 0, 5, 1.3), (0, 1.3, 1.5, 6)),
    "I": ((1.55, 0, 3.45, 6),),
    "C": ((0, 0, 5, 1.3), (0, 1.3, 1.4, 4.7), (0, 4.7, 5, 6)),
    "K": ((0, 0, 1.4, 6), (3.5, 0, 5.2, 3, -2.3), (1.2, 3, 2.9, 6, 2.3)),
    "R": (
        (0, 0, 1.4, 6),
        (1.4, 4.7, 5, 6),
        (3.6, 3.5, 5, 4.7),
        (1.4, 2.2, 5, 3.5),
        (3.6, 0, 5.1, 2.2, -1.7),
    ),
    "A": ((0, 0, 1.4, 6, 0.8), (3.6, 0, 5, 6, -0.8), (1.5, 4.7, 3.5, 6), (1.5, 1.9, 3.5, 3.2)),
    "N": ((0, 0, 1.4, 6), (3.6, 0, 5, 6), (3.6, 0, 4.8, 6, -3.4)),
}


def _sidewall(mesh, point, side, wet):
    ink = 0x92D7F7 if wet else 0xF2E7BA
    word = "RAIN" if wet else "SLICK"
    advance = [3.3 if c == "I" else 6.1 for c in word]

    def print_stroke(x0, y0, x1, y1, lean=0):
        # Follow the tyre's bulge at the contact patch on long strokes.
        if y1 - y0 > 3:
            mid = (y0 + y1) / 2
            print_stroke(x0, y0, x1, mid, lean / 2)
            print_stroke(x0 + lean / 2, mid, x1 + lean / 2, y1, lean / 2)
            return
        quad = ((x0, y0), (x1, y0), (x1 + lean, y1), (x0 + lean, y1))
        points = [
            point(side, 0.713 + 0.025 * y, angle + side * 0.034 * (offset + x + 0.13 * y))
            for x, y in quad
        ]
        mesh.face(ink, points, 0.08, [(0, side, 0)] * 4)

    for angle in (0, pi):
        offset = -sum(advance) / 2
        for c, step in zip(word, advance, strict=True):
            offset -= (6.1 - step) / 2
            for stroke in _LETTERS[c]:
                print_stroke(*stroke)
            offset += (6.1 + step) / 2
        # A pair of chevrons and a small tyre fitter's balance mark.
        start = -sum(advance) / 2 - 8
        for offset in (start, start + 3):
            print_stroke(0, 0, 1.75, 3, 1.8)
            print_stroke(1.8, 3, 3.55, 6, -1.8)
    mesh.face(
        0xF2C129,
        [point(side, r, a) for r, a in ((0.76, 1.5), (0.76, 1.58), (0.82, 1.58), (0.82, 1.5))],
        0.1,
        [(0, side, 0)] * 4,
    )


def valve(rim, width):
    """Stem, shoulder and mouth on the outward face, in wheel coordinates."""
    a = pi / rim.spokes
    return tuple(
        (sin(a) * radius, width * depth, cos(a) * radius)
        for radius, depth in ((0.148, 0.646), (0.139, 0.717), (0.127, 0.808))
    )


def details(mesh, point, side, r, wet, rim, servicing=False):
    # Flare the spokes into the hub and barrel. Each radial station gives
    # radius, face depth as a fraction of half-width, and angular half-width.
    stations = (
        (0.045, 0.724, 0.49),
        (0.072, 0.657, 0.23),
        (0.119, 0.617, 0.123),
        (0.149, 0.651, 0.168),
    )
    section = ((-1, 0.14), (-1, 0.026), (-0.8, 0), (0.8, 0), (1, 0.026), (1, 0.14))
    shades = (0x171B20, 0x53575C, rim.face, 0x53575C, 0x171B20)
    for i in range(rim.spokes):
        angle = i * tau / rim.spokes
        previous = None
        for radius, depth, half in stations:
            width = half * 6 / rim.spokes
            row = [
                point(side * (depth - recess), radius / r, angle + width * off)
                for off, recess in section
            ]
            if previous:
                for k, colour in enumerate(shades):
                    quad = (previous[k], row[k], row[k + 1], previous[k + 1])
                    mesh.face(colour, quad[::side], 0.62)
            previous = row
    # Angled valve in the well between spokes, tucked below the flange.
    stem, shoulder, tip = valve(rim, point(side, 0, 0)[1])
    mesh.rod(stem, shoulder, 0.008, 0x888684, caps=True)
    mesh.rod(shoulder, tip, 0.005, _ALLOY, caps=True)
    if servicing:
        _sidewall(mesh, point, side, wet)
        return
    # Centre-lock nut and the hollow end of the spindle.
    mesh.rod(point(side * 0.70, 0, 0), point(side * 0.868, 0, 0), 0.034, rim.nut, caps=True)
    mesh.rod(point(side * 0.868, 0, 0), point(side * 0.936, 0, 0), 0.021, 0x87735C, n=10, caps=True)
    mesh.face(
        0x090A0D,
        [point(side * 0.94, 0.016 / r, i * tau / 10) for i in range(10)][::side],
        0.08,
    )
    _sidewall(mesh, point, side, wet)


def _spindle(mesh, centre, side, width):
    """The wheel slides over the spigot. Only its threaded tip enters the nut."""
    x, y, z = centre

    def at(distance):
        return x, y + side * distance, z

    tip = 0.91 * width
    mesh.rod(at(-width - 0.029), at(0.725 * width), 0.021, 0x888C8F, n=16, caps=True)
    mesh.rod(at(0.725 * width), at(tip + 0.008), 0.013, 0x766451, n=12, caps=True)
    for i in range(5):
        start = tip - 0.019 + i * 0.005
        mesh.rod(at(start), at(start + 0.002), 0.014, _ALLOY, n=12)
    mesh.rod(at(tip + 0.008), at(tip + 0.0085), 0.009, 0x0B0E10, n=12, caps=True)


def _brake_duct(mesh, x, y, z, side):
    # Forward-facing scoop on the upright, with a recessed opening and a
    # tapered trunk directing the air towards the back of the rotor.
    def ring(dx, inset, w, h):
        return [
            (x + dx, y - inset * side + dy * w, z + 0.02 + dz * h)
            for dy, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]

    back = ring(0.035, 0.009, 0.029, 0.040)
    for front, col in (
        (ring(0.139, 0.060, 0.046, 0.058), 0x1A2229),
        (ring(0.141, 0.060, 0.038, 0.050), 0x62696D),
        (ring(0.104, 0.044, 0.031, 0.038), 0x14171F),
    ):
        for i in range(4):
            mesh.face(col, (back[i - 1], back[i], front[i], front[i - 1]), 0.30)
        back = front
    mesh.face(0x04060B, back, 0.04)


def _caliper(mesh, x, y, z):
    """Cast bridge following the rear edge of the brake disc."""
    section = (
        (0.099, -0.032),
        (0.125, -0.032),
        (0.140, -0.019),
        (0.140, 0.019),
        (0.125, 0.032),
        (0.099, 0.032),
    )
    shades = (0x967543, 0xD3BD8B, 0xB89A61, 0xD3BD8B, 0x967543, 0x282724)
    rings = [
        [(x - r * cos(a), y + dy, z + r * sin(a)) for r, dy in section]
        for a in (-0.54, -0.27, 0, 0.27, 0.54)
    ]
    for a, b in pairwise(rings):
        for i, colour in enumerate(shades):
            j = (i + 1) % len(a)
            mesh.face(colour, (a[i], b[i], b[j], a[j]), 0.47)
    mesh.face(0x826742, rings[0])
    mesh.face(0x826742, rings[-1][::-1])
    for h in (z - 0.037, z + 0.037):
        mesh.rod((x - 0.128, y, h), (x - 0.141, y, h), 0.009, 0x3A3D45, caps=True)


def corner(mesh, x, y, z, side, centre, pull, service_width=None):
    """DF-89 upright, paired wishbones and link to the inboard rocker."""
    if service_width is None:
        mesh.rod((x, y, z), centre, 0.036, 0x44494F)
    else:
        _spindle(mesh, centre, side, service_width)
    # The disc sits between the cheeks of the caliper, separate from the bell.
    mesh.rod((x, y - 0.009 * side, z), (x, y + 0.036 * side, z), 0.060, 0x424448, n=16, caps=True)
    mesh.box((x, y, z), (0.115, 0.066, 0.215), 0x454E58)
    _caliper(mesh, x, y, z)
    _brake_duct(mesh, x, y, z, side)
    hub_end = len(mesh.vertices)
    links = []

    def link(a, b, radius, shade):
        mesh.rod(a, b, radius, shade, shine=0.41)
        # Silver adjuster and locknut at the rod end, all on the same
        # attachment as the tube so they stay aligned under steering lock.
        collar = tuple(p + 0.86 * (q - p) for p, q in zip(a, b, strict=True))
        mesh.rod(collar, b, radius * 1.22, 0xA7A9A4, caps=True)
        links.append((len(mesh.vertices), a, b))

    root = side * (0.143 if x > 0 else 0.104)
    lower, upper = [(x, y - side * 0.028, z + dz) for dz in (-0.093, 0.093)]
    # The rear exhausts run between the half-shafts and lower wishbones.
    pickup = 0.185 if x > 0 else 0.149
    for dx in (-0.332, 0.281):
        link((x + dx, root, pickup), lower, 0.014, 0x18212B)
    for dx in (-0.196, 0.168):
        link((x + dx, root, z + 0.059), upper, 0.013, 0x18212B)
    if x > 0:
        link((x - 0.22, root, z), (x - 0.086, y, z), 0.011, 0x525A61)
    else:
        link((x, root, 0.382), (x, y, z), 0.021, 0x383D43)
    if pull:
        link((x - 0.10, root, pickup), upper, 0.012, 0x333B43)
    else:
        # Tuck the rocker inside even the lowest front bulkhead.
        link((x - 0.10, root, 0.409 if x > 0 else 0.465), lower, 0.017, 0x333B43)
    return hub_end, links
