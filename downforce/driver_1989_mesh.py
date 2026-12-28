"""DF-89 driver, moulded seat and steering wheel for exterior cameras."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, radians, sin

from . import sigma_livery
from .car_mesh import CREAM, _circle, _gp_helmet, _Mesh, _unit
from .cockpit_wheel import wheel_mesh
from .constructors_1989 import BLUE, GOLD, GREEN, NAVY, RED, TEAMS, WHITE, team_for
from .driver_1989_suit import (
    PADDLE_HINGE,
    PADDLE_SWING,
    PaddleFingers,
    TearoffArm,
    arm,
    suit,
)
from .driver_head import head_angles
from .livery_1989 import visor_mark
from .scene3d import head_rotation, rotation

_BLACK, _ALLOY = 0x0D1117, 0xABB8BD
SIGMA_NUMBER = 7
STEERING_RATIO = 5.5
_HUB = (0.370, 0, 0.577)
_AXIS = _unit((0.112, 0, 0.050))
_TILT = rotation(y=-atan2(_AXIS[2], _AXIS[0]))
_GP_HUB = (0.373, 0, 0.580)
_GP_FIT = (rotation(y=-atan2(0.042, 0.109)) @ _TILT.T)[:3, :3]
_GP_TRIM = 0xD0C0A3

# Shell, chin band and crown stripe. Keep the team's drivers recognisable
# over the cockpit edge and in the software overhead view.
_YELLOW, _ORANGE, _SKY = 0xFFE024, 0xFF6719, 0x40BDF2
_HELMETS = (
    (RED, WHITE, NAVY),
    (WHITE, RED, BLUE),
    (BLUE, WHITE, RED),
    (WHITE, BLUE, RED),
    (_ORANGE, _BLACK, WHITE),
    (WHITE, GREEN, RED),
    (WHITE, RED, _BLACK),
    (WHITE, _SKY, RED),
    (WHITE, NAVY, RED),
    (NAVY, WHITE, GOLD),
    (GOLD, BLUE, _SKY),
    (WHITE, GOLD, _BLACK),
    (BLUE, RED, WHITE),
    (WHITE, RED, _SKY),
    (RED, WHITE, GREEN),
    (_YELLOW, GREEN, BLUE),
    (NAVY, GOLD, RED),
    (WHITE, _ORANGE, GREEN),
    (WHITE, BLUE, _SKY),
    (BLUE, WHITE, GOLD),
    (WHITE, NAVY, _ORANGE),
    (RED, WHITE, _SKY),
    (NAVY, WHITE, _YELLOW),
    (_YELLOW, NAVY, WHITE),
    (_YELLOW, BLUE, GREEN),
    (WHITE, BLUE, NAVY),
)


def helmet_colours(number):
    return _HELMETS[number - 7]


# A common set of seams around the shell and over the crown. Extra seams
# near the centre let us paint pinstripes without layering coplanar decals.
_ANGLES = (0, 5, 12, 15, 26, 38, 51, 64, 77, 90)
_FRONT = tuple(
    (cos(radians(a)), sin(radians(a))) for a in (*(-a for a in _ANGLES[:0:-1]), *_ANGLES)
)
_RING = _FRONT + tuple((-x, y) for x, y in _FRONT[-2:0:-1])
# The 64-degree seams on either side of SIGMA's eye opening.
_PORT = slice(2, len(_FRONT) - 2)
_CHIN = 7


def _crown(m, number, paint, band, stripe, *, sigma=False):
    """Run ribbons from brow to nape, including over the pole."""
    if number == 31:
        # Solid yellow above the green and blue wraparound bands.
        centre = ()
    elif number in (8, 12, 17, 21, 25, 30):
        centre = (paint, stripe, stripe, paint, band)
    elif number in (10, 13, 18, 20, 24, 27, 32):
        centre = (stripe, stripe, paint, band)
    elif number in (11, 14, 19, 22, 26, 29):
        centre = (band, stripe, band)
    else:
        centre = (stripe, stripe, band)
    half = centre + (paint,) * (len(_ANGLES) - 1 - len(centre))
    colours = half[::-1] + half
    previous, last = None, None
    # Subdivide the arch for the shoulder roundels. Keep the new vertices
    # on the original straight edges at the joins with the lower shell.
    arch = _circle(32)[:17]
    cross = seam = _FRONT
    start = len(m.vertices)
    if sigma:
        seam = []
        for (a, b), (u, v) in pairwise(_FRONT):
            seam.append((a, b))
            if (u - a) ** 2 + (v - b) ** 2 > 0.02:
                seam.append(((a + u) / 2, (b + v) / 2))
        seam.append(_FRONT[-1])
        cross = [_unit(p) for p in seam]
        arch = _circle(64)[:33]
        colours = (paint,) * (len(cross) - 1)
    for c, s in arch:
        row, normals = [], []
        for r, y in (seam if s < 1e-6 else cross):
            row.append((0.027 + 0.144 * r * c, 0.129 * y, 0.776 + r * (0.114 * s - 0.004 * c)))
            normals.append(_unit((r * c / 0.144, y / 0.129, r * s / 0.114)))
        if previous is not None:
            for i, col in enumerate(colours, 1):
                points = (previous[i - 1], previous[i], row[i], row[i - 1])
                shading = (last[i - 1], last[i], normals[i], normals[i - 1])
                # At each temple the entire arch meets at one vertex.
                if i == 1:
                    points, shading = points[:3], shading[:3]
                elif i == len(row) - 1:
                    points, shading = points[:2] + points[3:], shading[:2] + shading[3:]
                m.face(col, points, 0.68, shading)
        previous, last = row, normals
    if sigma:
        m.vertices[start:] = sigma_livery.crown(m.vertices[start:]).tolist()


def _visor_point(c, s, t, lift, sigma):
    # At the cheek the opening sweeps up into the hinge housing. Drop
    # SIGMA's chin seal slightly to clear the bottom of her eye line.
    z = 0.737 - 0.043 * c + t * (0.026 + 0.066 * c)
    if sigma:
        z -= 0.010 * c * (1 - t)
    return (0.028 + (0.152 - 0.2 * (z - 0.743) + lift) * c, (0.134 + lift - 0.003 * t) * s, z)


def _inside(ring, i):
    """Four millimetres of shell thickness around the visor cutout."""
    x, y, z = ring[i]
    c, s = _RING[i]
    return x - 0.004 * c, y - 0.004 * s, z


def _visor(m, number, base, *, sigma=False):
    """Bow a shield over a rubber seal, tapering it to the pivot pins."""
    # Lower and upper lips close back into the shell. The lens tint grades
    # between rows so the sky reflection can move smoothly across the glass.
    team = team_for(number)
    strip = team.trim if base == WHITE else base
    ink = NAVY if team.code in ("101", "CG891", "LC89") else WHITE
    if sigma:
        strip = sigma_livery.TRIM
    if number in (8, 14, 17, 23, 26, 29):
        shade, horizon, sky = 0x39232C, 0xD89251, 0x80423D
    elif number in (11, 15, 19, 24, 27, 32):
        shade, horizon, sky = 0x263040, 0xA0ADB9, 0x455275
    else:
        shade, horizon, sky = 0x1A3444, 0x6695AC, 0x24445F
    rows = (
        (0.00, -0.009, _BLACK, 0.13),
        (0.00, 0.000, _BLACK, 0.15),
        (0.06, 0.002, _BLACK, 0.16),
        (0.10, 0.003, 0x162338, 0.98),
        (0.43, 0.004, 0x0A1122, 0.98),
        (0.52, 0.004, shade, 0.98),
        (0.58, 0.004, horizon, 0.98),
        (0.75, 0.003, sky, 0.98),
        (0.78, 0.003, _BLACK, 0.25),
        (0.97, 0.002, strip, 0.44),
        (1.00, 0.000, _BLACK, 0.17),
        (1.00, -0.009, _BLACK, 0.12),
    )

    def edge(t, lift, colour, gloss):
        rgb = tuple(((colour >> k) & 255) / 255 for k in (16, 8, 0))
        return [
            (*_visor_point(c, s, t, lift, sigma), *_unit((0.90 * c, s, 0.48 * t - 0.06)), *rgb, gloss)
            for c, s in _FRONT
        ]

    for (t, lift, colour, finish), (u, height, tint, gloss) in pairwise(rows):
        if sigma and 0.06 <= t < 0.75:
            continue  # Clear glazing is drawn after all the opaque parts.
        # A hard colour break at the gasket and the sun strip.
        bottom = edge(t, lift, colour if finish == gloss else tint, gloss)
        top = edge(u, height, tint, gloss)
        for i in range(1, len(top)):
            a, b, d, e = bottom[i - 1], bottom[i], top[i], top[i - 1]
            m.vertices.extend((a, b, d, a, d, e))

    def brow(u, v):
        a = -u * 0.72
        return _visor_point(cos(a), sin(a), 0.875 + 0.13 * v, 0.004, sigma)

    if not sigma:
        visor_mark(m, team, ink, brow)
    for side in (-1, 1):
        # Recessed fastener, alloy washer and black hex drive.
        for radius, y, end, col, n in (
            (0.020, 0.128, 0.139, _BLACK, 12),
            (0.014, 0.139, 0.141, sigma_livery.WASHER if sigma else 0x435269, 10),
            (0.009, 0.141, 0.143, _ALLOY, 10),
            (0.004, 0.143, 0.144, _BLACK, 6),
        ):
            m.rod((0.028, side * y, 0.750), (0.028, side * end, 0.750), radius, col, n=n, caps=True)
        # A tear-off post near the corner of each eye port.
        if sigma:
            c, s = cos(0.93), side * sin(0.93)
            x, y, z = _visor_point(c, s, 0.62, 0.004, True)
            for radius, start, end, colour in (
                (0.0057, -0.002, 0.001, _BLACK),
                (0.0044, 0.001, 0.004, _ALLOY),
                (0.0021, 0.004, 0.0045, 0x394456),
            ):
                m.rod(
                    (x + start * c, y + start * s, z),
                    (x + end * c, y + end * s, z),
                    radius, colour, n=12, caps=True,
                )
            continue
        m.rod(
            (0.114, side * 0.107, 0.750),
            (0.119, side * 0.117, 0.750),
            0.005,
            _ALLOY,
            n=8,
            caps=True,
        )


def _helmet(m, number, base, *, sigma=False):
    """Full-face shell with a rolled lower bead and a projecting chin bar."""
    if sigma:
        paint, band, stripe = sigma_livery.SHELL, sigma_livery.BAND, sigma_livery.STRIPE
    else:
        paint, band, stripe = helmet_colours(number)
    # Height, centre, length and width radii, drop at the chin, normal slope,
    # paint on the band below. The skirt lifts away from the shoulder at rear.
    profile = (
        (0.621, 0.050, 0.104, 0.088, 0.021, -1.80, _BLACK),
        (0.628, 0.052, 0.133, 0.108, 0.023, -0.86, _BLACK),
        (0.636, 0.050, 0.143, 0.115, 0.024, -0.49, 0x20252F),
        (0.641, 0.049, 0.150, 0.119, 0.025, -0.38, _BLACK),
        (0.651, 0.048, 0.155, 0.123, 0.025, -0.24, paint),
        (0.662, 0.046, 0.157, 0.126, 0.024, -0.15, band),
        (0.666, 0.045, 0.157, 0.127, 0.023, -0.05, stripe),
        (0.709, 0.033, 0.150, 0.132, 0.014, 0.02, paint),
        (0.722, 0.031, 0.148, 0.133, 0.012, 0.04, band),
        (0.737, 0.029, 0.148, 0.133, 0.009, 0.05, stripe),
        (0.755, 0.027, 0.147, 0.132, 0.006, 0.09, band),
        (0.759, 0.027, 0.147, 0.132, 0.006, 0.10, stripe),
        (0.776, 0.027, 0.144, 0.129, 0.004, 0.13, paint),
    )
    if sigma:
        # Rise around the back just as the belt line rises under the arms.
        ink = sigma_livery.TRIM
        trim = (
            _BLACK, _BLACK, sigma_livery.ACCENT, ink, stripe, band, ink,
            paint, ink, stripe, band, ink, paint,
        )
    lower, prev = None, None
    for row, (z, x, a, b, drop, slope, colour) in enumerate(profile):
        if sigma:
            colour = trim[row]
        ring = [(x + a * c, b * s, z - drop * c) for c, s in _RING]
        if sigma and row == _CHIN:
            ring[_PORT] = [_visor_point(c, s, 0, -0.007, True) for c, s in _FRONT[_PORT]]
        normals = [
            _unit((c * b / a, s, slope + 0.3 * max(c, 0) if z >= 0.666 else slope))
            for c, s in _RING
        ]
        if lower is None:
            m.face(_BLACK, ring[::-1])
        else:
            outer = _Mesh() if sigma and row == _CHIN else m
            for i in range(len(ring)):
                if sigma and row > _CHIN and _PORT.start < i < _PORT.stop:
                    continue  # Open the shell between the two temple seams.
                outer.face(
                    colour,
                    (lower[i - 1], lower[i], ring[i], ring[i - 1]),
                    0.65 if colour != _BLACK else 0.12,
                    (prev[i - 1], prev[i], normals[i], normals[i - 1]),
                )
                if sigma and row >= _CHIN and 0 < i < len(_FRONT):
                    # Matte inner wall visible through the opposite temple.
                    wall = (_inside(lower, i - 1), _inside(lower, i),
                            _inside(ring, i), _inside(ring, i - 1))
                    m.face(0x141521, wall[::-1], 0.05)
                    if row > _CHIN and i == _PORT.start:
                        m.face(_BLACK, (lower[i], wall[1], wall[2], ring[i]), 0.1)
                    if row > _CHIN and i == _PORT.stop:
                        m.face(_BLACK, (lower[i - 1], ring[i - 1], wall[3], wall[0]), 0.1)
            if outer is not m:
                m.vertices.extend(sigma_livery.chin(outer.vertices).tolist())
        lower, prev = ring, normals
    _crown(m, number, paint, band, stripe, sigma=sigma)
    _visor(m, number, base, sigma=sigma)
    for side in (-1, 1):
        # Each louvre turns around the lip of the chin bar. The ends of a
        # single flat slot would disappear into the cheek on a three-quarter view.
        for z in (0.654, 0.667, 0.680):
            if sigma:
                z -= 0.006
            x = 0.204 - (z - 0.643) * 0.365
            for a, b in pairwise((0.004, 0.019, 0.034)):
                m.face(
                    _BLACK,
                    [
                        (x - 4.6 * y * y - 0.365 * dz, side * y, z + dz)
                        for y, dz in ((a, 0), (b, 0), (b, 0.006), (a, 0.006))
                    ][::side],
                    0.08,
                )


def _sigma_fit(m):
    """Fit the shell and its glazing over the seated driver's collar."""
    data = m.finish().copy()
    data[:, :3] *= 0.92
    data[:, :3] += (0.017, 0, 0.097)
    data.setflags(write=False)
    return data


