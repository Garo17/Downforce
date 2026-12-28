"""DF-89 steering wheel patterns. Dimensions below are in millimetres.

The references and the choices made for the less documented cars are
listed in docs/1989-steering-wheels.md. Both cameras use the same patterns.
"""

from dataclasses import dataclass
from math import atan2, cos, pi, radians, sin

from .car_mesh import _circle, _Mesh
from .livery_1989 import lettering

RIM_RADIUS = 0.125
GRIP_RADIUS = 0.011
BLACK, STEEL = 0x0D1014, 0xABB2B6
RED, GOLD, WHITE, GREEN = 0xEC3019, 0xFBC32B, 0xE9E7D7, 0x00BA85
CHARCOAL, GRAPHITE, SLATE = 0x24262B, 0x191C21, 0x383D45
_ROUND_HUBS = ("ferrari", "brabham", "benetton")


@dataclass(frozen=True)
class SteeringWheel:
    # The two horizontal spokes share their sweep, half width and wrap length.
    sweep: float
    waist: int
    wrap: int
    plate: int
    centre: str
    # Distance to the bottom of the grip centreline. A smaller number
    # creates more knee room. The upper arc stays clear of the dials.
    depth: int = 125
    buttons: tuple[int, int] = (0, 0)
    thread: int = 0x868177


# Switches are read from the driver's side, left then right. A zero on
# either side means there is no button fitted to that spoke.
WHEELS = {
    "FW13": SteeringWheel(-3, 14, 49, GRAPHITE, "williams"),
    "640": SteeringWheel(0, 16, 54, CHARCOAL, "ferrari", buttons=(0xF17725, 0xF17725)),
    "B189": SteeringWheel(-3, 13, 48, GRAPHITE, "benetton", 84, (0xFF8822, 0), 0x4D6761),
    "101": SteeringWheel(1, 14, 70, SLATE, "lotus", 88),
    "BT58": SteeringWheel(0, 11, 54, GRAPHITE, "brabham", thread=0xA6ADAE),
    "ORE-1": SteeringWheel(-1, 12, 50, GRAPHITE, "onyx", buttons=(GREEN, RED)),
    "A11": SteeringWheel(-4, 14, 56, CHARCOAL, "arrows", 78),
    "CG891": SteeringWheel(-2, 12, 62, CHARCOAL, "march", 91, (BLACK, GREEN)),
    "M189": SteeringWheel(0, 17, 80, SLATE, "minardi", 82),
    "JS33": SteeringWheel(2, 15, 60, GRAPHITE, "ligier"),
    "BMS189": SteeringWheel(-1, 16, 74, 0x505458, "dallara", 77),
    "LC89": SteeringWheel(-5, 13, 45, CHARCOAL, "lola", thread=0xA09888),
    "MP4/5": SteeringWheel(0, 12, 57, GRAPHITE, "mclaren", thread=0x686562),
}


def _radius(design, angle):
    """Circular crown with a superellipse for the flatter lower half."""
    y, z = abs(cos(angle)), sin(angle)
    if z >= 0 or design.depth == 125:
        return RIM_RADIUS
    base = design.depth / 1000
    power = 4.5
    if design.centre == "arrows":
        # The bottom bar curves up in the middle for knee clearance.
        base += 0.038 * y**2
        power = 5
    return (abs(z / base) ** power + (y / RIM_RADIUS) ** power) ** (-1 / power)


def rim_frame(design, angle):
    """Distance to the grip centreline and roll of the local normal."""
    if design.depth == 125:
        return RIM_RADIUS, 0.0
    r = _radius(design, angle)
    slope = (_radius(design, angle + 0.001) - _radius(design, angle - 0.001)) / 0.002
    return r, -atan2(slope, r)


