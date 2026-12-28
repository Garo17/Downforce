"""Secondary fabric motion in the grid walks.

Each vertex has three local displacement fields, with one set of coefficients
per garment panel. Build them on the unsplit mesh so trim and material borders
share the same bend. The game and editable takes sample the same curves.
"""

import numpy as np

from grid_acting import _follow
from grid_detail import _normals, smooth

PARTS = {"Costume", "Chequers", "Team jacket", "Sleeve", "Trousers"}
# The first three regions belong to the face, eyes and hair respectively.
FIRST = 3
BODY, LEFT, RIGHT, BOW, SHELL, ARM_L, ARM_R = range(7)
LABELS = (
    ("Waist twist", "Jersey folds", "Side stretch"),
    ("Left stride", "Left compression", "Left release"),
    ("Right stride", "Right compression", "Right release"),
    ("Ribbon swing", "Ribbon lift", "Ribbon curl"),
    ("Hem trail", "Waist gather", "Facing lift"),
    ("Left elbow", "Left cuff", "Left sleeve drag"),
    ("Right elbow", "Right cuff", "Right sleeve drag"),
)


def _along(x, y, amount):
    length = np.maximum(np.hypot(x, y), .01)
    return x * amount / length, y * amount / length


def _vector(x, y, z):
    return np.stack(np.broadcast_arrays(x, y, z), axis=1)


def _jacket(x, y, z):
    # Shoulder yoke and collar are supported. Below the ribs the back panel
    # catches up with the spine, while the two open edges peel away from it.
    low = smooth(z, 139, 117)
    band = smooth(z, 120, 123)
    front = smooth(y, -2, -10)
    outer = np.tanh(x / 6)
    turn = _vector(-.062 * y + .35, .049 * x, -.038 * x) * low[:, None]
    # The arm on the forward swing pulls its side of the back panel taut.
    # Fade out along the yoke so the collar never lifts off the neck.
    back = smooth(y, 3, 10) * smooth(z, 121, 126) * smooth(z, 140, 133)
    turn[:, 1] += .44 * back * np.sin(.89 * z + .38 * x)
    turn[:, 2] -= .51 * back * outer
    # Cloth piles up over the elastic. Let the hem rise and fall as a unit.
    wave = np.sin(1.39 * (z - 122) + .31 * x + .32 * y)
    bunch = band * low * (.20 + .56 * wave)
    lift = _vector(*_along(x, y, bunch), low * (.96 + .13 * band * wave))
    relief = smooth(z, 149, 125) * front
    flaps = _vector(
        outer * relief * (.79 + .33 * low),
        -relief * (.77 + .42 * low) + .52 * low * smooth(y, 0, 8),
        relief * low * .58,
    )
    return turn, lift, flaps


def _sleeve(x, y, z, jacket):
    # Distances to the sleeve centreline in the relaxed rest pose.
    s = np.sign(x)
    if jacket:
        a = np.interp(z, [108, 119, 135, 145], [20.3, 18.8, 17.8, 16])
        b = np.interp(z, [108, 119, 135], [.1, 1.6, .3])
        cuff, scale = 111, 1.
    else:
        a = np.interp(z, [99, 119, 135, 145], [22.5, 22.3, 20, 16])
        b = np.interp(z, [99, 119, 135], [-2.2, 1.4, .1])
        cuff, scale = 101, .52
    u, v = abs(x) - a, y - b
    angle = np.arctan2(u, -v)
    free = smooth(z, cuff - .3, cuff + 2) * smooth(z, 137, 124)
    elbow = free * np.exp(-((z - 119) / 6.8) ** 2)
    contact = smooth(v, 3.8, -4)
    # Compression creases travel obliquely on the inside of a flexed elbow.
    phase = 1.47 * (z - 119) + 1.35 * np.sin(angle + .4 * s) + .62 * np.cos(2 * angle)
    roll = elbow * (.17 + .37 * np.sin(phase)) * (.5 + .65 * contact)
    bend = _vector(*_along(u * s, v, roll), -.63 * elbow * contact)
    lower = smooth(z, 125, cuff + 1)
    ruck = .36 * np.cos(phase) * free * lower
    lift = _vector(*_along(u * s, v, ruck), .55 * lower + .17 * free * np.sin(phase))
    tug = .26 * np.sin(.68 * z - 3 * angle) * free
    drag = _vector(*_along(u * s, v, tug), -.27 * free * np.cos(angle))
    drag[:, 1] += .50 * free
    return bend * scale, lift * scale, drag * scale


