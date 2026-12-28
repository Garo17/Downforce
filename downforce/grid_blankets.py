"""Grid tyre warmers. The two ends coil toward the crown of a stationary slick."""

from functools import lru_cache
from math import cos, pi, sin, sqrt

from . import crew_rig
from .car_mesh import _circle, _Mesh
from .crew_motion import _shoe, ease
from .scene3d import rotation, tyre_half_width
from .vehicle import Car

_CLOTH, _SEAM, _EDGE, _TAPE = 0x2263A1, 0x184373, 0x10233C, 0xFFB52C
_STEPS = 56


def _wrap(front, phase):
    """Arc remaining on the tyre, and the radius of each gathered end.

    The cross section of the roll grows with the length taken off the tyre.
    At the end the rolls touch, with a short folded section between them.
    """
    r = 0.306 if front else 0.344
    half = tyre_half_width(front, True) + 0.012
    angle = 2.23 - 1.99 * phase / _STEPS
    coil = sqrt(0.021**2 + 0.038 * (2.23 - angle) * r / pi)
    return r, half, angle, coil


@lru_cache(maxsize=2 * (_STEPS + 1))
def _blanket(front, phase):
    """A finite set of shared meshes for the 104 warmers across the grid."""
    r, half, arc, coil = _wrap(front, phase)
    m = _Mesh()
    radius = r + 0.022
    # A dark turned hem, woven edging and a yellow pull strap on each side.
    cross = (
        (-half, -0.016, _EDGE),
        (-half, 0, _TAPE),
        (-half + 0.012, 0.001, _SEAM),
        (-half + 0.041, 0.005, _TAPE),
        (-half + 0.066, 0.005, _CLOTH),
        (half - 0.066, 0.005, _TAPE),
        (half - 0.041, 0.005, _SEAM),
        (half - 0.012, 0.001, _TAPE),
        (half, 0, _EDGE),
        (half, -0.016, _EDGE),
    )
    # Soft ridges between the crosswise stitching. Keep the stitch spacing
    # fixed on the tyre as successive panels disappear into the two rolls.
    stations = [(-arc, 0.0)]
    for i in range(-26, 27):
        a = i * 0.092
        if abs(a) < arc - 0.002:
            stations.append((a, 0.008 if i % 2 else -0.003))
    stations.append((arc, 0.0))
    previous = None
    for a, ridge in stations:
        edge = [
            ((radius + h + ridge) * sin(a), y, (radius + h + ridge) * cos(a))
            for y, h, _ in cross
        ]
        if previous:
            for j, (_, _, colour) in enumerate(cross[:-1]):
                m.face(
                    colour, (previous[j], edge[j], edge[j + 1], previous[j + 1]), 0.11
                )
        previous = edge

    for sign in (-1, 1):
        x = sign * (radius + coil) * sin(arc)
        z = (radius + coil) * cos(arc)
        m.rod((x, -half, z), (x, half, z), coil, _CLOTH, n=16, shine=0.12)
        for side in (-1, 1):
            y = half * side
            m.rod(
                (x, y - side * 0.066, z),
                (x, y - side * 0.041, z),
                coil + 0.003,
                _TAPE,
                n=16,
                shine=0.12,
            )
            # Alternating layers show the fabric wound around the pull tabs.
            for i, colour in enumerate((_EDGE, _TAPE, _SEAM, _EDGE)):
                c = coil * (1 - 0.23 * i)
                m.face(
                    colour,
                    [(x + c * u, y, z - side * c * v) for u, v in _circle(16)],
                    0.12,
                )
                y += 0.002 * side
    return m.finish()