def sigma_visor():
    """Single curved layer using the renderer's canopy tint and opacity."""
    m = _Mesh()
    previous = None
    for t, lift in ((0.06, 0.002), (0.25, 0.0035), (0.44, 0.004), (0.60, 0.004), (0.75, 0.003)):
        row = [
            (_visor_point(c, s, t, lift, True), _unit((0.90 * c, s, 0.48 * t - 0.06)))
            for c, s in _FRONT
        ]
        if previous is not None:
            for i in range(1, len(row)):
                points, normals = zip(previous[i - 1], previous[i], row[i], row[i - 1])
                m.face(0x5984A3, points, 0.105, normals)
        previous = row
    return _sigma_fit(m)


def _sigma_padding(m):
    """Roll the lining around the cheeks, brow and nose bridge."""
    previous = None
    for width, height, offset, colour in (
        (0.071, 0.039, -0.021, _BLACK),
        (0.067, 0.038, 0.001, _BLACK),
        (0.068, 0.039, 0.009, 0x262534),
        (0.072, 0.042, 0.014, 0x363648),
        (0.078, 0.046, 0.015, 0x292837),
        (0.080, 0.048, 0.014, 0x10101B),
        (0.089, 0.057, 0.011, 0x232432),
        (0.112, 0.074, 0.004, 0x181A25),
        (0.111, 0.079, -0.050, _BLACK),
    ):
        ring = []
        for c, s in _circle(64):
            y, z = s / max(0.001, abs(s)) ** 0.33, c / max(0.001, abs(c)) ** 0.33
            x = 0.117 - 0.033 * y**2 + 0.016 * max(-z, 0)**3
            ring.append((x + offset, width * y, 0.720 + height * z))
        if previous:
            for i in range(len(ring)):
                m.face(colour, (previous[i - 1], previous[i], ring[i], ring[i - 1]), 0.065)
        previous = ring