def _rim(m, design, exterior):
    steps = 48 if exterior else 256
    radius = 0.015 if exterior else GRIP_RADIUS
    section = list(_circle(8 if exterior else 14))
    if not exterior:
        section[10:10] = [(cos(radians(a)), sin(radians(a))) for a in (240, 246)]
    rings = []
    for i in range(steps):
        angle = pi / 2 - 2 * pi * i / steps
        # Follow the local normal on the flatter portions as well as the arcs.
        r, roll = rim_frame(design, angle)
        y, z = r * cos(angle), r * sin(angle)
        ny, nz = cos(angle + roll), sin(angle + roll)
        normals = [(v, u * ny, u * nz) for u, v in section]
        points = [(radius * a, y + radius * b, z + radius * c) for a, b, c in normals]
        rings.append((points, normals))
    for i, (b, nb) in enumerate(rings):
        a, na = rings[i - 1]
        for j in range(len(section)):
            colour, polish = 0x26292D, 0.12
            if j == 11:
                colour = design.thread if i % 2 else BLACK
            elif i in (steps // 8, steps * 7 // 8, steps // 2) and not exterior:
                colour = 0x191B1E
            m.face(
                colour,
                (a[j - 1], a[j], b[j], b[j - 1]),
                polish,
                (na[j - 1], na[j], nb[j], nb[j - 1]),
            )


def _spoke(m, design, side, exterior):
    """Taper the pressed plate into a padded and stitched junction with the rim."""
    angle = radians({-1: 180 - design.sweep, 1: design.sweep, 0: -90}[side])
    c, s = cos(angle), sin(angle)

    def point(x, d, w=0):
        return x / 1000, (c * d - s * w) / 1000, (s * d + c * w) / 1000

    # Each station is distance, half-width and thickness from the mid-plane.
    def strip(stations, colour, edge, gloss, bevel):
        last = None
        for distance, width, thickness in stations:
            ring = [
                point(x, distance, z)
                for x, z in (
                    (-thickness, -width + bevel),
                    (-thickness, width - bevel),
                    (-thickness + bevel, width),
                    (thickness - bevel, width),
                    (thickness, width - bevel),
                    (thickness, -width + bevel),
                    (thickness - bevel, -width),
                    (-thickness + bevel, -width),
                )
            ]
            if last is None:
                m.face(colour, ring, gloss)
            else:
                for i in range(8):
                    finish = colour if i in (1, 5) else edge
                    m.face(finish, (last[i - 1], last[i], ring[i], ring[i - 1]), gloss)
            last = ring

    width = design.waist if side else design.waist + 1
    tip = 125 if side else design.depth
    seam = tip - design.wrap if side else min(85, tip - 24)
    # Only the round centres expose the flared spoke roots. Keep the
    # straight roots of the others entirely behind the pressed plate.
    flare = 7 if design.centre in _ROUND_HUBS else 0
    strip(
        (
            (17, width + flare, 2.5),
            ((17 + seam) / 2, width + flare / 3, 2.5),
            (seam + 3, width, 2.5),
        ),
        design.plate,
        0x51555B,
        0.4,
        0.7,
    )
    strip(
        (
            (seam, width, 4),
            (seam + 3, width + 1, 6),
            (tip - 17, width + 1, 8),
            (tip - 4, width + 6, 9),
        ),
        0x25272C,
        0x1B1D21,
        0.12,
        3,
    )
    if not exterior:
        for w in range(4 - width, width - 2, 4):
            m.rod(
                point(-6.2, seam + 3, w), point(-6.2, seam + 3, w + 2), 0.00045, design.thread, n=4
            )
    button = design.buttons[0 if side < 0 else 1] if side else 0
    if button:
        d = seam - 12
        if design.centre == "ferrari":
            for x, extent, colour in ((-4, 16, BLACK), (-6, 13, STEEL), (-8, 11, button)):
                m.box(point(x, d), (0.003, extent / 1000, extent / 1000), colour)
        else:
            offset = {"march": 6, "benetton": -6}.get(design.centre, 0) * side
            for x, r, col in ((-4, 8, BLACK), (-5.5, 7, STEEL), (-7, 6, BLACK), (-10, 5, button)):
                m.rod(
                    point(-2, d, offset),
                    point(x, d, offset),
                    r / 1000,
                    col,
                    n=10 if exterior else 20,
                    caps=True,
                )


def _shield(m, colour, width, top, shoulder, foot, bottom):
    """Bevel a broad pressed centre into the three spokes."""
    outline = [
        (-width + 4, top),
        (width - 4, top),
        (width, top - 4),
        (width, shoulder),
        (foot, bottom),
        (-foot, bottom),
        (-width, shoulder),
        (-width, top - 4),
    ]
    front = [(-0.0036, y * 0.00097, z * 0.00097) for y, z in outline]
    edge = [(-0.0026, y * 0.001, z * 0.001) for y, z in outline]
    back = [(0.003, y * 0.001, z * 0.001) for y, z in outline]
    m.face(colour, front)
    m.face(colour, back[::-1])
    for a, b, ink in ((front, edge, 0x50555B), (edge, back, colour)):
        for i in range(len(a)):
            m.face(ink, (a[i - 1], b[i - 1], b[i], a[i]), 0.45)


def _hub(m, design, exterior):
    sides = 16 if exterior else 48

    def boss(x, end, radius, colour, y=0, z=0, n=sides):
        m.rod(
            (x / 1000, y / 1000, z / 1000),
            (end / 1000, y / 1000, z / 1000),
            radius / 1000,
            colour,
            n=n,
            caps=True,
            shine=0.43,
        )

    def stamp(mark, ink, y, z, w, h, x=-3.9):
        if not exterior:
            lettering(
                m,
                mark,
                ink,
                lambda u, v: (x / 1000, (y + u * w) / 1000, (z + v * h) / 1000),
                (-1, 0, 0),
            )

    def badge(r, z, face, mark, ink):
        boss(-3, -5, r + 2, BLACK, z=z)
        boss(-4, -5.6, r + 1, STEEL, z=z)
        boss(-5, -6, r, face, z=z)
        stamp(mark, ink, 0, z, r, r * 1.1, -6.2)

    def bolt(y, z, radius=3.5):
        if not exterior:
            boss(-3, -4.9, radius + 1, BLACK, y, z, 16)
        boss(-3, -5.4, radius, STEEL, y, z, 8 if exterior else 16)
        boss(-5, -5.6, radius * 0.52, BLACK, y, z, 6)

    def three(span, height, low, radius=3.5):
        for y, z in ((-span, height), (span, height), (0, low)):
            bolt(y, z, radius)

    boss(12, 0, 24, BLACK)
    name = design.centre
    if name in _ROUND_HUBS:
        boss(3, -3.6, 31, design.plate)
        if name == "ferrari":
            for y in (-17, 17):
                for z in (-17, 17):
                    bolt(y, z, 4)
            badge(15, 0, GOLD, "F", BLACK)
            stamp("DF", GOLD, 0, -42, 21, 8, -2.8)
        elif name == "brabham":
            three(20, 12, -23)
            badge(14, 0, WHITE, "B", 0x103894)
            stamp("DF", GOLD, 0, -40, 19, 7, -2.8)
        else:
            three(22, 8, -23)
            badge(13, 0, 0x154FA5, "B", WHITE)
            stamp("DF", GOLD, 52, -3, 23, 8, -2.8)
    elif name == "lotus":
        _shield(m, design.plate, 41, 20, -10, 12, -56)
        three(25, 1, -47)
        badge(13, -23, 0x007549, "L", GOLD)
        stamp("DF", GOLD, 0, 5, 26, 10)
    elif name == "arrows":
        _shield(m, design.plate, 36, 22, -17, 17, -38)
        three(24, 4, -27)
        badge(14, 0, 0x133780, "A", WHITE)
        m.box((-0.0063, 0, -0.009), (0.0003, 0.018, 0.003), RED)
    elif name == "march":
        _shield(m, design.plate, 38, 20, -9, 9, -51)
        three(23, 5, -32)
        stamp("DF", GOLD, 0, -9, 27, 10)
    elif name == "minardi":
        _shield(m, design.plate, 43, 19, -16, 14, -55)
        three(27, 2, -39, 4)
        stamp("M", BLACK, 0, 5, 11, 10)
        stamp("DF", GOLD, 0, -15, 30, 12)
    elif name == "dallara":
        _shield(m, design.plate, 44, 18, -15, 14, -53)
        three(25, -1, -32, 4)
        stamp("DF", GOLD, 0, 5, 24, 9)
    elif name == "mclaren":
        _shield(m, design.plate, 50, 15, -11, 15, -34)
        three(22, 0, -22, 4.5)
        for y in (-38, 38):
            bolt(y, -1, 2)
        stamp("DF", WHITE, 0, -46, 20, 7, -2.8)
    elif name == "williams":
        _shield(m, design.plate, 43, 18, -8, 14, -38)
        three(24, 3, -29, 4)
        stamp("W", WHITE, 0, 3, 15, 11)
        stamp("DF", WHITE, 0, -13, 16, 6)
    elif name == "ligier":
        _shield(m, design.plate, 52, 17, -13, 17, -32)
        three(30, 0, -20)
        stamp("DF", WHITE, 0, -43, 24, 7, -2.8)
    elif name == "onyx":
        _shield(m, design.plate, 37, 16, -11, 13, -43)
        three(21, 6, -20)
        stamp("DF", WHITE, 0, -32, 19, 7)
    elif name == "lola":
        _shield(m, design.plate, 35, 20, -16, 12, -41)
        three(22, 5, -28)
        stamp("DF", GOLD, 0, -4, 22, 8)


def team_wheel(chassis, exterior):
    design = WHEELS[chassis]
    m = _Mesh()
    _rim(m, design, exterior)
    for side in (-1, 0, 1):
        _spoke(m, design, side, exterior)
    _hub(m, design, exterior)
    return m.finish()
