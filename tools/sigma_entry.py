"""Choreography for Taking the wheel, measured in the DF-89's body frame.

All distances are metres. A pose is a set of absolute skin transforms from
the original bind, in the same order as the source Blender armature.
"""

from functools import lru_cache
from math import cos, pi, radians, sin, sqrt

import numpy as np

DURATION = 12.5
STEP = 0.44
END = 10 * STEP
STRIDE = 0.475
WALK = -34
V = np.array


def unit(a):
    return a / max(np.linalg.norm(a), 1e-8)


def rx(x):
    c, s = cos(radians(x)), sin(radians(x))
    return V(((1.0, 0, 0), (0, c, -s), (0, s, c)))


def ry(x):
    c, s = cos(radians(x)), sin(radians(x))
    return V(((c, 0, s), (0, 1.0, 0), (-s, 0, c)))


def rz(x):
    c, s = cos(radians(x)), sin(radians(x))
    return V(((c, -s, 0), (s, c, 0), (0, 0, 1.0)))


def mix(a, b, k):
    return a + (b - a) * k


def ease(t, a, b):
    q = min(1, max(0, (t - a) / (b - a)))
    return q * q * (3 - 2 * q)


@lru_cache(40)
def _spline(rows):
    keys = np.array(rows, dtype=float)
    t, v = keys[:, 0], keys[:, 1:]
    slopes = np.diff(v, axis=0) / np.diff(t)[:, None]
    m = np.zeros_like(v)
    p, q = slopes[:-1], slopes[1:]
    m[1:-1] = np.where(p * q > 0, 2 * p * q / np.where(p * q > 0, p + q, 1), 0.0)
    return t, v, m


def curve(t, rows):
    """Cubic Hermite with monotone tangents, constant through holds."""
    times, values, tangent = _spline(rows)
    i = times.searchsorted(t)
    if i == 0 or i == len(times):
        return values[-1 if i else 0].copy()
    span = times[i] - times[i - 1]
    u = (t - times[i - 1]) / span
    return mix(values[i - 1], values[i], u * u * (3 - 2 * u)) + span * u * (1 - u) * (
        (1 - u) * tangent[i - 1] - u * tangent[i]
    )


def aim(a, b):
    """Shortest rotation between two directions."""
    a, b = unit(a), unit(b)
    x, y, z = np.cross(a, b)
    s = V(((0, -z, y), (z, 0, -x), (-y, x, 0)))
    return np.eye(3) + s + s @ s / max(1e-7, 1 + a @ b)


F, S, _ = rz(WALK).T
LAST = V((0.025, 0.91, 0.002))
LINE = LAST - S * 0.071


def print_at(i):
    side = 1 if i % 2 == 0 else -1
    d = (i - 10) * STRIDE + 0.065 * (i == 9)
    return LINE + F * d + S * (side * 0.071)


def step(t, side):
    """A stride rolls off its toe before the opposite boot touches down."""
    n = t / STEP
    k = int(np.floor((n + (side < 0)) * 0.5)) * 2 - (side < 0)
    q = n - k
    foot = print_at(k)
    yaw = WALK + side * 4
    pitch = -8 * (1 - ease(q, 0, 0.18)) if k < 9 else 0
    if k < 9:
        a = ease(q, 0.77, 1.17)
        b = ease(q, 1.17, 1.86)
        u = ease(q, 1.0, 2.0)
        foot = mix(foot, print_at(k + 2), u)
        pitch += 31 * a - (39 if k + 2 < 9 else 31) * b
        foot[2] += 0.048 * sin(pi * max(0, q - 1)) ** 1.6
        foot += S * side * 0.015 * sin(pi * u)
        # Start the forward sweep with the knee. Carry the heel behind it.
        foot -= F * 0.027 * sin(2 * pi * u)
    return V((*foot, yaw, pitch))


