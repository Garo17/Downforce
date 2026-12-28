"""Seated DF-89 driver. Tailoring and hand dimensions below are in millimetres."""

from itertools import pairwise
from math import cos, sin, sqrt

import numpy as np

from .car_mesh import _circle, _Mesh, _unit

_SUEDE, _WEBBING, _METAL, _IVORY = 0x222633, 0x131726, 0xC1C9CB, 0xF8F1DB
_PALM, _GAUNTLET = 0x25272E, 0x30323B
_AXIAL, _TILT = _unit((112, 50))
PADDLE_HINGE = (0.032, 0.039)  # Lateral offset and depth in wheel coordinates, in metres.
PADDLE_SWING = 0.20


def _panel_frame(rings, side):
    points = np.asarray(rings) * (0.001, side * 0.001, 0.001)
    across = np.roll(points, -1, axis=-2) - np.roll(points, 1, axis=-2)
    normals = side * np.cross(across, np.gradient(points, axis=-3))
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    return points, normals


class FingerSkin:
    """Keep the same fabric triangles on the moving cockpit and trackside fingers."""

    def __init__(self, mesh, rings, side=1):
        self._side = side
        # The flat ends have no supplied normal. All other panels share
        # smooth samples, even where different fabrics meet along a seam.
        self._caps = np.array([not any(v[3:6]) for v in mesh.vertices[::3]])
        self.rest = mesh.finish()
        points = (rings * (0.001, side * 0.001, 0.001)).astype("f4")
        indices = {tuple(p): i for i, p in enumerate(points.reshape(-1, 3))}
        self._samples = np.array([indices[tuple(p)] for p in self.rest[:, :3]])

    def vertices(self, rings):
        points, normals = _panel_frame(rings, self._side)
        posed = self.rest.copy()
        posed[:, :3] = points.reshape(-1, 3)[self._samples]
        posed[:, 3:6] = normals.reshape(-1, 3)[self._samples]
        triangles = posed.reshape(-1, 3, posed.shape[-1])
        a, b, c = triangles[self._caps, :, :3].transpose(1, 0, 2)
        cap_normals = np.cross(b - a, c - a)
        cap_normals /= np.linalg.norm(cap_normals, axis=1, keepdims=True)
        triangles[self._caps, :, 3:6] = cap_normals[:, None, :]
        return posed


def _sew(m, rings, side, colours):
    """Follow the grain around a bend with smooth normals across panel seams."""
    points, normals = _panel_frame(rings, side)
    for i, (a, b) in enumerate(pairwise(points)):
        u, v = normals[i : i + 2]
        for j, colour in enumerate(colours[i]):
            m.face(
                colour,
                (a[j - 1], a[j], b[j], b[j - 1]),
                0.11,
                (u[j - 1], u[j], v[j], v[j - 1]),
            )
    m.face(colours[0][0], points[0][::-side], 0.11)
    m.face(colours[-1][0], points[-1][::side], 0.11)


def _jacket(m, base, trim):
    # Chest, shoulders and lap recline together. Two edged straps follow
    # the chest contours, converging on the central quick release.
    rings = []
    for x, z, width, belt in (
        (-81, 560, 118, 81),
        (-28, 606, 142, 88),
        (24, 620, 148, 89),
        (80, 603, 143, 80),
        (130, 575, 130, 71),
        (163, 548, 126, 62),
        (191, 513, 126, 51),
        (228, 436, 129, 28),
        (250, 403, 114, 31),
    ):
        half = [
            (3, z),
            (belt - 22, z - 1),
            (belt - 18, z - 2),
            (belt + 18, z - 6),
            (belt + 22, z - 7),
            (width, z - 36),
            (width, 322),
        ]
        rings.append([(x, s * y, h) for s in (1, -1) for y, h in half[::-s]])
    panels = [base, _WEBBING, trim, _WEBBING, _SUEDE, _SUEDE]
    _sew(m, rings, 1, [[base, *reversed(panels), _WEBBING, *panels]] * (len(rings) - 1))
    # The ribbed collar rises into the balaclava under the back of the helmet.
    collar = [
        [(39 + r * c, r * t, z - 19 * c) for c, t in _circle(12)]
        for z, r in ((577, 76), (609, 76), (615, 73), (623, 69), (666, 66))
    ]
    _sew(m, collar, 1, [[cloth] * 12 for cloth in (base, trim, _SUEDE, _IVORY)])
    # Two sliding adjusters and the red release lever.
    for s in (-1, 1):
        for x, y, z in ((133, 70, 573), (153, 65, 557)):
            m.rod(
                (x / 1000, s * (y - 23) / 1000, z / 1000),
                (x / 1000, s * (y + 23) / 1000, (z - 8) / 1000),
                0.004,
                _METAL,
                caps=True,
            )
    m.rod((0.215, 0, 0.428), (0.244, 0, 0.443), 0.034, _WEBBING, n=10, caps=True)
    m.rod((0.242, 0, 0.443), (0.249, 0, 0.446), 0.023, _METAL, n=8, caps=True)
    m.box((0.251, 0, 0.449), (0.012, 0.044, 0.014), 0xD3261C)


