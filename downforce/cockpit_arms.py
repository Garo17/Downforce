"""First-person DF-89 gloves and sleeves. Tailoring dimensions are millimetres."""

from math import atan2, copysign, cos, radians, sin, sqrt, tanh

import numpy as np

from .car_mesh import _circle, _Mesh, _unit
from .cockpit_wheel import GRIP_RADIUS, PADDLE_BACK, PADDLE_PIN, RIM_RADIUS
from .crew_rig import _joint
from .driver_1989_suit import FingerSkin
from .driver_gestures import raised_hand
from .scene3d import rotation
from .steering_1989 import WHEELS, rim_frame
from .visor import PINCH, RELEASE

# The same meshes fit either hand. Negative finishes select the driver's
# fabrics in the dashboard shader without making one vertex buffer per team.
_CLOTH, _TRIM, _BACK, _KNIT, _CUFF = -10, -11, -12, -13, -14
_LEATHER, _PAD, _SEAM, _IVORY = 0x252838, 0x3C4054, 0x141622, 0xF8EFD9
_WRIST = (-0.065, 0.018, -0.022, 1)
_CURL = 0.015  # Full travel of the fingertip towards the wheel, in metres.
_CONTACT = PADDLE_PIN[0] + PADDLE_BACK
_PADS = np.array(((_CONTACT, -0.020, 0.020), (_CONTACT, -0.024, 0.007)), dtype="f4")
_UPPER_FINGERS = ((28, 10.1, 4.34, 1.0), (9, 10.3, 4.65, 0.94))
_LOWER_FINGERS = ((-10, 9.6, 4.50, 0.82), (-27, 8.5, 4.03, 0.68))
_TEAROFF_CONTACT = (0.005, -0.019, 0.021)


def _sew(mesh, rings, materials):
    """Continuous normals across the colour breaks in a shaped piece of cloth."""
    p = np.asarray(rings) * 0.001
    across = np.roll(p, -1, axis=1) - np.roll(p, 1, axis=1)
    n = np.cross(across, np.gradient(p, axis=0))
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    for i, material in enumerate(materials):
        a, b = p[i : i + 2]
        u, v = n[i : i + 2]
        for j in range(len(a)):
            col = material[j] if isinstance(material, list) else material
            mesh.face(
                col if col >= 0 else 0xFFFFFF,
                (a[j - 1], a[j], b[j], b[j - 1]),
                0.095 if col >= 0 else col,
                (u[j - 1], u[j], v[j], v[j - 1]),
            )
    mesh.face(_LEATHER, p[0][::-1], 0.09)
    mesh.face(_LEATHER, p[-1], 0.09)


def _finger_section():
    # Rounded corners with flatter faces on the back and the pressure pad.
    # The close pair on each side is the rolled edge of the back panel.
    for angle in (0, 24, 48, 55, 72, 90, 116, 144, 180, 216, 244, 270, 288, 305, 312, 336):
        c, s = cos(radians(angle)), sin(radians(angle))
        yield c * (1 + 0.23 * s * s), s * (1 + 0.20 * c * c)


_FINGER_SECTION = tuple(_finger_section())
_FINGER_EDGE, _SIDE, _GRIP, _CREASE = 0x42465B, 0x202231, 0x2D303B, 0x1C1E2B


def _finger_panels(back):
    # Entries correspond to the strip ending at each point of the section.
    if back in (_CLOTH, _TRIM):
        return [back] * 5 + [_SIDE] + [_GRIP] * 6 + [_SIDE] + [back] * 3
    edge = _SIDE if back == _CREASE else _FINGER_EDGE
    return [back] * 3 + [edge, _SIDE, _SIDE] + [_GRIP] * 6 + [_SIDE, _SIDE, edge, back]