def _trousers(x, y, z):
    # Pearl's stretch twill fits snugly at the waist and breaks over the shoe.
    a = np.interp(z, [10, 55, 98], [15.4, 12.1, 9])
    b = np.interp(z, [10, 55, 98], [1, -2.2, 1.1])
    u, v = x - np.sign(x) * a, y - b
    knee = np.exp(-((z - 55) / 10) ** 2)
    shin = np.exp(-((z - 23) / 8) ** 2) * smooth(z, 13, 18)
    back = smooth(v, -4, 3)
    ripple = np.sin(1.02 * z + .41 * u + .13 * v)
    seat = smooth(abs(x), 1, 8) * np.exp(-((z - 89) / 7) ** 2)
    pull = _vector(*_along(u, v, .26 * seat * ripple), .45 * seat + .24 * knee)
    pleat = knee * (.26 + .40 * ripple) * (.26 + .76 * back)
    fold = _vector(*_along(u, v, pleat), -.44 * knee * np.cos(.62 * z + .18 * u))
    release = _vector(*_along(u, v, .36 * shin * ripple), .48 * shin)
    release[:, 1] += .27 * knee * back
    return pull, fold, release


def _fitted(name, x, y, z):
    # Pin lettering, fasteners and the waist seam. Draw creases towards
    # the loaded hip without stretching the contrasting side panels apart.
    center = {"blue": -3 + 5 * smooth(z, 109, 130), "07": 4, "pearl": 0, "red": 0, "amber": 0}[name]
    u = x - center
    mid = {"blue": 117, "07": 127, "pearl": 130, "red": 114, "amber": 124}[name]
    window = np.exp(-((z - mid) / (3 if name in ("07", "pearl", "amber") else 9)) ** 2)
    mask = window * (.12 + .88 * smooth(abs(u), 2, 11)) * smooth(z, 108, 113)
    phase = 1.34 * z - .24 * u + .21 * y + .51 * np.sin(.39 * u)
    twist = _vector(.020 * y, -.018 * u, .034 * u) * mask[:, None]
    crease = _vector(*_along(u, y, .26 * mask * np.sin(phase)), .15 * mask * np.cos(phase))
    stretch = _vector(*_along(u, y, .16 * mask * np.cos(phase)), .23 * mask)
    return twist, crease, stretch


def _lower(name, x, y, z):
    if name == "blue":
        # One continuous skirt. Drive the two sides in opposition and pin
        # the zip at the centre line to keep the two halves joined.
        u = x + 3.1
        hem = smooth(z, 108, 90)
        edge = smooth(abs(u), .6, 11)
        low = hem * edge
        pull = _vector(.33 * np.sign(u), -.92, .38) * low[:, None]
        fold = _vector(*_along(u, y, .38 * low * np.sin(.46 * u + .22 * y)), .73 * low)
        drag = _vector(.24 * low, .69 * low, .18 * low * np.cos(.33 * u))
    else:
        # Limited movement on the turned-up short legs. Keep the belt and
        # pass clip planted. The checked insert on Red uses this field too.
        u = x + 1.6 if name == "07" else x
        low = smooth(z, 107, 90) * smooth(abs(u), 1.4, 8)
        side = u - np.sign(u) * 10
        r = .26 * low * np.sin(.97 * z + .31 * u - .27 * y)
        pull = _vector(*_along(side, y, r), .40 * low)
        fold = _vector(*_along(side, y, .22 * low), .30 * low)
        drag = _vector(*_along(side, y, r * .6), .23 * low * np.tanh(y / 6))
    return pull, fold, drag


def fields(name, part, p, panels=None):
    """Return per-point curve indices and metre offsets before skinning."""
    x, y, z = (p * 100).T
    zone = np.full(len(p), BODY, "u1")
    if part == "Team jacket":
        zone[panels == 0] = SHELL
        zone[panels == 1] = ARM_L
        zone[panels == -1] = ARM_R
    elif part == "Sleeve":
        zone[:] = ARM_L
    elif part == "Trousers":
        zone[:] = np.where(x >= 0, LEFT, RIGHT)
    elif name == "pearl":
        # The satin tails are the only geometry below the jersey band.
        zone[z < 123.6] = BOW
    else:
        split = {"blue": -3.1, "07": -1.6, "red": 0, "amber": 0}[name]
        low = z < (111 if name == "07" else 108)
        zone[low] = np.where(x[low] >= split, LEFT, RIGHT)

    delta = np.empty((len(p), 3, 3), "f4")
    for i in np.unique(zone):
        ids = zone == i
        a, b, h = x[ids], y[ids], z[ids]
        if i == SHELL:
            change = _jacket(a, b, h)
        elif i in (ARM_L, ARM_R):
            change = _sleeve(a, b, h, name == "red")
        elif i == BOW:
            tip = smooth(h, 123.6, 116)
            change = (
                _vector(1.52 * tip, .45 * tip, .13 * tip),
                _vector(.43 * tip, -1.16 * tip, .61 * tip),
                _vector((a - 11) * .36 * tip, .35 * tip, .33 * tip),
            )
        elif part == "Trousers":
            change = _trousers(a, b, h)
        elif i in (LEFT, RIGHT):
            change = _lower(name, a, b, h)
        else:
            change = _fitted(name, a, b, h)
        delta[ids] = np.stack(change, axis=1) * .01
    return zone, delta