# Heel reference under the shin. Positive pitch rolls onto the toe.
LEFT = (
    (4.33, *print_at(9), -38, 0),
    (4.62, -0.31, 1.015, 0.04, -38, 18),
    (4.94, -0.148, 0.733, 0.407, -25, 21),
    (5.12, -0.054, 0.552, 0.461, -13, 5),
    (5.29, -0.032, 0.425, 0.422, -7, 0),
    (6.13, -0.032, 0.425, 0.422, -7, 0),
    (6.36, -0.027, 0.397, 0.486, -10, 12),
    (6.62, 0.033, 0.235, 0.665, -7, 5),
    (6.81, 0.070, 0.061, 0.633, -4, 0),
    (7.06, 0.081, -0.064, 0.357, -2, 4),
    (7.23, 0.086, -0.076, 0.261, 0, 0),
    (8.40, 0.086, -0.076, 0.261, 0, 0),
    (8.65, 0.156, -0.076, 0.262, 0, 1),
    (8.94, 0.284, -0.076, 0.251, 0, 2),
    (9.24, 0.490, -0.076, 0.146, 0, -13),
    (9.63, 0.732, -0.076, 0.117, 0, -38),
)
RIGHT = (
    (5.28, *LAST, -30, 0),
    (5.53, 0.017, 0.914, 0.012, -31, 28),
    (5.77, -0.085, 0.83, 0.27, -19, 26),
    (5.94, -0.086, 0.682, 0.453, -5, 10),
    (6.115, -0.063, 0.568, 0.422, 3, 0),
    (7.16, -0.063, 0.568, 0.422, 3, 0),
    (7.38, -0.078, 0.544, 0.461, 0, 25),
    (7.67, -0.024, 0.396, 0.623, 3, 17),
    (7.88, 0.035, 0.256, 0.686, 1, 8),
    (8.085, 0.075, 0.107, 0.535, 0, 3),
    (8.31, 0.078, 0.073, 0.261, 0, 0),
    (8.48, 0.078, 0.073, 0.261, 0, 0),
    (8.75, 0.147, 0.073, 0.262, 0, 0),
    (9.04, 0.292, 0.073, 0.244, 0, 2),
    (9.34, 0.508, 0.073, 0.128, 0, -14),
    (9.67, 0.736, 0.073, 0.117, 0, -38),
)


def shoes(t, s):
    q = (
        step(t, s)
        if t <= (END if s > 0 else END - STEP)
        else curve(t, RIGHT if s > 0 else LEFT)
    )
    x, y, z, yaw, pitch = q
    rot = rz(yaw) @ ry(pitch)
    edge = V((0.134 if pitch > 0 else -0.058, 0, 0))
    ankle = V((x, y, z)) + rz(yaw) @ edge + rot @ (V((-0.012, 0, 0.1753)) - edge)
    return ankle, rot, yaw


# Pelvis, turn, forward inclination, lean to driver's right.
BLOCK = (
    (3.48, -0.997, 1.52, 0.71, -34, 4, 0),
    (3.96, -0.52, 1.19, 0.70, -34, 4, 0),
    (4.17, -0.275, 1.06, 0.722, -36, 5, -2),
    (4.43, -0.114, 0.977, 0.723, -32, 7, -2),
    (4.62, -0.061, 0.925, 0.70, -34, 17, -5),
    (4.93, -0.022, 0.828, 0.710, -32, 27, 0),
    (5.30, -0.018, 0.732, 0.679, -27, 35, -3),
    (5.45, -0.030, 0.64, 0.735, -24, 36, -2),
    (5.80, -0.055, 0.490, 0.985, -13, 23, 0),
    (6.07, -0.045, 0.487, 1.132, -5, 10, 0),
    (6.30, -0.044, 0.488, 1.119, -4, 14, 2),
    (6.62, -0.049, 0.425, 1.074, -7, 23, 0),
    (6.84, -0.020, 0.346, 1.016, -6, 28, -2),
    (7.21, 0.041, 0.210, 0.888, -5, 39, -3),
    (7.48, 0.047, 0.030, 0.916, 2, 36, -4),
    (7.8, 0.047, -0.014, 0.926, 5, 28, 0),
    (8.1, 0.063, -0.014, 0.976, 0, 23, 1),
    (8.36, 0.061, -0.005, 0.959, 0, 27, -1),
    (8.55, 0.056, 0, 0.882, 0, 32, 0),
    (8.85, 0.031, 0, 0.662, 0, 39, 0),
    (9.13, 0.045, 0, 0.478, 0, 32, 0),
    (9.37, 0.088, 0, 0.368, 0, 16, 0),
    (9.58, 0.149, 0, 0.309, 0, -5, 0),
    (9.67, 0.148, 0, 0.314, 0, -3, 0),
    (10.12, 0.149, 0, 0.313, 0, 19, 0),
    (10.25, 0.149, 0, 0.313, 0, 19, 0),
    (10.65, 0.149, 0, 0.312, 0, -8, 0),
    (10.94, 0.149, 0, 0.312, 0, -19, 0),
    (11.67, 0.149, 0, 0.312, 0, -18, 0),
    (12.50, 0.149, 0, 0.312, 0, -19, 0),
)