def _finger_rings(level, width, curl, release, knob):
    """Wrap each finger over the suede and flex the last two joints on release."""
    rim = RIM_RADIUS * 1000
    # The lever is widest at the middle and ring fingers. The index
    # closes over the top and the little finger hooks under the knob.
    radius = GRIP_RADIUS * 1000
    if knob:
        # The sloped hand puts the middle finger over the raised gate cap.
        radius = 10.0 if abs(level) > 15 else (18.2 if level > 0 else 16.4)
    radius += 0.91 * width
    rings, colours = [], []
    # Distinct widths and depths along the bones. Raise the two joints
    # away from the rim and let the leather dip between them.
    for fraction, span, depth, lift, cloth in (
        (0.10, 0.78, 0.76, 0, _LEATHER), (0.16, 1.00, 0.98, 0, _CLOTH),
        (0.30, 0.98, 0.96, -0.2, _CLOTH), (0.325, 0.95, 0.92, -0.4, _TRIM),
        (0.36, 0.90, 0.87, -0.5, _LEATHER), (0.40, 0.89, 0.86, 0, _LEATHER),
        (0.45, 0.93, 0.90, 0.8, _LEATHER), (0.48, 0.94, 0.91, 1.0, _LEATHER),
        (0.51, 0.91, 0.87, 0.8, _LEATHER), (0.52, 0.89, 0.85, 0.6, _CREASE),
        (0.58, 0.82, 0.80, -0.5, _LEATHER), (0.64, 0.78, 0.76, -0.8, _LEATHER),
        (0.69, 0.79, 0.79, -0.1, _LEATHER), (0.73, 0.82, 0.82, 0.4, _LEATHER),
        (0.76, 0.80, 0.77, 0.1, _LEATHER), (0.77, 0.78, 0.74, -0.2, _CREASE),
        (0.83, 0.74, 0.70, -0.8, _LEATHER), (0.88, 0.71, 0.67, -1.1, _LEATHER),
        (0.92, 0.67, 0.61, -1.3, _LEATHER), (0.96, 0.56, 0.49, -1.5, _LEATHER),
        (0.985, 0.37, 0.31, -1.7, _LEATHER), (1.00, 0.16, 0.14, -2.0, _LEATHER),
    ):
        angle = fraction * curl
        # Increase the radius as the joints straighten, preserving arc length.
        flex = 1 - release * 0.60
        bend = angle - max(0, angle - 1.05) * (1 - flex)
        extra = radius * (1 / flex - 1) if angle > 1.05 else 0
        gather = (0.20 - 0.29 * release) * max(0, (fraction - 0.34) / 0.66)
        # Lead out from the palm before curling in. The pad stays on
        # the grip while the back of the finger blends into the knuckle.
        root = 36 * max(0, 0.36 - fraction) + 11 * release * max(0, 0.50 - fraction)
        ring = []
        for c, s in _FINGER_SECTION:
            section = radius + extra + lift * flex + c * width * depth
            z = level * (1 - gather) + width * span * s
            # Stagger the angle of each crease as the fingers close.
            sweep = bend + (0.05 - 0.004 * level) * s * span * fraction * flex
            y = section * sin(sweep) - extra * sin(1.05) + root * (0.65 + 0.35 * c)
            x = -section * cos(sweep) + extra * cos(1.05)
            if not knob:
                # Follow the curved rim without forcing the tips through
                # one another where the circumference is smaller.
                a = z / rim
                y, z = (rim + y) * cos(a) - rim, (rim + 0.50 * y) * sin(a)
            ring.append((x, y, z))
        rings.append(ring)
        colours.append(_finger_panels(cloth))
    return rings, colours[1:]


def paddle_flex(hand, blade):
    """Match each fingertip's travel to the hinged face at its current height."""
    # The fingers slide along the blade as the driver steers. Project both
    # pressure pads onto its back plane along the wheel shaft.
    offset = _PADS @ hand[:3, :3].T + hand[:3, 3] - blade[:3, 3]
    normal = blade[:3, 0]
    distance = (offset @ normal - PADDLE_BACK) / (normal @ hand[:3, 0])
    return np.clip(distance / _CURL, 0, 1)


# Headings from knuckle to tip. The last joint stays bent even when
# the fingers clear the outer edge of the paddle.
_FINGER_STATIONS = [0, 2, 4, 7, 9, 11, 13, 15, 17, 18, 21]
_CLEAR = (20, 13, 6, 0, -9, -19, -35, -53, -77, -88, -109)
_TOUCH = (8, -7, -18, -33, -45, -55, -77, -96, -104, -106, -115)
_SQUEEZE = (18, 2, -10, -34, -54, -74, -89, -98, -104, -106, -115)