def targets(name, part, p, faces, panels):
    zone, change = fields(name, part, p, panels)
    data = np.empty((len(p), 3, 6), "f2")
    data[:, :, :3] = change
    base = _normals(p, faces)
    for i in range(3):
        data[:, i, 3:] = _normals(p + change[:, i], faces) - base
    return zone + FIRST, data


def performance(name, pose, skin, turns):
    """Drive the folds from the actual constrained limbs, including the exit yaw."""
    frames = len(skin)
    tracks = np.zeros((frames, len(LABELS), 3), "f4")
    turn = np.tile(np.eye(3), (frames, 1, 1))
    turn[:, 0, 0] = turn[:, 1, 1] = np.cos(turns)
    turn[:, 1, 0] = np.sin(turns)
    turn[:, 0, 1] = -np.sin(turns)
    bones = {b.name: b.bone for b in pose}
    world = {b.name: turn @ skin[:, i].transpose(0, 2, 1) for i, b in enumerate(pose)}
    basis = world["spine"][:, :, :3]

    def anchor(joint, fraction):
        bone = bones[joint]
        p = bone.head_local.lerp(bone.tail_local, fraction)
        return world[joint] @ np.array((*p, 1))

    def local(v):
        return np.einsum("nij,ni->nj", basis, v)

    def velocity(p):
        return 24 * np.gradient(p, axis=0)

    def bend(a, b):
        def direction(key):
            d = anchor(key, 1) - anchor(key, 0)
            return d / np.linalg.norm(d, axis=1, keepdims=True)

        dot = (direction(a) * direction(b)).sum(axis=1)
        return np.arccos(np.clip(dot, -1, 1))

    def spring(i, goals, hz, loss):
        tracks[:, i] = _follow(np.tanh(np.column_stack(goals)), hz, loss)

    t = np.arange(frames) / 24
    waist = anchor("spine", .25)
    speed = velocity(waist)
    side, depth, up = local(velocity(speed)).T
    yaw = velocity(np.unwrap(np.arctan2(basis[:, 1, 0], basis[:, 0, 0])))
    air = .22 * np.sin(4.3 * t) + .12 * np.sin(6.7 * t + 1.2)
    sway = -.42 * side + .24 * yaw + air
    bounce = -.37 * up - .09 * depth
    spring(BODY, (sway, bounce, -.43 * yaw + .45 * air), (3.1, 4.3, 3.6), .7)
    if name == "red":
        # Vertical impact gathers the hem before the lighter facings settle.
        # Wind pressure builds gradually as she starts to move forward.
        wind = -local(speed)[:, 1]
        spring(SHELL, (sway - .75 * yaw, bounce + .38 * air,
                       .56 * wind - .22 * depth + .65 * air - .14 * up),
               (1.84, 2.74, 2.27), .51)
    if name == "pearl":
        spring(BOW, (sway + .27 * yaw, .28 + bounce, .4 * depth + air),
               (2.19, 3.18, 2.72), .42)
    for suffix, leg, sleeve in ((".L", LEFT, ARM_L), (".R", RIGHT, ARM_R)):
        thigh, shin = "thigh" + suffix, "shin" + suffix
        knee = local(anchor(thigh, 1) - anchor(thigh, 0))
        stride = -7 * (knee[:, 1] - knee[0, 1])
        flex = bend(thigh, shin)
        pressure = 2.1 * (flex - flex[0])
        recoil = -.54 * velocity(knee)[:, 1] - .18 * up + .2 * air
        spring(leg, (stride, pressure + .46 * bounce, recoil), (2.8, 3.8, 2.4), .61)
        if name != "red" and not (name == "pearl" and sleeve == ARM_L):
            continue
        upper, lower = "upper_arm" + suffix, "forearm" + suffix
        elbow = bend(upper, lower)
        cuff = anchor(lower, .48 if name == "red" else .86)
        accel = local(velocity(velocity(cuff)))
        drag = local(velocity(cuff - waist))[:, 1]
        spring(sleeve, (1.8 * (elbow - .32), -.26 * accel[:, 2] + .19 * air,
                        -.28 * accel[:, 1] - .56 * drag + .27 * air),
               (3.9, 3.25, 2.66), .58)
    return np.clip(tracks, -1.2, 1.2)
