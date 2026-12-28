"""Driver's side of the DF-89 wheel, centred on the steering shaft."""

from math import cos, radians, sin

from .car_mesh import _circle, _Mesh
from .livery_1989 import lettering
from .scene3d import rotation
from .steering_1989 import GRIP_RADIUS, RIM_RADIUS, team_wheel

_GOLD = 0xFFC125
_BLACK = 0x0C0F14
_ALLOY = 0x929AA3
_PLATE = 0x282D35
# Place the released blade within a curled fingertip's reach. The shorter
# swing keeps the pulled blade clear of the two fingers still on the rim.
PADDLE_PIN = (0.032, 0.031, 0)
PADDLE_SWEEP = radians(9)
PADDLE_BACK = 0.002  # Distance from the hinge plane to the contact face.


def paddle_transform(column, side, pull):
    """Hinge the blade towards the driver on the fixed steering column."""
    blade = rotation(z=PADDLE_SWEEP * pull)
    blade[:3, 3] = PADDLE_PIN
    blade[1] *= side
    return column @ blade


def paddle_mount_mesh():
    m = _Mesh()
    x, y, _ = PADDLE_PIN
    m.rod((0.005, 0, 0), (0.047, 0, 0), 0.013, _BLACK, n=20, caps=True)
    m.box((x, 0, -0.013), (0.017, 2 * y, 0.017), _PLATE)
    for side in (-1, 1):
        for bottom, top, radius, finish in (
            (-0.025, -0.016, 0.008, _PLATE),
            (-0.007, 0.001, 0.008, _PLATE),
            (-0.026, 0.003, 0.003, _ALLOY),
        ):
            m.rod((x, side * y, bottom), (x, side * y, top), radius, finish, n=16, caps=True)
    return m.finish()


def paddle_mesh(side):
    """One folded alloy blade. Local Y points outwards from its hinge pin."""
    m = _Mesh()
    pin = PADDLE_PIN[1]
    m.rod((0, 0, -0.016), (0, 0, -0.007), 0.006, 0xAF8C59, n=16, caps=True)
    m.box((0, 0.033, -0.0115), (0.005, 0.066, 0.008), _PLATE)
    m.box((0, 0.065, 0.003), (0.003, 0.011, 0.037), _PLATE)
    # Cross sections in mm follow the rim. The inner edge leaves a clear
    # view of the LCD, even when the driver looks into the corner.
    blade = (
        (1, 93, 102), (3, 89, 106), (9, 87, 109), (24, 87, 110),
        (39, 86, 107), (55, 83, 103), (67, 81, 98), (72, 81, 95),
        (75, 83, 91),
    )
    last = None
    back = PADDLE_BACK * 1000
    for z, inner, outer in blade:
        ring = [
            (x * 0.001, y * 0.001 - pin, z * 0.001)
            for x, y in (
                (back, inner), (back, outer), (-1, outer), (-2, outer - 1),
                (-2, outer - 2.5), (-2, inner + 2.5), (-2, inner + 1), (-1, inner),
            )
        ]
        if last is None:
            m.face(_ALLOY, [ring[i] for i in (7, 6, 3, 2, 1, 0)])
        else:
            face = _GOLD if z == 72 else 0x3A414B
            for i, colour in enumerate((
                0x666F77, _ALLOY, 0x737C85, 0xE7E9E9, _ALLOY, face, _ALLOY, 0xE7E9E9,
            )):
                m.face(colour, (last[i - 1], last[i], ring[i], ring[i - 1]), 0.46)
        last = ring
    m.face(_ALLOY, [ring[i] for i in (0, 1, 2, 3, 6, 7)])
    # Raised enamel markings and two countersunk fixings on the driver's side.
    y = 0.094 - pin
    m.box((-0.0023, y, 0.047), (0.0005, 0.011, 0.0022), 0xFFFAE1)
    if side > 0:
        m.box((-0.0024, y, 0.047), (0.0005, 0.0022, 0.011), 0xFFFAE1)
    for y, z in ((0.097, 0.015), (0.092, 0.060)):
        for x, r, colour, n in ((-0.0023, 0.0032, _BLACK, 16), (-0.0025, 0.002, _ALLOY, 6)):
            m.rod((0, y - pin, z), (x, y - pin, z), r, colour, n=n, caps=True)
        m.rod((0, y - pin, z), (PADDLE_BACK + 0.0002, y - pin, z), 0.002, _PLATE, n=12, caps=True)
    for i in range(3):
        m.box((-0.0022, 0.096 - pin, 0.025 + i * 0.004), (0.0005, 0.012, 0.0012), 0x171A22)
    # Shallow serrations on the finger side follow the taper of the blade.
    for i in range(11):
        y = 0.098 - pin - i * 0.00045
        z = 0.020 + 0.0035 * i
        groove = ((-0.007, 0), (0.007, 0), (0.007, 0.001), (-0.007, 0.001))
        m.face(_PLATE, [(PADDLE_BACK + 0.0001, y + dy, z + dz) for dy, dz in groove])
    return m.finish()