def _paddle_bend(rings, finger, reach, pull):
    """Rotate each section of the wrapped finger without changing its length."""
    xy = rings[:, :, :2]
    centre = xy.mean(axis=1)
    links = np.diff(centre, axis=0)
    length = np.linalg.norm(links, axis=1)
    distance = np.r_[0, length.cumsum()]
    across = xy[:, 0] - xy[:, 8]
    wrapped = np.unwrap(np.arctan2(-across[:, 0], across[:, 1]))

    def headings(angles):
        return np.radians(np.interp(distance, distance[_FINGER_STATIONS], angles))

    def steps(angles):
        return (angles[1:] + angles[:-1]) * 0.5

    def chain(direction):
        delta = length[:, None] * np.column_stack((np.cos(direction), np.sin(direction)))
        return np.vstack(((0, 0), delta.cumsum(axis=0)))

    raised = headings(_CLEAR)
    root = np.array((-26 - 3 * finger, 19 + 3.5 * finger))
    if reach < 0.5:
        # Lift off the suede before uncurling past the edge of the blade.
        t = 2 * reach
        rise = 4 * t * (1 - t)
        lift = radians(14) * rise
        start = np.unwrap(np.arctan2(links[:, 1], links[:, 0]))
        angle = wrapped + t * (raised - wrapped) + lift
        direction = start + t * (steps(raised) - start) + lift
        root = centre[0] + t * (root - centre[0])
        root[1] += 7 * (1 - t) * rise
    else:
        # Solve backwards from the pad. Excess length folds into the first
        # joint as the blade comes towards the hand.
        t = 2 * reach - 1
        touch = headings(_TOUCH)
        bent = touch + pull * (headings(_SQUEEZE) - touch)
        # Let the index slide slightly down the blade as the pad compresses.
        depth = 5.82 - 0.35 * pull
        radial = -23.5 if finger else -22.8 - 0.7 * pull
        pad = (1000 * (_CONTACT - _CURL * pull) + depth, radial)
        contact_root = pad - chain(steps(bent))[19]
        root += t * (contact_root - root)
        angle = raised + t * (bent - raised)
        direction = steps(angle)

    # Keep the glove's original cross sections and spacing across the hand.
    turn = angle - wrapped
    c, s = np.cos(turn), np.sin(turn)
    rotate = np.stack((c, s, -s, c), axis=1).reshape(-1, 2, 2)
    xy[:] = (xy - centre[:, None, :]) @ rotate + (root + chain(direction))[:, None, :]


def _paddle_rings(level, width, curl, release=0):
    rings, panels = _finger_rings(level, width, curl, release, False)
    rings = np.asarray(rings)
    rings[0, :, 0] -= 8  # Seat the root inside the knuckle panel.
    # Keep the coloured stripe on the exposed web of the first phalanx.
    panels[0] = _finger_panels(_BACK)
    return rings, panels


class PaddleGrip:
    """Each finger keeps its wrapped dimensions and follows its own blade depth."""

    def __init__(self):
        m = _Mesh()
        fingers = []
        for level, width, curl, _ in _UPPER_FINGERS:
            rings, panels = _paddle_rings(level, width, curl)
            fingers.append(rings)
            _sew(m, rings, panels)

        self._rings = np.asarray(fingers)
        self._skin = FingerSkin(m, self._rings)
        self.wrapped = self._skin.rest.reshape(2, -1, 10)

    def vertices(self, reach, flex):
        if not reach:
            return self.wrapped
        rings = self._rings.copy()
        for i, finger in enumerate(rings):
            _paddle_bend(finger, i, reach, float(flex[i]))
        return self._skin.vertices(rings).reshape(self.wrapped.shape)


def paddle_fingers(pull):
    """Both fingertips on the blade, at the same travel."""
    return PaddleGrip().vertices(1, (pull, pull)).reshape(-1, 10)