@lru_cache(1)
def sigma_helmet():
    """Wren 07 shell with SIGMA's sleeve roundels on both temples."""
    m = _Mesh()
    _helmet(m, SIGMA_NUMBER, team_for(SIGMA_NUMBER).base, sigma=True)
    _sigma_padding(m)
    return _sigma_fit(m)


def driver_helmet(number, vintage):
    """Rigid helmet and goggles in the same rest frame as the driver."""
    m = _Mesh()
    if vintage:
        _helmet(m, number, team_for(number).base)
    else:
        _gp_helmet(m, number)
    return m.finish()


def helmet_pose(car):
    """Apply load in chassis axes even when the driver looks to one side."""
    motion = head_angles(car)
    head = head_rotation(motion)
    if not getattr(car, "vintage", True):
        neck = (0.031, 0, 0.630)
    elif getattr(car, "number", SIGMA_NUMBER) == SIGMA_NUMBER:
        neck = (0.042, 0, 0.704)
    else:
        neck = (0.038, 0, 0.645)
    head[:3, 3] = neck - head[:3, :3] @ neck
    head[2, 3] += motion.heave
    return head


def wheel_turn(angle):
    """Turn the top of the rim towards +Y for a right turn around the tilted shaft."""
    turn = _TILT @ rotation(x=-angle) @ _TILT.T
    turn[:3, 3] = _HUB - turn[:3, :3] @ _HUB
    return turn