def lever_mesh():
    """Turned phenolic shift knob, with a recessed gate diagram on the cap."""
    m = _Mesh()
    phenolic = 0x2C2E2A
    brass = 0xA1875B
    insert = 0x151816
    # Height and radius are in mm. The angle tilts the surface normal up
    # from horizontal. Each finish covers the band leading to that ring.
    profile = (
        (-120, 4.9, 0, _ALLOY, 0.68),
        (-33, 4.9, 0, _ALLOY, 0.68),
        (-33, 6.0, -85, _BLACK, 0.20),
        (-32.4, 6.8, -26, _PLATE, 0.42),
        (-28.6, 6.8, 23, _PLATE, 0.36),
        (-28, 4.9, 70, _BLACK, 0.20),
        (-26, 4.9, 0, _ALLOY, 0.62),
        (-26, 6.6, -70, _BLACK, 0.20),
        (-25.3, 7.8, -18, brass, 0.59),
        (-23.5, 7.8, 5, brass, 0.52),
        (-22.9, 7.3, 12, 0x554939, 0.26),
        (-22.2, 7.3, -10, 0x40382D, 0.25),
        (-21.6, 7.8, -5, brass, 0.55),
        (-18, 7.8, 0, 0x887453, 0.52),
        (-18, 9.3, -75, _BLACK, 0.20),
        (-16.5, 10.2, -42, 0x242621, 0.32),
        (-13.4, 11, -32, phenolic, 0.37),
        (-8.7, 13.9, -24, phenolic, 0.41),
        (-4, 15.45, -12, phenolic, 0.44),
        (0, 16, 0, phenolic, 0.46),
        (4.5, 15.4, 13, phenolic, 0.46),
        (8.5, 14.15, 23, phenolic, 0.44),
        (12.4, 11.85, 31, phenolic, 0.41),
        (14.6, 10.85, 19, 0x343630, 0.42),
        (16.8, 10.65, 3, phenolic, 0.32),
        (17.2, 10.53, 0, _BLACK, 0.22),
        (17.7, 10.79, 0, brass, 0.55),
        (18.9, 10.79, 27, brass, 0.55),
        (19.5, 9.97, 73, 0xBAA27D, 0.64),
        (19.5, 9.68, 105, brass, 0.52),
        (18.55, 9.45, 155, 0x3A3429, 0.20),
    )
    steps = _circle(32)
    previous = ()
    for z, radius, tilt, colour, polish in profile:
        c, s = cos(radians(tilt)), sin(radians(tilt))
        ring = [(0.001 * radius * x, 0.001 * radius * y, 0.001 * z) for x, y in steps]
        normals = [(c * x, c * y, s) for x, y in steps]
        if previous:
            points, axes = previous
            for i in range(len(steps)):
                m.face(
                    colour, (points[i - 1], points[i], ring[i], ring[i - 1]), polish,
                    (axes[i - 1], axes[i], normals[i], normals[i - 1]),
                )
        else:
            m.face(colour, ring[::-1], polish)
        previous = ring, normals
    m.face(insert, ring, 0.25)
    # The cream-filled gate sits below the lip, just above the insert face.
    for x0, y0, x1, y1 in (
        (-6.0, -5.7, 6.0, -4.7), (-6.0, -0.50, 6.0, 0.50), (-6.0, 4.7, 6.0, 5.7),
        (-0.50, -4.7, 0.50, -0.50), (-0.50, 0.50, 0.50, 4.7),
    ):
        m.face(0xE2D7BA, [(x * 0.001, y * 0.001, 0.0187) for x, y in (
            (x0, y0), (x1, y0), (x1, y1), (x0, y1),
        )], 0.22)
    return m.finish()