def body(t):
    phase = pi * t / STEP
    walk = 1 - ease(t, 3.52, 4.31)
    base = LINE + F * ((t / STEP - 10.5) * STRIDE) + S * 0.026 * sin(phase + 0.25)
    base[2] = 0.723 - 0.021 * cos(phase * 2 - 0.32)
    stride = cos(phase - 0.12) * walk
    hip, turn, lean, roll = np.split(curve(t, BLOCK), (3, 4, 5))
    hip = mix(hip, base, walk)
    yaw = mix(turn[0], WALK, walk)
    bend = mix(lean[0], 4, walk)
    roll = roll[0] + walk * 2.4 * sin(phase - 0.1)
    # Keep both boots anchored during the transfer of weight.
    root = rz(yaw - 5 * stride) @ ry(bend * 0.65 - 6 * ease(t, 9.21, 9.65)) @ rx(roll)
    legs = []
    for s in (-1, 1):
        ankle, r, h = shoes(t, s)
        offset = root @ V((-0.0015, 0.0584 * s, 0.0117))
        d = hip + offset - ankle
        limit = ankle[2] - offset[2] + sqrt(max(0.01, 0.587**2 - d[0] ** 2 - d[1] ** 2))
        hip[2] = min(hip[2], limit) - max(0, 0.016 - abs(hip[2] - limit)) ** 2 / 0.064
        legs.append((s, ankle, r, h))
    return hip, root, legs, yaw, bend, roll, stride, walk


def expression(t):
    blink = sum(
        ease(t, m, m + 0.065) - ease(t, m + 0.088, m + 0.193)
        for m in (0.66, 3.24, 5.47, 7.95, 9.60, 11.84)
    )
    glance = ease(t, 10.74, 11.21) - ease(t, 11.66, 12.07)
    return V(
        (
            blink,
            blink,
            -0.16 * glance,
            0.08 - 0.24 * ease(t, 2.48, 4.47) + 0.26 * ease(t, 10.12, 10.55),
            0.61 * (ease(t, 10.92, 11.39) - ease(t, 11.75, 12.36)),
            0.27 * glance,
        )
    )


def two_link(a, b, l, m, pole):
    d = b - a
    axis = unit(d)
    limit = l + m - 0.00001
    distance = max(abs(l - m) + 1e-5, np.linalg.norm(d))
    width = min(limit, distance)
    if l < 0.22:
        width -= max(0, 0.013 - abs(distance - limit)) ** 2 / 0.052
    along = (width * width + l * l - m * m) / (2 * width)
    elbow = (
        a
        + axis * along
        + unit(pole - axis * (pole @ axis)) * sqrt(max(0, l * l - along * along))
    )
    return elbow, a + axis * width