def _wheel_point(depth, y, height):
    return (370 + _AXIAL * depth - _TILT * height, y, 577 + _TILT * depth + _AXIAL * height)


def _glove_colours(trim):
    # A faint team tint on the back of the glove leaves the grip panels dark.
    back = sum(
        ((6 * (_GAUNTLET >> shift & 255) + (trim >> shift & 255)) // 7) << shift
        for shift in (16, 8, 0)
    )
    return [back] * 3 + [_PALM] * 5 + [back] * 2


def _sleeve_panels(base, trim):
    # One continuous sleeve, gathered at the elbow and tucked into the
    # gauntlet. Rake each section to follow the bend up to the steering rim.
    rings, colours = [], []
    for x, y, z, width, height, rake, cloth, piping in (
        (-54, 113, 536, 22, 28, 12, base, base),
        (-25, 121, 554, 48, 56, 12, base, trim),
        (9, 128, 556, 57, 66, 18, base, trim),
        (54, 132, 544, 57, 62, 29, base, trim),
        (87, 136, 519, 54, 56, 34, base, trim),
        (95, 136, 514, 54, 55, 34, trim, trim),
        (132, 141, 481, 52, 45, 29, base, trim),
        (163, 141, 466, 49, 39, 14, base, trim),
        (189, 142, 455, 54, 46, 2, base, trim),
        (212, 141, 457, 51, 42, -10, base, trim),
        (234, 139, 469, 53, 45, -21, base, trim),
        (255, 136, 489, 46, 38, -29, base, trim),
        (267, 135, 499, 45, 38, -31, base, trim),
        (272, 134, 504, 46, 39, -31, _PALM, _PALM),
        (280, 133, 512, 44, 37, -30, _GAUNTLET, trim),
        (298, 130, 532, 36, 31, -27, _GAUNTLET, _GAUNTLET),
    ):
        rings.append([(x + rake * t, y + width * c, z + height * t) for c, t in _circle(10)])
        if len(rings) > 1:
            colours.append([cloth, cloth, piping] + [cloth] * 7)
    # The gauntlet narrows around the wrist before spreading into a single
    # palm and knuckle panel on the driver's side of the rim.
    panels = _glove_colours(trim)
    for depth, y, height, width, span in (
        (-65, 129, -14, 25, 22),
        (-52, 129, -6, 23, 25),
        (-39, 132, 1, 21, 32),
        (-29, 135, 5, 17, 38),
        (-18, 136, 7, 12, 36),
        (-11, 136, 7, 7, 29),
    ):
        rings.append([_wheel_point(depth, y + width * c, height + span * t) for c, t in _circle(10)])
        colours.append(panels)
    return np.asarray(rings), colours


# Knuckle height and width, then how far each finger curls, drops and rolls.
_GRIP_FINGERS = ((1, 10.2, 2.93, 4, 0.07), (-18, 9.3, 2.43, 8, 0.16))
_PADDLE_FINGERS = ((40, 10.5, 3.02, 3, -0.12), (20, 10.8, 3.14, 4, -0.03))

# Flat back and grip surfaces with bevels where the two fabrics meet.
_FINGER_SECTION = (
    (1.00, -0.49), (1.00, 0.49), (0.76, 0.83), (0.33, 1.00),
    (-0.32, 1.00), (-0.77, 0.83), (-1.00, 0.49), (-1.00, -0.49),
    (-0.77, -0.83), (-0.32, -1.00), (0.33, -1.00), (0.76, -0.83),
)


def _finger_rings(level, width, wrap, drop, roll):
    # Bed each finger into the knuckle panel. The middle joint takes the
    # tightest turn, then a slimmer distal section closes around the rim.
    rings = []
    for fraction, centre, thickness, span in (
        (-0.34, 27, 9.2, 1.10),
        (-0.16, 26, 9.5, 1.00),
        (0.08, 23, 7.1, 0.94),
        (0.30, 22, 5.8, 0.85),
        (0.42, 22, 6.4, 0.82),
        (0.52, 22, 7.1, 0.85),
        (0.63, 21, 5.3, 0.73),
        (0.75, 21, 4.6, 0.69),
        (0.88, 22, 4.6, 0.67),
        (0.96, 22, 3.2, 0.57),
        (1.00, 22, 1.6, 0.36),
    ):
        extension = max(0, fraction)
        height = level - drop * extension**1.5
        rotation = extension * roll
        ring = []
        for across, t in _FINGER_SECTION:
            angle = fraction * wrap + rotation * t
            r = centre + thickness * across
            h = height + width * span * t
            ring.append((sqrt(125**2 - h**2) + r * cos(angle), h, r * sin(angle)))
        rings.append(ring)
    return np.asarray(rings)


def _wheel_finger_points(rings):
    y, height, depth = np.moveaxis(rings, -1, 0)
    return np.stack(_wheel_point(depth, y, height), axis=-1)


def _fingers(m, side, trim, fingers):
    back = _glove_colours(trim)[0]
    edge = sum(
        ((3 * (back >> shift & 255) + (_PALM >> shift & 255)) // 4) << shift
        for shift in (16, 8, 0)
    )
    panels = [edge, back, edge, _GAUNTLET] + [_PALM] * 7 + [_GAUNTLET]
    for finger in fingers:
        rings = _wheel_finger_points(_finger_rings(*finger))
        _sew(m, rings, side, [panels] * (len(rings) - 1))


def _thumb(m, side):
    # The broad thenar pad blends into the palm, then the thumb turns around
    # the top inside corner with its pad angled towards the rim.
    rings = [
        [
            _wheel_point(depth - thickness * t, y + width * c, height + rake * t)
            for c, t in _circle(10)
        ]
        for depth, y, height, width, thickness, rake in (
            (-48, 119, -1, 13, 12, 2),
            (-42, 113, 12, 13, 12, 4),
            (-36, 110, 24, 11, 11, 6),
            (-28, 110, 34, 10, 9, 7),
            (-20, 112, 41, 8, 7, 8),
            (-15, 113, 44, 5, 4, 5),
            (-13, 113, 45, 1.5, 1.3, 1.5),
        )
    ]
    _sew(m, rings, side, [[_GAUNTLET] * 4 + [_PALM] * 6] * (len(rings) - 1))


def arm(m, side, base, trim):
    rings, colours = _sleeve_panels(base, trim)
    _sew(m, rings, side, colours)
    _glove(m, side, trim)


def _glove(m, side, trim):
    _thumb(m, side)
    _fingers(m, side, trim, _GRIP_FINGERS)
    # Keep the moving index and middle fingers at the end of the arm mesh.
    _fingers(m, side, trim, _PADDLE_FINGERS)


def suit(m, base, trim, *, include_arms=True):
    _jacket(m, base, trim)
    # The lap is in shade under the scuttle. Continue the trouser legs from
    # below the buckle into the footwell, clearing the bottom of the wheel.
    legs = [
        [(x, 70 + width * c, 358 + height * t) for c, t in _circle(8)]
        for x, width, height in ((220, 74, 40), (286, 76, 53), (393, 69, 66), (467, 65, 64))
    ]
    shaded = (base >> 1) & 0x7F7F7F
    for side in (-1, 1):
        _sew(m, legs, side, [[_SUEDE, shaded, shaded, shaded, _SUEDE, base, base, base]] * 3)
        if include_arms:
            arm(m, side, base, trim)


def _lever_pose(rest, throw):
    # The shoulder stays sewn to the jacket. As the wrist drops to the
    # shifter, ease the elbow inward to clear the padded cockpit edge.
    position, normal = rest[:, :3], rest[:, 3:6]
    along = np.clip((position[:, 0] - 0.023) / 0.290, 0, 1)
    weight = along**2 * (3 - 2 * along)
    slope = 6 * along * (1 - along) / 0.290
    wheel_grip = np.array((0.370, 0.125, 0.577), dtype="f4")
    lever_grip = np.array((0.310 + throw * 0.024, 0.148, 0.490), dtype="f4")
    c, s = cos(0.43), sin(0.43)
    pitch = np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)), dtype="f4")
    tuck = 0.120
    delta = (position - wheel_grip) @ pitch.T + lever_grip - position
    delta[:, 1] -= tuck * (1 - weight)

    # Transform normals with the inverse transpose of the bend at each vertex.
    identity = np.eye(3, dtype="f4")
    bend = identity + weight[:, None, None] * (pitch - identity)
    bend[:, :, 0] += slope[:, None] * delta
    bend[:, 1, 0] += slope * weight * tuck
    facing = np.linalg.solve(bend.transpose(0, 2, 1), normal[..., None])[..., 0]
    facing /= np.linalg.norm(facing, axis=1, keepdims=True)
    return np.column_stack((position + weight[:, None] * delta, facing))