def steering_mesh(number=SIGMA_NUMBER):
    """Team wheel at its neutral position in chassis coordinates."""
    return _steering_mesh(team_for(number).code)


@lru_cache(maxsize=len(TEAMS))
def _steering_mesh(chassis):
    vertices = wheel_mesh(chassis, exterior=True).copy()
    tilt = _TILT[:3, :3]
    vertices[:, :3] = vertices[:, :3] @ tilt.T + _HUB
    vertices[:, 3:6] = vertices[:, 3:6] @ tilt.T
    vertices.setflags(write=False)
    return vertices


def _wheel_point(y, up, depth):
    return (
        _HUB[0] + depth * _AXIS[0] - up * _AXIS[2],
        y,
        _HUB[2] + depth * _AXIS[2] + up * _AXIS[0],
    )


class SteeringPaddle:
    """An alloy lever on a hinge parallel to the wheel's upright axis."""

    def __init__(self, side):
        m = _Mesh()
        y, depth = PADDLE_HINGE
        self._pivot = _wheel_point(side * y, 0, depth)
        m.rod(_wheel_point(side * 0.014, 0, 0.007), self._pivot, 0.009, _BLACK, caps=True)
        self._mount = len(m.vertices)
        # The narrow arm runs forward of the spoke. The widened blade meets
        # the index and middle fingers just inside the upper half of the rim.
        outline = (
            (0.030, -0.007), (0.073, -0.010), (0.102, 0.006), (0.104, 0.020),
            (0.097, 0.048), (0.086, 0.057), (0.073, 0.046), (0.030, 0.007),
        )
        back, front = (
            [_wheel_point(side * y, up, 0.045 - 0.17 * y + face) for y, up in outline][::side]
            for face in (-0.003, 0.003)
        )
        for i in range(len(outline)):
            m.face(0x9DABB8, (back[i - 1], back[i], front[i], front[i - 1]), 0.48)
        m.face(0x727D88, back[::-1], 0.29)
        m.face(0x49525C, front, 0.26)
        m.rod(
            _wheel_point(side * y, -0.010, depth),
            _wheel_point(side * y, 0.010, depth),
            0.008, _ALLOY, n=8, caps=True,
        )
        self.rest = m.finish()
        self._side = side

    def vertices(self, pull):
        if not pull:
            return self.rest
        turn = (_TILT @ rotation(z=self._side * PADDLE_SWING * pull) @ _TILT.T)[:3, :3]
        posed = self.rest.copy()
        blade = posed[self._mount :]
        blade[:, :3] = (blade[:, :3] - self._pivot) @ turn.T + self._pivot
        blade[:, 3:6] = blade[:, 3:6] @ turn.T
        return posed


