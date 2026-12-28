"""SIGMA returns to Wren after the flag. Camera and seated performance, in metres."""

from math import pi, sin

import numpy as np

from downforce.driver_1989_mesh import wheel_turn
from tools import sigma_entry as entry
from tools import sigma_helmet as helmet
from tools import sigma_home_path as road
from tools.sigma_departure import matrix, move, pulse
from tools.sigma_entry import V, aim, curve, ease, mix, rx, ry, rz, two_link

DURATION = 15.5
CUTS = (2.85, 4.65, 7.75, 11.22, 13.55, 14.35)


def face(t):
    tired = pulse(t, 12.08, 12.26, 12.40, 12.64)
    blink = sum(
        pulse(t, c, c + 0.055, c + 0.09, c + 0.197)
        for c in (2.06, 3.32, 6.14, 8.54, 10.81, 13.19, 14.53)
    )
    glance = pulse(t, 12.36, 12.79, 13.93, 14.82)
    return V(
        (
            blink + 0.94 * tired,
            blink + 0.94 * tired,
            -0.41 * glance,
            0.13 + 0.36 * glance - 0.09 * tired,
            0.62 * glance,
            0.38 * glance,
        )
    )


# Look into the corner before winding on lock, then pick up the left mechanic's
# hand signals and check the electrical panel. After shutdown, look up to the team.
LOOK = (
    (0, -19, 2, 3, 0),
    (1.21, -18, 5, 3, 0),
    (1.88, -17, -1, 5, 2),
    (2.79, -17, -5, 4, 1),
    (3.23, -18, -9, 3, 0),
    (3.89, -17, -31, 1, 2),
    (4.48, -18, -39, 2, 4),
    (5.71, -18, -27, 2, 4),
    (6.85, -18, -9, 2, 1),
    (7.37, -19, -12, -1, 0),
    (8.51, -18, -18, -3, -2),
    (9.27, -17, -27, -5, -1),
    (9.84, -16, -22, -6, 0),
    (10.08, -17, -18, -4, 0),
    (10.49, -15, 12, 17, 1),
    (10.70, -15, 12, 17, 1),
    (11.10, -19, 0, 10, 1),
    (11.51, -18, 0, 7, 1),
    (11.79, -18, 2, 11, 0),
    (12.25, -19, 3, 3, 0),
    (12.41, -20, 3, 4, 0),
    (12.85, -19, 29, -9, -3),
    (13.02, -19, 34, -10, -3),
    (13.31, -16, 35, 6, -2),
    (13.61, -19, 37, -9, -3),
    (13.95, -19, 35, -8, -2),
    (14.49, -19, 15, -2, 0),
    (15.45, -19, -13, -5, 1),
)


def performance(data, t):
    names = data["names"]
    piv = data["pivots"]
    parents = data["parent"]
    ids = {n: i for i, n in enumerate(names)}
    bones = entry.pose(data, 12.5).astype(float)

    def rest(n):
        return piv[ids[n]]

    def here(n):
        return move(bones[parents[ids[n]]], rest(n))

    def set_bone(n, r):
        bones[ids[n]] = matrix(here(n) - r @ rest(n), r)

    lean, look, pitch, cant = curve(t, LOOK)
    breath = sin(4.63 * t) * 0.59 + 0.94 * pulse(t, 11.52, 12.15, 12.34, 12.81)
    chest = ry(1.16 * lean + breath)
    set_bone("spine", ry(1.13 * lean + 0.2 * breath))
    set_bone("chest", chest)
    set_bone("neck", rz(look * 0.49) @ ry(0.5 * (pitch + lean)) @ rx(cant * 0.45))
    bob = 0.69 * sin(t * 4.1) + 160 * road.shake(t - 0.04)
    rot = rz(look) @ ry(pitch + bob) @ rx(cant)
    set_bone("head", rot)
    hat = matrix(here("head") + rot @ (0.002, 0, 0.105), rot)
    opened = ease(t, 11.80, 12.25)
    shield = hat @ helmet.visor_pose(opened)
    for i, n in enumerate(names):
        if n.startswith("hair."):
            bones[i] = bones[ids["head"]]
    # Allow a little of the rim to slide through the fingers at full lock.
    lock = road.lock(t)
    grip_angle = lock + 0.25 * ease(abs(lock), 0.8, 1.81)
    grip = wheel_turn(grip_angle)
    for side, suffix in ((1, ".R"), (-1, ".L")):
        clav, upper, fore, hand = [
            k + suffix for k in ("clavicle", "upper_arm", "forearm", "hand")
        ]
        key_off = pulse(t, 10.08, 10.52, 10.71, 11.13) if side == 1 else 0
        lift = pulse(t, 11.29, 11.76, 12.27, 12.86) if side == 1 else 0
        set_bone(clav, chest @ rx(side * lift * 9))
        shoulder = here(upper)
        target = move(grip, (0.3365, 0.1448 * side, 0.582))
        # Kill the ignition using the small switch on the starboard coaming.
        target = mix(
            target,
            V((0.153, 0.233, 0.626 - 0.009 * pulse(t, 10.52, 10.65, 10.71, 10.85))),
            key_off,
        )
        target[2] += 0.038 * sin(key_off * pi)
        # Wrist follows the visor lip round its hinge. Thumb curls under it.
        edge = move(shield, (0.123, 0.074, -0.055))
        reach = edge + rot @ V(
            (-0.058 - 0.009 * opened, 0.049, -0.041 - 0.015 * opened)
        )
        target = mix(target, reach, lift)
        target += V((0.035, 0.087, 0.045)) * sin(pi * lift)
        pole = mix(V((-0.53, 0.53 * side, -1)), V((0.39, 1.17, -0.70)), lift)
        elbow, wrist = two_link(
            shoulder,
            target,
            np.linalg.norm(rest(fore) - rest(upper)),
            np.linalg.norm(rest(hand) - rest(fore)),
            pole,
        )
        for b, j, v, ang in (
            (upper, fore, elbow - shoulder, -64),
            (fore, hand, wrist - elbow, -115),
        ):
            basis = ry(ang * lift)
            delta = basis @ (rest(j) - rest(b))
            set_bone(b, aim(delta, v) @ basis)
        palm = (
            grip[:3, :3]
            @ ry(-90 + 20 * key_off - (17 + 21 * opened) * lift)
            @ rz(-73 * key_off)
            @ rx(-22 * lift)
        )
        set_bone(hand, palm)
        for digit in ("index", "middle", "ring", "little", "thumb"):
            for j, theta in enumerate((29, 93, 138), 1):
                key = f"{digit}.0{j}" + suffix
                if digit == "thumb":
                    bones[ids[key]] = bones[ids[hand]]
                else:
                    amount = mix(
                        1.0, 0.05 if digit == "index" else 0.63, lift + key_off
                    )
                    set_bone(key, palm @ rx(-theta * side * amount))
    return bones.astype("f4"), hat, shield