def _blend_mesh(rest, delta, amount):
    posed = rest.copy()
    posed[:, :6] += amount * delta
    normal = posed[:, 3:6]
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    return posed


# Rotations of the sections between glove rings, relative to the stock grip.
# The anchors at the palm stay put. Open at the knuckles, then unwind the
# middle and distal joints to lay the pads on the far side of the blade.
_OPEN_FINGERS = np.deg2rad((0, 0, -50, -50, -50, -50, -50, -50, -50, -50))
_REACH_CURL = np.deg2rad((0, 0, 0, 0, 0, 6, 12, 12, 12, 12))
_READY_FINGERS = np.deg2rad(
    (0, 0, -16, -24, -32, -36, -45, -59, -82, -92)
) + np.deg2rad(((0,) * 10, (0, 0) + (-0.25,) * 8))
_SQUEEZE_FINGERS = np.deg2rad((0, 0, 5, 12, 18, 22, 22, 20, 14, 8))


def _turn_finger_sections(sections, angle):
    y, height, depth = np.moveaxis(sections, -1, 0)
    co, si = np.cos(angle), np.sin(angle)
    return np.stack((y * co - depth * si, height, depth * co + y * si), axis=-1)


class PaddleFingers:
    """Open the index and middle fingers from the rim and squeeze the blade."""

    def __init__(self, side, trim):
        rings = np.array([_finger_rings(*finger) for finger in _PADDLE_FINGERS])
        centres = rings.mean(axis=-2)
        self._anchor = centres[:, :1]
        self._links = np.diff(centres, axis=1)
        self._sections = rings - centres[:, :, None, :]

        m = _Mesh()
        _fingers(m, side, trim, _PADDLE_FINGERS)
        self._skin = FingerSkin(m, _wheel_finger_points(rings), side)
        self.rest = self._skin.rest

    def vertices(self, reach, pull):
        if not (reach or pull):
            return self.rest
        if pull:
            angle = _READY_FINGERS + pull * _SQUEEZE_FINGERS
        else:
            angle = reach * _READY_FINGERS
            angle += 4 * reach * (1 - reach) * (_OPEN_FINGERS - 0.5 * _READY_FINGERS)
            # Keep the pads curled just long enough to clear the outer edge.
            first_half = 2 * reach
            lift = 4 * first_half * max(0, 1 - first_half)
            angle += lift**2 * _REACH_CURL

        links = _turn_finger_sections(self._links, angle)
        centres = np.concatenate(
            (self._anchor, self._anchor + np.cumsum(links, axis=1)), axis=1
        )
        # Rotate each glove cross section between its two neighbouring links.
        section_angle = np.concatenate(
            (angle[:, :1], (angle[:, :-1] + angle[:, 1:]) * 0.5, angle[:, -1:]), axis=1
        )
        rings = centres[:, :, None, :] + _turn_finger_sections(
            self._sections, section_angle[..., None]
        )
        return self._skin.vertices(_wheel_finger_points(rings))


