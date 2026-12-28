"""The second half of SIGMA's pit-lane film. Body coordinates until rollout."""

from math import cos, pi, sin

import numpy as np

from tools import sigma_entry as entry
from tools import sigma_helmet as helmet
from tools import sigma_roll as roll
from tools.sigma_entry import V, aim, curve, ease, mix, rx, ry, rz, two_link

DURATION = 24
FIRST = 12.5
CUTS = (12.5, 14.78, 16.85, 18.04, 19.56, 22.1)


def matrix(p, r=None):
    m = np.eye(4)
    if r is not None:
        m[:3, :3] = r
    m[:3, 3] = p
    return m


def move(m, p):
    return m[:3, :3] @ p + m[:3, 3]


def pulse(t, a, b, c, d):
    return ease(t, a, b) - ease(t, c, d)


def glass(t):
    return 1 - ease(t, 16.055, 16.345)


def press(t):
    return pulse(t, 17.12, 17.22, 17.94, 18.08)


def vibration(t):
    starter = pulse(t, 17.38, 17.45, 18.02, 18.17)
    run = ease(t, 18, 18.11)
    hit = np.exp(-(((t - 18.128) / 0.095) ** 2))
    gas = np.exp(-(((t - 18.89) / 0.136) ** 2))
    return (
        0.0022 * starter * sin(44 * t)
        + run * (0.00056 * sin(135 * t) + 0.00047 * sin(97 * t))
        + 0.0034 * hit * sin(51 * t)
        + 0.0016 * gas * sin(157 * t)
    )


def chassis(t):
    m = roll.body(t).copy()
    v = vibration(t)
    m[:3, :3] = m[:3, :3] @ rx(v * 61)
    m[2, 3] += v * 0.54
    return m


def face(t):
    if t < FIRST:
        return entry.expression(t)
    blink = sum(
        pulse(t, m, m + 0.069, m + 0.105, m + 0.209)
        for m in (12.82, 14.20, 14.84, 15.77)
    )
    look = pulse(t, 12.51, 12.79, 13.38, 13.88)
    return V(
        (
            blink,
            blink,
            0.35 * look,
            0.1 + 0.24 * look - 0.25 * pulse(t, 13.86, 14.26, 15.60, 15.93),
            0,
            0,
        )
    )


def tuck(t):
    return ease(t, 14.30, 14.96)


def crew_path(t):
    """The mechanic supports the chin guard until both of SIGMA's hands close."""
    return curve(
        t,
        (
            (12.49, 0.839, -1.24, 0.864),
            (12.84, 0.367, -0.461, 0.908),
            (13.12, 0.337, -0.149, 0.884),
            (13.34, 0.325, -0.052, 0.869),
            (13.41, 0.325, -0.052, 0.869),
            (13.67, 0.421, -0.290, 0.836),
            (14.12, 0.924, -1.23, 0.912),
        ),
    )


def helmet_location(t, head):
    if t < 13.34:
        return matrix(crew_path(t), rz(-6) @ ry(3))
    x, y, z, yaw, pitch = curve(
        t,
        (
            (13.34, 0.325, -0.052, 0.869, -6, 3),
            (13.49, 0.326, -0.028, 0.885, -4, 1),
            (13.80, 0.301, 0.001, 0.986, -1, -2),
            (14.09, 0.195, 0.007, 1.038, 1, 5),
            (14.33, 0.104, 0.002, 1.027, 0, 11),
            (14.55, 0.080, 0.001, 0.982, 0, 13),
            (14.80, 0.083, 0, 0.857, 0, 12),
            (15.05, 0.070, 0, 0.779, 0, 5),
        ),
    )
    # Slide into the same frame of reference as her head, from above.
    w = ease(t, 14.39, 14.96)
    center = mix(V((x, y, z)), move(head, (0.002, 0, 0.105)), w)
    R = mix(rz(yaw) @ ry(pitch), head[:3, :3], w)
    u, _, v = np.linalg.svd(R)
    return matrix(center, u @ v)