def _rim(m):
    # Stitching and centre tape occupy strips of the grip itself. They follow
    # its curvature and cannot flicker against the leather at grazing angles.
    # Put the thread on the inside of the rim, facing slightly back towards
    # the driver. Six degrees of the grip cross-section is about 1.15 mm.
    section = list(_circle(14))
    section[10:10] = [(cos(radians(a)), sin(radians(a))) for a in (240, 246)]
    rings = []
    for c, s in _circle(256):
        normals = [(x, r * s, r * c) for r, x in section]
        points = [
            (GRIP_RADIUS * x, RIM_RADIUS * s + GRIP_RADIUS * y, RIM_RADIUS * c + GRIP_RADIUS * z)
            for x, y, z in normals
        ]
        rings.append((points, normals))
    for i, (b, nb) in enumerate(rings):
        a, na = rings[i - 1]
        for j in range(len(section)):
            colour, shine = 0x30343C, 0.12
            if i in (0, 1, 2, 255):
                colour, shine = _GOLD, 0.28
            elif i in (3, 254):
                colour = _BLACK
            elif j == 11:
                colour, shine = (0xA6A293 if i % 2 else 0x171B20), 0.18
            m.face(
                colour,
                (a[j - 1], a[j], b[j], b[j - 1]),
                shine,
                (na[j - 1], na[j], nb[j], nb[j - 1]),
            )


def _spoke(m, angle, button=None):
    c, s = cos(radians(angle)), sin(radians(angle))

    def point(x, d, w):
        return x, c * d - s * w, s * d + c * w

    # Bridge a pair of countersunk bores to the edges of the tapered plate.
    # Each quarter-circle spans one side of its rectangular surround.
    for start, end, centre, h0, h1 in (
        (0.018, 0.056, 0.045, 0.014, 0.009),
        (0.056, 0.122, 0.067, 0.009, 0.018),
    ):
        rings = [[], [], [], [], []]
        for u, v in _circle(16):
            scale = max(abs(u), abs(v))
            span = centre - start if u < 0 else end - centre
            d = centre + span * u / scale
            t = (d - start) / (end - start)
            w = (h0 + (h1 - h0) * t) * v / scale
            rings[0].append(point(-0.003, d, w))
            rings[1].append(point(-0.003, centre + 0.006 * u, 0.006 * v))
            rings[2].append(point(-0.002, centre + 0.005 * u, 0.005 * v))
            rings[3].append(point(0.003, centre + 0.005 * u, 0.005 * v))
            rings[4].append(point(0.003, d, w))
        for a, b, colour in zip(rings, rings[1:], (_PLATE, _ALLOY, _BLACK, _PLATE)):
            for i in range(16):
                m.face(colour, (a[i], a[i - 1], b[i - 1], b[i]), 0.48)
        for side in (-1, 1):
            edge = [
                point(x, d, side * h)
                for x, d, h in (
                    (-0.003, start, h0),
                    (-0.003, end, h1),
                    (0.003, end, h1),
                    (0.003, start, h0),
                )
            ]
            m.face(0x626B79, edge[::-side], 0.53)
    if button is not None:
        # The switch projects towards the driver, just inside the thumb.
        for start, end, r, colour in (
            (-0.002, -0.005, 0.010, _ALLOY),
            (-0.004, -0.008, 0.009, _BLACK),
            (-0.007, -0.011, 0.007, button),
        ):
            m.rod(point(start, 0.097, 0), point(end, 0.097, 0), r, colour, n=20, caps=True)


def wheel_mesh(chassis="", *, exterior=False):
    """Local +X points away from the driver and +Z is the top of the rim."""
    if chassis:
        return team_wheel(chassis, exterior)
    m = _Mesh()
    _rim(m)
    _spoke(m, -6, _GOLD)
    _spoke(m, 186, 0xDF3821)
    _spoke(m, -90)
    start = 0.008
    for x, radius, colour in (
        (-0.004, 0.030, _BLACK),
        (-0.006, 0.029, _ALLOY),
        (-0.007, 0.028, _PLATE),
        (-0.009, 0.019, _BLACK),
        (-0.010, 0.018, 0x142951),
    ):
        m.rod((start, 0, 0), (x, 0, 0), radius, colour, n=40, caps=True)
        start = x + 0.0005
    for c, s in _circle(6):
        y, z = 0.023 * s, 0.023 * c
        m.rod((-0.006, y, z), (-0.009, y, z), 0.003, _ALLOY, n=12, caps=True)
        m.rod((-0.008, y, z), (-0.0092, y, z), 0.0016, _BLACK, caps=True)
    lettering(m, "DF", _GOLD, lambda u, v: (-0.0102, u * 0.023, v * 0.015), (-1, 0, 0))
    return m.finish()