def _palm(m, *, opened, paddles, knob):
    # Keep the metacarpals in line with the wrist. Only the heel and
    # knuckles round off, leaving a continuous back to the glove.
    rings = []
    # Section of the compressed palm from the thumb web to the finger
    # roots. Coordinates are axial and radial offsets from the rim (mm).
    contact = {
        -40: (-40, -5.5), -32: (-31, -6), -25: (-21, -6.8),
        -20: (-15, -7), -16: (-10.5, -5.2), -12: (-10.5, -0.7),
        -8: (-9.2, 5), -5: (-5, 9.5),
    }
    rim = RIM_RADIUS * 1000
    for x, y, z, width, height, arch in (
        (-76, 18, -29, 12, 12, 0), (-71, 18, -24, 18, 20, 0),
        (-65, 18, -19, 19, 25, 0), (-58, 18, -13, 20, 30, 1),
        (-49, 17, -8, 20.5, 34, 2), (-40, 16, -4, 21, 37, 3),
        (-32, 15, -1, 21, 39, 4), (-25, 15, 0, 20, 40, 5),
        (-20, 15, 0, 18, 40, 5), (-16, 16, 1, 16, 39, 4),
        (-12, 17, 1, 13, 37, 3), (-8, 18, 2, 9, 35, 2), (-5, 20, 3, 5, 30, 0),
    ):
        ring = []
        spread = 5 * max(0, 1 - abs(x + 15) / 18) if knob else 0
        knuckle = min(1, max(0, (x + 54) / 36))
        pad = None if opened or knob else contact.get(x)
        for c, s in _circle(40):
            # Support the two reaching fingers, mainly on the back of the hand.
            level = z + height * s
            reach = 3 if opened or knob else 0
            if paddles:
                reach = 6 * min(1, max(0, (level + 10) / 20))
            offset = reach * knuckle * (0.75 + 0.25 * c)
            # Four shallow knuckles with valleys between finger roots.
            ridge = arch * max(0, c) * (0.34 * cos(radians(19 * (level - 9))) + 0.5 * s)
            px = x - spread
            py = y + offset + width * c * (1 + 0.35 * s * s) + ridge
            if pad and c < 0:
                # Follow the wheel's curve up the palm, fading into the
                # sides of the glove without changing the knuckle line.
                axial, radial = pad
                u = min(1, -1.18 * c)
                weight = u * u * (3 - 2 * u)
                px += weight * (axial - px)
                py += weight * (sqrt((rim + radial) ** 2 - level**2) - rim - py)
            ring.append((px, py, level))
        rings.append(ring)
    _sew(m, rings, [_BACK] * (len(rings) - 1))


def _thumb(m, opened, knob, pinched):
    # Lay the thumb along the inside of the grip with the pad facing
    # the index finger. The last joint flexes forward around the rim.
    path = (
        (-62, 19, -13, 9, 11, _LEATHER),
        (-54, 11, -6, 13, 16, _LEATHER),
        (-48, 3, -1, 15, 17, _LEATHER),
        (-42, -4, 5.5, 14, 16, _LEATHER),
        (-36, -8, 10, 13, 14, _LEATHER),
        (-31, -11.5, 13.5, 12, 13, _LEATHER),
        (-27, -14, 16, 11.4, 12, _PAD),
        (-24, -15.5, 18, 11, 11.5, _PAD),
        (-22, -16.5, 19, 10.4, 10.8, _SEAM),
        (-19, -17.5, 20.5, 10.3, 10.5, _LEATHER),
        (-16, -18, 21.5, 10.1, 10, _LEATHER),
        (-13, -18, 22, 9.8, 9.6, _LEATHER),
        (-10, -18, 22, 9.3, 9, _LEATHER),
        (-7, -18, 21.5, 8, 7.7, _LEATHER),
        (-5, -18.5, 21, 6, 5.8, _LEATHER),
        (-3, -19, 20.5, 3, 3, _LEATHER),
    )
    rings, colours = [], []
    for i, (x, y, z, w, h, cloth) in enumerate(path):
        travel = max(0, i - 3) / (len(path) - 4)
        a = 0.74 - 0.94 * travel
        if opened:
            x += travel
            y -= 9 * travel
            z += 12 * travel
            a += 0.6 * travel
        if knob:
            x += 7 * travel
            y -= 3 * travel
            z -= 5 * travel
        if pinched:
            x += 7 * travel
        rings.append([(x - h * s * sin(a), y + w * c, z + h * s * cos(a)) for c, s in _circle(20)])
        colours.append(cloth)
    _sew(m, rings, colours[1:])


def _finger_pose(finger, opened, pinched, wide):
    level, width, curl, release = finger
    # The index meets the thumb. Let the other fingers fold loosely under it.
    if pinched and level < 28:
        curl += 0.27
    if wide:
        release = 1.13
    return level, width, curl, release if opened else 0


def _glove(m, *, opened, paddles, knob, pinched=False, wide=False):
    fingers = _LOWER_FINGERS if paddles else _UPPER_FINGERS + _LOWER_FINGERS
    for finger in fingers:
        _sew(m, *_finger_rings(*_finger_pose(finger, opened, pinched, wide), knob))
    _palm(m, opened=opened, paddles=paddles, knob=knob)
    _thumb(m, opened, knob, pinched)