def perform(data, t):
    """Local skin transforms, shell and visor, with separate hand and finger IK."""
    if t < FIRST:
        return entry.pose(data, t), np.eye(4), np.eye(4)
    names = data["names"]
    piv = data["pivots"]
    parents = data["parent"]
    ids = {n: i for i, n in enumerate(names)}
    bones = entry.pose(data, FIRST).astype(float)

    def rest(n):
        return piv[ids[n]]

    def here(n):
        i = ids[n]
        return move(bones[parents[i]], piv[i])

    def set_bone(n, r, pos=None):
        if pos is None:
            pos = here(n)
        bones[ids[n]] = matrix(pos - r @ rest(n), r)

    lean, look, pitch, cant = curve(
        t,
        (
            (12.5, -19, -1, 3, 0),
            (12.94, -13, -23, -2, -3),
            (13.35, -9, -12, -6, 1),
            (13.86, -13, 2, -13, 1),
            (14.22, -17, 0, 10, -2),
            (14.55, -16, 1, 17, 1),
            (14.95, -15, 0, 9, 0),
            (15.08, -16, 0, 12, 0),
            (15.31, -17, 3, 4, 1),
            (15.62, -16, 3, -4, -1),
            (15.91, -17, 5, 0, -1),
            (16.36, -18, 3, 6, 0),
            (16.61, -18, 0, 3, 0),
            (17.07, -14, 11, 19, 2),
            (17.63, -14, 9, 18, 2),
            (18.14, -19, 0, 6, 0),
            (18.52, -18, -5, 4, -1),
            (19.08, -18, 18, 2, 2),
            (19.50, -18, 35, 2, -3),
            (19.91, -19, 21, 3, 0),
            (20.56, -19, 8, 4, 0),
            (21.13, -19, 15, 2, -2),
            (21.88, -18, 2, 1, 0),
            (22.51, -19, -11, 3, 3),
            (23.09, -19, -3, 3, 1),
            (24, -19, 0, 4, 0),
        ),
    )
    nod = 0.64 * sin(3.6 * t) + vibration(t - 0.043) * 160
    shrug = pulse(t, 13.26, 14.04, 14.54, 15.15)
    chest = ry(1.16 * lean + 0.75 * sin(3.6 * t))
    set_bone("spine", ry(1.13 * lean + 0.1875 * sin(3.6 * t)))
    set_bone("chest", chest)
    set_bone("neck", rz(look * 0.49) @ ry((pitch + lean) * 0.5) @ rx(cant * 0.45))
    rot = rz(look) @ ry(pitch + nod) @ rx(cant)
    set_bone("head", rot)
    head = matrix(here("head"), rot)
    hat = helmet_location(t, head)
    shield = hat @ helmet.visor_pose(glass(t))
    for i, n in enumerate(names):
        if n.startswith("hair."):
            if parents[i] == ids["head"]:
                k = -1 if "crown" in n else 1
                set_bone(
                    n,
                    rot
                    @ rx(k * 2 * sin(6 * t + i * 0.33))
                    @ ry(
                        k
                        * (
                            2.6 * sin(6.2 * t)
                            + 1.6 * cos(11 * t)
                            + 0.27 * pitch
                            + 2 * sin(i + 7 * t)
                        )
                    ),
                )
            else:
                bones[i] = bones[parents[i]]
    turn = roll.steering(t)
    for side, suffix in ((1, ".R"), (-1, ".L")):
        clav, upper, fore, hand = [
            k + suffix for k in ("clavicle", "upper_arm", "forearm", "hand")
        ]
        set_bone(clav, chest @ rx(side * shrug * 29))
        a = here(upper)
        normal = move(turn, (0.3365, 0.1448 * side, 0.582))
        # Turn the palms toward the two ear pads. Fingers slide up the shell
        # as the helmet passes the crown, then reach underneath for the strap.
        pickup = ease(t, 12.66 + 0.033 * side, 13.31 + 0.025 * side)
        release = ease(t, 16.29, 16.89) if side > 0 else ease(t, 15.69, 16.48)
        carry = pickup - release
        lo, off = curve(
            t,
            (
                (13.3, -0.046, -0.039),
                (13.86, -0.082, -0.018),
                (14.18, -0.092, -0.005),
                (14.55, -0.09, -0.002),
                (15.10, -0.055, -0.041),
            ),
        )
        touch = move(hat, (off, side * 0.125, lo))
        strap = pulse(t, 15.07, 15.42, 15.61, 15.98)
        touch = mix(touch, move(hat, (0.036, side * 0.066, -0.125)), strap)
        at_visor = 0
        if side > 0:
            at_visor = pulse(t, 15.66, 16.025, 16.32, 16.61)
            top = move(shield, (0.121, 0.072, -0.050))
            touch = mix(touch, top + V((-0.054, 0.053, -0.046)), at_visor)
        target = mix(normal, touch, carry)
        target[1] += side * 0.055 * sin(pi * pickup)
        target[0] -= 0.057 * sin(pi * pickup)
        target[0] += 0.061 * sin(pi * release)
        target[1] += side * 0.069 * sin(pi * release)
        target[2] += 0.042 * sin(pi * release)
        start = 0
        if side == 1:
            start = pulse(t, 16.82, 17.12, 17.96, 18.41)
            target = mix(target, V((0.200, 0.242, 0.631 - 0.013 * press(t))), start)
            target[2] += 0.039 * sin(pi * start)
        # Upper and lower limbs bend outwards while overhead, then tuck
        # inside the chassis to let the wheel turn freely on pit release.
        pole = mix(V((-0.53, 0.52 * side, -1)), V((0.48, side * 1.13, -0.68)), carry)
        pole += V((0.18 * shrug, 0.17 * side * shrug, 0))
        elbow, wrist = two_link(
            a,
            target,
            np.linalg.norm(rest(fore) - rest(upper)),
            np.linalg.norm(rest(hand) - rest(fore)),
            pole,
        )
        # Aim within the elbow plane, with a progressively steeper reference
        # on the forearms to avoid flipping the sleeve during the overhead reach.
        for b, j, v, ang in (
            (upper, fore, elbow - a, -64),
            (fore, hand, wrist - elbow, -127),
        ):
            R = ry(ang * carry)
            d = rest(j) - rest(b)
            set_bone(b, aim(R @ d, v) @ R)
        hold = curve(
            t,
            (
                (13.27, -129),
                (13.79, -151),
                (14.25, -174),
                (14.69, -163),
                (15.18, -129),
                (15.51, -102),
                (15.93, -126),
                (16.28, -108),
            ),
        )[0]
        palm = turn[:3, :3] @ ry(-90 + (hold + 90) * carry + 20 * start)
        palm = (
            palm
            @ rz(-side * (strap * 25 + 76 * start))
            @ rx(-side * (strap * 33 + at_visor * 22))
        )
        set_bone(hand, palm)
        for digit in ("index", "middle", "ring", "little", "thumb"):
            for j, theta in enumerate((29, 93, 138), 1):
                key = f"{digit}.0{j}" + suffix
                if digit == "thumb":
                    bones[ids[key]] = bones[ids[hand]]
                    continue
                amount = mix(1.0, 0.18 + 0.21 * strap, carry)
                if side > 0:
                    amount = mix(
                        amount, 0.05 if digit == "index" else 0.73, max(at_visor, start)
                    )
                set_bone(key, palm @ rx(-theta * side * amount))
    return bones.astype("f4"), hat, shield