def _walk(t, turn):
    """Pivot away from the cockpit, then leave with alternating planted feet."""
    stride = max(0.0, (t - 5.68) / 0.375)
    step = int(stride)
    f = stride - step
    swing = ease(f, 0, 1)

    def mark(i, sign):
        if i < 1:
            return 0.182 * sign, -0.81 + 0.03 * sign, -sign * 0.12
        if i == 1:
            return -turn * 0.27, -1.116, turn * 1.33
        if i == 2:
            return -turn * 0.57, -0.813, turn * 2.24
        return (
            -turn * 0.454 - sign * 0.138,
            -1.455 - 0.49 * (i - 3),
            turn * pi - sign * 0.061,
        )

    feet = []
    for sign in (-1, 1):
        moving = sign == (turn if step % 2 else -turn)
        x, y, yaw = mark(step - int(moving), sign)
        heel = rise = 0.0
        if moving:
            dx, dy, aim = mark(step + 1, sign)
            lift = sin(pi * swing)
            x += (dx - x) * swing + sign * 0.026 * lift
            y += (dy - y) * swing
            yaw += (aim - yaw) * ease(f, 0.0, 0.88)
            rise = 0.066 * lift
            heel = 0.24 * sin(pi * ease(f, 0.0, 0.72))
        feet.append(_shoe(x, y, yaw, heel, rise))

    # Steady the bundle while the feet travel in longer arcs underneath it.
    moving = ease(stride, 1, 3)
    x = -turn * 0.454 * ease(stride, 0, 2.54)
    y = -0.81 - 0.135 * ease(stride, 0, 1.27)
    y -= (
        0.245 * max(0.0, stride - 2) ** 2 if stride < 3 else 0.245 + 0.49 * (stride - 3)
    )
    sway = turn * sin(pi * stride)
    x -= 0.032 * moving * sway
    turn_angle = pi * turn * ease(stride, 0, 3.06)
    return feet, x, y, turn_angle, sway


def sample(front, side, t):
    """Return the mechanic and warmer in car space. Local +Y faces the wheel."""
    t = max(0.0, t)
    turn = side if front else -side
    base = rotation(0 if side < 0 else pi)
    base[:3, 3] = (Car.FRONT if front else -Car.REAR, side * Car.HALF_TRACK, 0)
    phase = round(_STEPS * ease(t, 3.05, 4.82))
    r, half, arc, coil = _wrap(front, phase)
    grip = ease(t, 2.32, 3.03)
    lift = ease(t, 4.82, 5.73)
    feet, x, y, heading, sway = _walk(t, turn)
    breathe = sin(3.77 * t + turn)
    dip = grip * (1 - ease(t, 3.15, 4.43))
    lean = 0.79 + 0.30 * dip - 0.69 * lift + 0.019 * breathe
    height = 0.539 - 0.153 * dip + 0.355 * lift + 0.007 * breathe
    height += 0.032 * sway**2
    # Limit leg extension through the pivot, especially the trailing ankle.
    for s, foot in zip((-1, 1), feet, strict=True):
        ax, ay, az = foot[:3, 3] + 0.086 * foot[:3, 2]
        dx = x + s * 0.1 * cos(heading) - ax
        dy = y + s * 0.1 * sin(heading) - ay
        height = min(height, az + sqrt(max(0.0, 0.855**2 - dx**2 - dy**2)))

    twist = heading + 0.04 * sway
    yaw = pi * turn * ease(t, 5.42, 6.70) + 0.077 * breathe
    pitch = -0.88 - 0.19 * dip + 0.78 * lift - 0.051 * sin(t * 6.1)
    load = rotation(twist, x=-0.21 * lift)
    centre = load[:3, :3] @ (0, 0, r + 0.022 + coil)
    travel = rotation(twist)[:3, :3] @ (0.0, 0.43, 0.205)
    load[:3, 3] = (0, 0, r) + lift * ((x, y, height) + travel - centre - (0, 0, r))
    load[2, 3] += 0.072 * sin(pi * lift)
    hands, wrists = [], []
    for s in (-1, 1):
        # Run a gloved hand along each shoulder to check the straps. Reach
        # down for the pull tabs, then follow both rolls up to the crown.
        a = 0.67 + 0.34 * sin(2.97 * t + 1.1 * s) + 0.089 * sin(5.13 * t)
        a += grip * (arc - a)
        reach = r + 0.071 + grip * (coil - 0.012)
        across = -half + 0.022 + 0.015 * sin(3.15 * t + s)
        across += grip * (-half - 0.046 - across)
        tab = (s * reach * sin(a), across, reach * cos(a))
        hands.append(load[:3, 3] + load[:3, :3] @ tab)
        wrists.append(rotation(twist, y=s * 1.47 * (1 - grip), x=-0.21 * lift)[:3, :3])
    bones = crew_rig.pose(
        "carrier",
        (x, y, height),
        lean,
        yaw,
        pitch,
        feet,
        hands,
        twist=twist,
        pelvis=heading,
        wrists=wrists,
        tuck=0.42 + 0.52 * lift,
        bank=-0.038 * sway,
    )
    gear = (("warmer", front, phase), _blanket(front, phase), base @ load)
    return {name: base @ m for name, m in bones.items()}, (gear,)