def pose(data, t):
    piv = data["pivots"]
    parents = data["parent"]
    names = data["names"]
    idx = {k: i for i, k in enumerate(names)}
    skin = np.tile(np.eye(4), (len(names), 1, 1))
    set_bones = set()

    def orig(name):
        return piv[idx[name]]

    def base(name):
        i = idx[name]
        m = skin[parents[i]]
        return m[:3, :3] @ piv[i] + m[:3, 3]

    def put(name, r, at=None):
        i = idx[name]
        set_bones.add(i)
        skin[i, :3, :3] = r
        skin[i, :3, 3] = (base(name) if at is None else at) - r @ piv[i]

    hip, root, legs, yaw, bend, roll, stride, walk = body(t)
    phase = pi * t / STEP
    breathe = 0.75 * sin(t * 3.6)
    put("root", rz(yaw), hip - rz(yaw) @ orig("hips"))
    put("hips", root, hip)
    put("spine", rz(yaw + stride) @ ry(1.13 * bend + 0.25 * breathe) @ rx(-roll * 0.36))
    chest = rz(yaw + stride * 6.4) @ ry(bend * 1.16 + breathe) @ rx(-roll * 0.74)
    put("chest", chest)
    # Spot the cockpit, check the foot placement, then acknowledge the crew.
    look, tilt, cant = curve(
        t,
        (
            (0, 11, 3, 0),
            (0.56, 10, 2, 1),
            (1.56, 2, 6, 0),
            (3.02, -3, 9, 1),
            (4.58, -21, 32, -4),
            (5.4, -22, 40, 1),
            (6.04, -19, 27, 2),
            (6.9, -19, 45, -3),
            (7.35, -10, 38, 0),
            (7.91, 8, 38, 1),
            (8.57, 0, 45, 0),
            (9.25, 0, 35, 0),
            (9.72, 1, 14, 0),
            (10.23, -1, 26, 0),
            (10.74, 2, 15, -1),
            (11.16, 25, -3, -5),
            (11.54, 26, 1, -4),
            (11.73, 23, -2, -3),
            (12.27, 0, 4, 0),
            (12.5, -1, 3, 0),
        ),
    )
    heading = yaw + look + 0.81 * stride
    head = (
        rz(heading) @ ry(tilt + breathe + walk * 1.1 * cos(phase * 2 - 0.75)) @ rx(cant)
    )
    put("neck", rz(yaw + look * 0.49) @ ry((tilt + bend) * 0.5) @ rx(cant * 0.45))
    put("head", head)
    wind = 2.6 * sin(6.2 * t) + 1.6 * cos(11 * t) - 6 * walk
    for i, n in enumerate(names):
        if n.startswith("hair.") and parents[i] == idx["head"]:
            k = -1 if "crown" in n else 1
            put(
                n,
                head
                @ rx(k * (2 * sin(6 * t + i * 0.33) + 4 * walk * sin(phase - 0.93)))
                @ ry(
                    k
                    * (
                        wind
                        + 0.27 * tilt
                        + 2 * sin(i + 7 * t)
                        + 3 * walk * sin(2 * phase - 0.32)
                    )
                ),
            )
    for s, ankle, foot, heading_foot in legs:
        suffix = ".R" if s > 0 else ".L"

        def bone(key, suffix=suffix):
            return key + suffix

        thigh, shin, boot = map(bone, ("thigh", "shin", "foot"))
        a = base(thigh)
        pole = rz(0.6 * heading_foot + 0.4 * yaw) @ V((1, 0.10 * s, 0.53))
        knee, end = two_link(
            a,
            ankle,
            np.linalg.norm(orig(shin) - orig(thigh)),
            np.linalg.norm(orig(boot) - orig(shin)),
            pole,
        )
        leg = rz(heading_foot * 0.53 + yaw * 0.47)
        put(thigh, aim(leg @ (orig(shin) - orig(thigh)), knee - a) @ leg)
        put(shin, aim(leg @ (orig(boot) - orig(shin)), end - knee) @ leg)
        put(boot, foot)
        clav, upper, fore, hand = map(
            bone, ("clavicle", "upper_arm", "forearm", "hand")
        )
        put(clav, chest)
        a = base(upper)
        # Opposite arm swing with a modest flex even at the back of the stroke.
        drive = -s * stride
        reach = curve(
            t,
            (
                (3.8, 0.038, 0.08, -0.342),
                (4.43, 0.065, 0.09, -0.333),
                (4.94, 0.135, 0.123, -0.284),
                (5.34, 0.166, 0.117, -0.269),
                (5.79, 0.143, 0.097, -0.303),
                (6.08, 0.074, 0.091, -0.334),
                (6.58, 0.137, 0.127, -0.274),
                (7.15, 0.130, 0.14, -0.272),
                (7.8, 0.092, 0.14, -0.302),
                (8.44, 0.074, 0.14, -0.294),
                (9.01, 0.02, 0.15, -0.291),
            ),
        )
        reach[0] += 0.148 * drive
        reach[2] += 0.029 * drive * drive
        reach[1] *= s
        goal = a + rz(yaw) @ reach
        # Open the arms for balance as each knee comes up.
        high = (ease(t, 4.52, 5.06) - ease(t, 5.47, 6.0)) * (s < 0)
        high += (ease(t, 6.13, 6.62) - ease(t, 7.03, 7.56)) * (s < 0)
        high += (ease(t, 7.19, 7.70) - ease(t, 7.98, 8.43)) * (s > 0)
        goal += V((0.027, s * 0.127, 0.201)) * high
        # Brace each palm on the corresponding cockpit rail during descent.
        brace = V((0.105 + 0.014 * s, 0.238 * s, 0.594 - 0.004 * s))
        hold = ease(t, 8.25 - 0.12 * s, 8.89 - 0.09 * s)
        goal = mix(goal, brace, hold)
        mount = ease(t, 9.43 + 0.048 * s, 10.125 + 0.047 * s)
        hub_x, hub_z, tilt = wheel_keys(t)
        # Roll the palm over the side of the rim as the wheel comes up.
        # The hands close on its horizontal diameter, the axis of this roll.
        roll_angle = tilt * (1.0 - 0.58 * ease(tilt, 15, 115))
        grip = V((hub_x, 0.1448 * s, hub_z)) + ry(roll_angle) @ V((-0.0335, 0, 0.005))
        goal = mix(goal, grip, mount)
        goal[2] += 0.096 * sin(pi * mount)
        plane = rz(yaw) @ V((-0.96, s * 0.39, -0.54 - 0.16 * drive))
        plane = mix(plane, V((-0.94, 0.73 * s, -0.21)), hold)
        plane = mix(plane, V((-0.53, 0.52 * s, -1.0)), mount)
        elbow, wrist = two_link(
            a,
            goal,
            np.linalg.norm(orig(fore) - orig(upper)),
            np.linalg.norm(orig(hand) - orig(fore)),
            plane,
        )
        arm = rz(yaw)
        put(upper, aim(arm @ (orig(fore) - orig(upper)), elbow - a) @ arm)
        fore_r = aim(arm @ (orig(hand) - orig(fore)), wrist - elbow) @ arm
        put(fore, fore_r)
        pitch = mix(-16 - 19 * drive, -85, hold)
        palm = (
            rz(yaw * (1 - hold))
            @ ry(mix(pitch, roll_angle - 90, mount))
            @ rz(-s * 80 * hold * (1 - mount))
        )
        put(hand, palm)
        for digit in ("index", "middle", "ring", "little"):
            for j, curl in enumerate((29, 93, 138), 1):
                amount = mix((0.17 + 0.1 * walk) * (1 - 0.82 * hold), 1.0, mount)
                put(bone(f"{digit}.0{j}"), palm @ rx(-curl * s * amount))
    for i, p in enumerate(parents):
        if i not in set_bones:
            skin[i] = skin[p]
    return skin.astype("f4")