class ShiftArm:
    """Blend the stock arm from the wheel to either end of the gear lever's throw."""

    def __init__(self, base, trim):
        m = _Mesh()
        arm(m, 1, base, trim)
        self.rest = m.finish()
        back, forward = (_lever_pose(self.rest, throw) for throw in (-1, 1))
        self._reach = (forward + back) * 0.5 - self.rest[:, :6]
        self._throw = (forward - back) * 0.5

    def vertices(self, reach, throw):
        if not reach:
            return self.rest
        return _blend_mesh(self.rest, self._reach + throw * self._throw, reach)


class TearoffArm:
    """A two-link left arm, with the loose sleeve skinned around the elbow."""

    def __init__(self, base, trim):
        from .visor_hand import arm_frame

        m = _Mesh()
        rings, colours = _sleeve_panels(base, trim)
        _sew(m, rings, -1, colours)
        self._skin = FingerSkin(m, rings, -1)
        glove = _Mesh()
        _glove(glove, -1, trim)
        self._glove = glove.finish()
        self.rest = np.concatenate((self._skin.rest, self._glove))
        self.rest.setflags(write=False)

        self._scale = np.array((0.001, -0.001, 0.001))
        self._rings = rings * self._scale
        self._shoulder, self._elbow, self._wrist = self._rings[[2, 8, 16]].mean(axis=1)
        a, b, c = self._shoulder, self._elbow, self._wrist
        self._lengths = np.linalg.norm(b - a), np.linalg.norm(c - b)
        self._upper = arm_frame(a, b)[:3, :3].T
        self._forearm = arm_frame(b, c)[:3, :3].T
        # Between the thumb and the first finger in the stock glove.
        self._pad = np.array((0.349, -0.105, 0.612))

        section = np.arange(len(rings))[:, None, None]
        self._shoulder_weight = np.minimum(section / 2, 1)
        self._elbow_weight = np.clip((section - 6) / 4, 0, 1)
        self._cuff_weight = np.clip((section - 15) / 2, 0, 1)

    def vertices(self, phase, contact, *, gesture=None):
        if gesture is None and not 0 < phase < 1:
            return self.rest
        from .crew_rig import _joint
        from .driver_gestures import raised_hand
        from .visor_hand import arm_frame, tearoff_hand

        a, b, c = self._shoulder, self._elbow, self._wrist
        if gesture is None:
            hand = tearoff_hand(np.eye(4), self._pad, contact, phase)
        else:
            hand = raised_hand(np.eye(4), c, gesture, a, sum(self._lengths))
        wrist = hand[:3, :3] @ c + hand[:3, 3]
        lift = min(1, max(0, (wrist[2] - c[2]) / 0.095))
        pole = b - a + lift * np.array((-0.03, -0.17, 0.035))
        elbow = np.asarray(_joint(a, wrist, *self._lengths, pole))
        upper = arm_frame(a, elbow)[:3, :3] @ self._upper
        forearm = arm_frame(elbow, wrist)[:3, :3] @ self._forearm

        shoulder_rings = (self._rings - a) @ upper.T + a
        shoulder_rings = self._rings + self._shoulder_weight * (shoulder_rings - self._rings)
        elbow_rings = (self._rings - b) @ forearm.T + elbow
        rings = shoulder_rings + self._elbow_weight * (elbow_rings - shoulder_rings)
        glove_rings = self._rings @ hand[:3, :3].T + hand[:3, 3]
        rings += self._cuff_weight * (glove_rings - rings)
        sleeve = self._skin.vertices(rings / self._scale)

        glove = self._glove.copy()
        glove[:, :3] = glove[:, :3] @ hand[:3, :3].T + hand[:3, 3]
        glove[:, 3:6] = glove[:, 3:6] @ hand[:3, :3].T
        return np.concatenate((sleeve, glove))