@lru_cache(maxsize=1)
def steering_paddles():
    return tuple(SteeringPaddle(side) for side in (-1, 1))


@lru_cache(maxsize=27)
def paddle_fingers(number):
    trim = _GP_TRIM if number is None else team_for(number).trim
    return tuple(PaddleFingers(side, trim) for side in (-1, 1))


def fit_gp_wheel(vertices):
    posed = vertices.copy()
    posed[:, :3] = (vertices[:, :3] - _HUB) @ _GP_FIT.T + _GP_HUB
    posed[:, 3:6] = vertices[:, 3:6] @ _GP_FIT.T
    return posed


def gp_wheel_local(point):
    return (point - _GP_HUB) @ _GP_FIT + _HUB


@lru_cache(maxsize=1)
def gp_tearoff_arm():
    return TearoffArm(CREAM, _GP_TRIM)


@lru_cache(maxsize=1)
def gp_paddle_arms():
    sleeves = []
    for side in (-1, 1):
        m = _Mesh()
        arm(m, side, CREAM, _GP_TRIM)
        sleeves.append(fit_gp_wheel(m.finish()))
    return tuple(sleeves)


def _sigma_seat(m):
    """Bring the padding forward and route the webbing over the suit shoulders."""
    m.ball((-0.055, 0, 0.545), (0.091, 0.145, 0.146), 0x20232B, 0.09, n=14, m=10)
    m.ball((0.174, 0, 0.326), (0.16, 0.117, 0.052), 0x302E3A, 0.08)
    # Inner edge of each strap, from the backrest to the lap buckle.
    path = (
        (-0.103, 0.072, 0.62),
        (-0.018, 0.073, 0.646),
        (0.042, 0.075, 0.657),
        (0.089, 0.076, 0.647),
        (0.123, 0.077, 0.625),
        (0.145, 0.077, 0.600),
        (0.161, 0.076, 0.578),
        (0.159, 0.065, 0.516),
        (0.181, 0.040, 0.463),
        (0.211, 0.008, 0.401),
    )
    for side in (-1, 1):
        for (x, y, z), (a, b, c) in pairwise(path):
            for lo, hi, colour in ((0, 0.020, 0x232633), (0.020, 0.023, 0x43B7C7)):
                m.face(
                    colour,
                    [
                        (x, side * (y + lo), z),
                        (a, side * (b + lo), c),
                        (a, side * (b + hi), c),
                        (x, side * (y + hi), z),
                    ][::side],
                    0.09,
                )
        m.box((0.145, side * 0.088, 0.600), (0.009, 0.029, 0.012), _ALLOY)


def driver(m, number, base, trim, *, vacant=False, include_arms=True, include_head=True):
    m.box((-0.035, 0, 0.43), (0.232, 0.322, 0.264), _BLACK)
    m.ball((-0.155, 0, 0.62), (0.04, 0.143, 0.134), 0x24262A, 0.1, n=10, m=6)
    m.rod((0.535, 0, 0.499), _HUB, 0.022, _BLACK, n=10)
    if vacant:
        m.vertices.extend(steering_mesh(number))
        return
    if number == SIGMA_NUMBER:
        # The driver and moving wheel are drawn separately from the fixed column.
        _sigma_seat(m)
        return
    suit(m, base, trim, include_arms=include_arms)
    m.vertices.extend(steering_mesh(number))
    if include_head:
        _helmet(m, number, base)