def camera(t):
    base = road.state(t)[0]
    pos = base[:3, 3]

    def tracking(eye, aim, w):
        return V((*move(base, eye), *move(base, aim), w))

    if t < 2.85:
        u = t / 2.85
        # Start on the bridge and let the car grow into frame as it passes
        # the chequered flag. Keep the field of view continuous through the pan.
        v = ease(t, 0.58, 2.31)
        eye = V((-8.62 - 0.67 * u, 4.89 - 2.66 * ease(t, 0.55, 2.84), 1.11 - 0.65 * u))
        eta = (pos[0] + 0.12 - eye[0]) / (-32.0 - eye[0])
        wide = V(
            (
                pos[0] + 0.12,
                eye[1] + (5.14 - eye[1]) * eta,
                eye[2] + (2.69 - eye[2]) * eta,
            )
        )
        tall = pos + V((0.12, -0.02, 1.24 - 0.74 * u + 0.218 * sin(pi * u)))
        board = pulse(t, 0.45, 1.60, 1.74, 2.32)
        aim = mix(wide, tall, v) + V((0, 1.51, 0.12)) * board
        span = mix(17.36 * eta, 6.40 - 2.91 * u + 2.35 * u**4, v) + 1.26 * board
        return V((*eye, *aim, span))
    if t < 4.65:
        u = (t - 2.85) / 1.8
        return tracking(
            (1.79 - 0.44 * u, -0.65 - 0.42 * u, 0.863 + 0.24 * u),
            (0.082, 0, 0.746 - 0.041 * u),
            1.19 + 0.39 * u,
        )
    if t < 7.75:
        u = (t - 4.65) / 3.10
        eye = (2.37 - 5.31 * u, 7.28 - 0.59 * u, 2.64 + 1.10 * u)
        aim = mix(pos, V((-2.46, -5.40, 0.0)), 0.168 + 0.58 * u)
        aim[2] = 0.63 + 0.77 * u
        return V((*eye, *aim, 10.35 - 0.48 * u + 0.78 * sin(u * pi)))
    if t < 11.22:
        u = (t - 7.75) / 3.47
        eye = (-1.98 - 0.84 * u, -13.63 + 0.035 * u, 0.81 + 0.27 * u)
        target = pos + V((-0.51 + 0.18 * u, -1.04, 0.89 - 0.083 * u))
        return V((*eye, *target, 9.9 - 3.42 * ease(t, 7.75, 9.62)))
    if t < 13.55:
        u = (t - 11.22) / 2.33
        return tracking(
            (1.13 - 0.376 * u, 0.186 + 0.491 * u, 0.846 + 0.009 * u),
            (0.084, 0.013, 0.767 + 0.014 * u),
            0.666 - 0.155 * u,
        )
    if t < 14.35:
        u = (t - 13.55) / 0.80
        return V(
            (
                -2.98 + 0.12 * u,
                -9.58 + 0.10 * u,
                0.884,
                -0.52,
                -9.37,
                1.38,
                2.14 - 0.129 * u,
            )
        )
    u = (t - 14.35) / 1.15
    return V(
        (
            -2.5 + 0.04 * u,
            -3.77 + 2.16 * u,
            1.16 + 0.11 * u,
            -2.46,
            -9.36,
            1.067 + 0.119 * u,
            6.53 + 1.86 * u,
        )
    )