def glove_mesh(*, opened=False, paddles=False, knob=False):
    """Right glove in the local tangent frame at the centre of the suede grip."""
    m = _Mesh()
    _glove(m, opened=opened, paddles=paddles, knob=knob)
    return m.finish()


def _tearoff_glove(paddles, *, opened=False, pinched=False):
    m = _Mesh()
    _glove(m, opened=opened, paddles=paddles, knob=False, pinched=pinched, wide=True)
    if paddles:
        # These two fingers sit deeper in the wider paddle knuckles.
        # Match their order in the split meshes used on the wheel.
        for finger in _UPPER_FINGERS:
            _sew(m, *_paddle_rings(*_finger_pose(finger, opened, pinched, True)))
    return m.finish()


def _ease(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


class TearoffGrip:
    """Glove shapes for releasing the rim, pinching the tab and regripping."""

    def __init__(self, rest, paddles):
        self.rest = rest
        self.open_delta = _tearoff_glove(paddles, opened=True) - rest
        self.pinch_delta = _tearoff_glove(paddles, pinched=True) - rest - self.open_delta

    def vertices(self, phase):
        opening = _ease(phase / 0.08) * _ease((1 - phase) / 0.08)
        pinch = _ease((phase - 0.23) / (PINCH - 0.23))
        pinch *= _ease((RELEASE + 0.09 - phase) / 0.09)
        return self.rest + opening * (self.open_delta + pinch * self.pinch_delta)

    def released(self, weight):
        return self.rest + weight * self.open_delta


def sleeve_mesh():
    """Forearm along +X, ending in a ribbed gauntlet at the wrist origin."""
    m = _Mesh()
    rings, colours = [], []
    for x, width, height, fold, cloth in (
        (-201, 41, 39, 1, _CLOTH),
        (-179, 46, 45, 2, _CLOTH),
        (-146, 45, 42, 2, _CLOTH),
        (-118, 42, 40, 1, _CLOTH),
        (-89, 39, 39, 2, _CLOTH),
        (-77, 41, 40, 3, _CLOTH),
        (-60, 37, 35, 1, _CLOTH),
        (-48, 39, 38, 2, _CLOTH),
        (-42, 35, 34, 1, _CLOTH),
        (-41, 36, 35, 0, _SEAM),
        (-37, 36, 35, 0, _IVORY),
        (-35, 35, 35, 0, _SEAM),
        (-32, 35, 34, 0, _TRIM),
        (-30, 34, 34, 0, _SEAM),
        (-18, 30, 30, 0, _CUFF),
        (-16, 29, 29, 0, _SEAM),
        (-14, 29, 29, 0, _PAD),
        (-5, 26, 26, 0, _KNIT),
        (-3, 25, 25, 0, _SEAM),
        (-1, 25, 25, 0, _TRIM),
        (1, 24, 24, 0, _LEATHER),
        (4, 22, 22, 0, _LEATHER),
        (8, 17, 17, 0, _LEATHER),
        (11, 9, 9, 0, _LEATHER),
    ):
        ring, row = [], []
        for j, (c, s) in enumerate(_circle(48)):
            crease = fold * sin(j * 0.785 + x * 0.09)
            ring.append((x + fold * 2 * c, (width + crease) * c, (height + crease) * s))
            if cloth == _CLOTH and 5 <= j <= 10:
                row.append((_IVORY, _SEAM, _TRIM, _TRIM, _SEAM, _IVORY)[j - 5])
            else:
                row.append(cloth)
        rings.append(ring)
        colours.append(row)
    _sew(m, rings, colours[1:])
    return m.finish()


def lever_transform(throw):
    """Top of the right-side lever, pivoting on the selector below the scuttle."""
    lever = rotation(y=0.125 * throw)
    lever[:3, 3] = (0.387, 0.213, 0.50) + 0.113 * lever[:3, 2]
    return lever


def shift_grip(reach, closed, release, knob):
    """Open before leaving the rim and close over the knob on approach."""
    # Both deltas start at the wheel grip. Keep the fingers outstretched
    # through the middle of the reach, including on the return journey.
    t = min(1, 5 * reach, 4 * (1 - reach))
    opened = t * (2 - t)
    if reach < 0.5:
        return closed + release * opened
    return closed + release * opened + knob * (1 - opened)


def _tearoff_hand(hand, cabin, phase, roll, rake):
    # Move the pinch point in the driver's field of view. The same tab lines
    # up on a short viewport and when the eye shifts under cornering loads.
    pull = _ease((phase - PINCH) / (RELEASE - PINCH))
    lift = _ease((phase - 0.065) / (PINCH - 0.065))
    lift *= _ease((0.935 - phase) / (0.935 - RELEASE))
    u, v = 0.15 - 0.135 * pull, 0.24 + 0.03 * pull
    depth = 0.212 + 0.022 * pull
    rays = cabin[[0, 1, 3]]
    target = np.linalg.solve(rays[:, :3], depth * np.array((2 * u - 1, 2 * v - 1, 1)) - rays[:, 3])
    turn = rotation(z=-0.32 * lift, y=rake - 1.16 * lift, x=roll + (-0.65 - roll) * lift)
    turn[:3, 1] *= -1
    goal = target - turn[:3, :3] @ _TEAROFF_CONTACT
    # Withdraw the fingertips behind the rim before raising the glove.
    # The elbow is solved from the new wrist after this translation.
    hand[:3, 3] += lift * (goal - hand[:3, 3]) + 4 * lift * (1 - lift) * np.array((-0.017, -0.010, 0.032))
    hand[:3, :3] = turn[:3, :3]


def arm_pose(
    column, angle, side, reach=0.0, throw=0.0, *,
    paddles=False, chassis="", tearoff=0.0, cabin=None, gesture=None,
):
    """Locate the grip on the wheel and solve the elbow from the seated shoulder."""
    # Feed the rim through the hands near lock, keeping thumbs off the LCD.
    # Keep the fingertips within the fixed blades' arc as the rim slides.
    wheel_angle = angle
    limit, extra = (radians(8), radians(4)) if paddles else (radians(9), radians(5))
    if abs(angle) > limit:
        angle = copysign(limit + extra * tanh((abs(angle) - limit) / extra), angle)
    roll = side * radians(13 if paddles else 14) - angle
    radius, correction = RIM_RADIUS, 0.0
    if chassis:
        # At lock the rim slides through the gloves. Follow the section of
        # the rotating wheel currently under each palm, including its slope.
        at = roll + wheel_angle + (radians(180) if side < 0 else 0)
        radius, correction = rim_frame(WHEELS[chassis], at)
    hand = column @ rotation(x=roll)
    hand[:3, 3] += side * radius * hand[:3, 1]
    if correction:
        hand = hand @ rotation(x=correction)
        roll += correction
    hand[:3, 1] *= side
    shoulder = np.array((0.044, side * 0.125, 0.584))
    if side == 1 and reach:
        # Ease off the rim while the fingers uncurl. Draw the wrist back,
        # then lead with the outer edge of the hand over the shift knob.
        lever = lever_transform(throw)
        t = reach * reach * (3 - 2 * reach)
        travel = lever[:3, 3] - hand[:3, 3]
        # Pass 60 mm above the knob even when starting low on the wheel.
        lift = 0.060 + 0.5 * travel[2]
        hand[:3, 3] += t * travel + 4 * t * (1 - t) * np.array((-0.056 * (1 - t), 0.052 * t, lift))
        rake = atan2(column[0, 2], column[2, 2])
        turn = rotation(z=0.48 * t, y=rake * (1 - t), x=roll * (1 - t) + 0.67 * t)
        hand[:3, :3] = (rotation(y=0.125 * throw * t) @ turn)[:3, :3]
    if side == -1 and 0 < tearoff < 1:
        _tearoff_hand(hand, cabin, tearoff, roll, atan2(column[0, 2], column[2, 2]))
    elif side == -1 and gesture:
        hand = raised_hand(hand, np.array(_WRIST[:3]), gesture, shoulder, 0.39, cockpit=True)
    wrist = (hand @ _WRIST)[:3]
    elbow = _joint(shoulder, wrist, 0.19, 0.20, (0, side * 0.10, -1))
    forward = _unit(wrist - elbow)
    out = _unit((-forward[1], forward[0], 0))
    sleeve = np.eye(4, dtype="f4")
    sleeve[:3, 0] = forward
    sleeve[:3, 1] = np.multiply(out, side)
    sleeve[:3, 2] = np.cross(forward, out)
    sleeve[:3, 3] = wrist
    return hand, sleeve