def camera(t):
    if t < FIRST:
        return entry.camera(t)
    if t < 14.78:
        u = (t - FIRST) / 2.28
        lift = pulse(t, 13.32, 14.05, 14.32, 15.2)
        return V(
            (
                1.12 - 0.35 * u,
                1.43 + 0.12 * u,
                1.143 - 0.143 * u,
                0.185 - 0.11 * u,
                -0.069 + 0.069 * u,
                0.767 + 0.115 * lift,
                1.24 - 0.12 * u,
            )
        )
    if t < 16.85:
        u = (t - 14.78) / 2.07
        return V(
            (
                1.49 - 0.12 * u,
                0.14 + 0.50 * u,
                0.985 - 0.118 * u,
                0.095,
                0,
                0.781 - 0.025 * u + 0.060 * (1 - ease(t, 14.78, 15.16)),
                0.795 - 0.132 * u,
            )
        )
    if t < 18.04:
        u = (t - 16.85) / 1.19
        return V(
            (0.197, 0.108, 0.946 + vibration(t), 0.335, 0.138, 0.575, 0.456 - 0.032 * u)
        )
    if t < 19.56:
        u = (t - 18.04) / 1.52
        return V(
            (
                -3.16 - 0.57 * u,
                0.32 + 0.53 * u,
                0.308 + 0.142 * u,
                -1.48,
                0,
                0.313 + 0.092 * u,
                1.23 + 1.46 * u,
            )
        )
    p = roll.body(t)[:3, 3]
    if t < 22.1:
        u = (t - 19.56) / 2.54
        eye = (8.68 + 3.27 * u, 6.84, 1.13 + 0.49 * u)
        return V((*eye, p[0] + 0.43, p[1] + 0.14, 0.498, 5.53 + 0.39 * u))
    u = (t - 22.1) / 1.9
    return V(
        (
            p[0] - 5.98 - 10.5 * u**2,
            1.22 + 1.67 * u,
            1.28 + 0.92 * u,
            p[0] + 1.29,
            p[1] + 0.58,
            0.80 + 0.18 * u,
            6.03 + 4.41 * u,
        )
    )