def wheel_keys(t):
    # The quick-release wheel lies across the coaming until both hands
    # take the rim, lift it clear, roll it upright and engage the shaft.
    return curve(
        t,
        (
            (10.19, 0.537, 0.632, 129),
            (10.31, 0.503, 0.714, 106),
            (10.49, 0.395, 0.729, 53),
            (10.655, 0.322, 0.635, 6),
            (10.73, 0.327, 0.597, 0),
            (10.815, 0.370, 0.577, 0),
            (10.856, 0.367, 0.578, 0),
            (10.92, 0.370, 0.577, 0),
        ),
    )


def wheel_pose(t):
    x, z, tilt = wheel_keys(t)
    m = np.eye(4)
    m[:3, :3] = ry(tilt)
    m[:3, 3] = V((x, 0, z)) - m[:3, :3] @ V((0.37, 0, 0.577))
    return m


def camera(t):
    """Eye, centre of interest and horizontal coverage at the focal plane."""
    if t < 1.91:
        u = t / 1.91
        aim = (
            LINE
            + F * ((t / STEP - 10.5) * STRIDE)
            + V((0.117, 0.02, 1.063 - 0.37 * u - 0.059 * sin(pi * u)))
        )
        eye = aim + V((2.37 + 0.34 * u, 0.19 + 0.42 * u, 0.035 + 0.15 * u))
        return V((*eye, *aim, 1.40 + 1.68 * u))
    if t < 4.65:
        u = (t - 1.91) / 2.74
        return V(
            (
                3.45 - 0.72 * u,
                5.96 - 0.53 * u,
                1.56 + 0.44 * u,
                -0.28 + 0.5 * u,
                0.82 - 0.48 * u,
                0.74 + 0.01 * u,
                7.14 - 1.95 * u,
            )
        )
    if t < 7.32:
        u = (t - 4.65) / 2.67
        return V(
            (
                2.48 - 0.88 * u,
                3.63 + 0.15 * u,
                1.66 + 0.57 * u,
                0.04,
                0.61 - 0.35 * u,
                0.76 + 0.28 * ease(t, 5.27, 5.99) - 0.19 * ease(t, 6.53, 7.36),
                3.55 - 0.47 * u,
            )
        )
    if t < 9.55:
        u = (t - 7.32) / 2.23
        drop = ease(t, 8.33, 9.72)
        return V(
            (
                1.46 + 0.64 * u,
                2.05 - 0.61 * u,
                2.37 - 0.89 * u,
                0.104,
                0.14 - 0.14 * u,
                0.872 - 0.244 * drop,
                2.59 - 1.21 * drop,
            )
        )
    u = (t - 9.55) / 2.95
    return V(
        (
            1.24 + 0.09 * u,
            1.21 - 0.45 * u,
            1.055 - 0.155 * u,
            0.276 - 0.155 * ease(t, 10.16, 11.17),
            0,
            0.681 + 0.057 * ease(t, 10.14, 11.22),
            1.31 - 0.51 * ease(t, 10.15, 12.87),
        )
    )
