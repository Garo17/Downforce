"""SIGMA's seated arm and hair rig, in DF-89 body coordinates."""

from math import copysign, cos, hypot, radians, sin, tanh

import numpy as np

from .crew_rig import _joint
from .driver_1989_mesh import wheel_turn
from .driver_gestures import raised_hand
from .scene3d import rotation
from .visor_hand import SIGMA_TAB, arm_frame, tearoff_contact, tearoff_hand

_RIGHT_GRIP = np.array((0.370, 0.125, 0.577))
_SHIFT_GRIP = np.array((0.304, 0.147, 0.525))
_SHIFT_TRAVEL = np.array((0.022, 0, 0))
_SHIFT_ELBOW = np.array((0, 0.025, -0.120))
_LEFT_PAD = np.array((0.387, -0.116, 0.603))


def _shift_grip(grip, angle, reach, throw):
    rim = grip[:3, :3] @ _RIGHT_GRIP + grip[:3, 3]
    knob = _SHIFT_GRIP + _SHIFT_TRAVEL * throw
    contact = rim + reach * (knob - rim)
    # Pull back from the rim before dropping the glove into the tub.
    contact[0] -= 0.18 * reach * (1 - reach)
    hand = rotation(z=0.32 * reach, y=0.26 * reach) @ wheel_turn(angle * (1 - reach))
    hand[:3, 3] = contact - hand[:3, :3] @ _RIGHT_GRIP
    return hand


class DriverRig:
    def __init__(self, model):
        self.names = model["names"].tolist()
        self.rest = dict(zip(self.names, model["pivots"].astype(float), strict=True))
        self.arms = []
        for side, suffix in ((-1, ".L"), (1, ".R")):
            names = ("upper_arm" + suffix, "forearm" + suffix, "hand" + suffix)
            a, b, c = (self.rest[name] for name in names)
            lengths = hypot(*(b - a)), hypot(*(c - b))
            self.arms.append((side, names, lengths, arm_frame(a, b).T, arm_frame(b, c).T))

    def _arms(self, bones, angle, shift_reach, shift_throw, tearoff, tearoff_grip, gesture):
        # At parking lock feed the rim through the palms before the wrists
        # would cross. Through ordinary corners the fingers track it exactly.
        limit, extra = radians(52), radians(16)
        if abs(angle) > limit:
            angle = copysign(limit + extra * tanh((abs(angle) - limit) / extra), angle)
        grip = wheel_turn(angle)
        for side, (upper, lower, hand), lengths, arm_bind, forearm_bind in self.arms:
            if not (angle or ((tearoff or gesture) if side < 0 else shift_reach)):
                continue
            a, b, c = self.rest[upper], self.rest[lower], self.rest[hand]
            glove = grip
            pole = b - a
            # The low arm reaches forward slightly as the wheel tips away.
            reach = 1 - cos(max(0, side * angle))
            if side > 0 and shift_reach:
                glove = _shift_grip(grip, angle, shift_reach, shift_throw)
                reach *= 1 - shift_reach
                pole += shift_reach * (_SHIFT_ELBOW - pole)
            if side < 0 and tearoff:
                contact = tearoff_contact(SIGMA_TAB, tearoff) if tearoff_grip is None else tearoff_grip
                glove = tearoff_hand(grip, _LEFT_PAD, contact, tearoff)
                lift = min(1, max(0, (glove[2, :3] @ c + glove[2, 3] - c[2]) / 0.10))
                pole += lift * np.array((-0.04, -0.16, 0.04))
                reach *= 1 - lift
            elif side < 0 and gesture:
                glove = raised_hand(grip, c, gesture, a, sum(lengths))
                pole += gesture.weight * np.array((-0.04, -0.16, 0.04))
                reach *= 1 - gesture.weight
            shoulder = a + np.array((0.050, 0, -0.024)) * reach
            wrist = glove[:3, :3] @ c + glove[:3, 3]
            elbow = np.asarray(_joint(shoulder, wrist, *lengths, pole))
            bones[hand] = glove
            bones[upper] = arm_frame(shoulder, elbow) @ arm_bind
            bones[lower] = arm_frame(elbow, wrist) @ forearm_bind
            for name, target in ((upper, shoulder), (lower, elbow)):
                m = bones[name]
                m[:3, 3] = target - m[:3, :3] @ self.rest[name]

    def _wind(self, bones, speed, t):
        # Air pressure rises with speed squared. Limit the sweep once the
        # loose ends stream behind her, leaving room for individual gusts.
        pressure = speed * speed
        wind = pressure / (pressure + 26**2)
        gust = wind * (1 + 0.08 * sin(12.4 * t) + 0.05 * sin(29.1 * t))

        def bend(name, pitch, flare=0, lift=0):
            pivot = self.rest[name]
            m = rotation(y=pitch, x=flare)
            m[:3, 3] = pivot - m[:3, :3] @ pivot
            m[2, 3] += lift
            bones[name] = m

        for side, suffix in ((-1, ".L"), (1, ".R")):
            ripple = wind * sin(34 * t + side * 1.2)
            flutter = wind * sin(46 * t - side * 0.8)
            bend(
                "hair.bob" + suffix,
                0.89 * gust + 0.11 * ripple,
                side * (0.29 * gust + 0.09 * flutter),
            )
            bend(
                "hair.lock" + suffix,
                0.82 * gust + 0.13 * flutter,
                side * (0.46 * gust + 0.09 * ripple),
            )
        # Lift the ends over the headrest as they sweep back.
        bend(
            "hair.nape",
            0.71 * gust + 0.08 * wind * sin(37 * t),
            0.12 * wind * sin(22 * t),
            0.021 * gust,
        )
        # The short fringe lifts off the eyes. The loops above the crown
        # point upwards, so bend them in the opposite sense to the long locks.
        bend(
            "hair.fringe",
            -0.11 * wind,
            0.14 * gust,
            0.024 * gust + 0.004 * wind * sin(41 * t),
        )
        bend("hair.crown.01", -1.05 * gust, 0.24 * wind * sin(39 * t))
        bend("hair.crown.02", -0.58 * gust, 0.22 * wind * sin(32 * t))

    def pose(
        self, angle, speed, elapsed, *, shift_reach=0.0, shift_throw=0.0, tearoff=0.0,
        tearoff_grip=None, gesture=None,
    ):
        """Local transforms relative to the baked idle pose, in asset order."""
        bones = {}
        if angle or shift_reach or tearoff or gesture:
            self._arms(bones, angle, shift_reach, shift_throw, tearoff, tearoff_grip, gesture)
        if speed > 0:
            self._wind(bones, speed, elapsed)
        fixed = np.eye(4, dtype="f4")
        return np.array([bones.get(name, fixed) for name in self.names])
