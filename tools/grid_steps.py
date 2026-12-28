"""Extend the grid idle clips with an exit in Blender, at 24 fps.

The look and weight transfer begin in the last beat of the idle pose.
The ground turn starts at frame 145. Bake offset() separately from the armature.
"""

import math
from dataclasses import dataclass
from math import cos, pi, radians, sin, sqrt

from mathutils import Euler, Quaternion, Vector

_UP = Vector((0, 0, 1))


@dataclass(frozen=True)
class _Gait:
    yaw: float  # travel direction in the final Blender frame, radians
    turn: float  # external yaw change in GridWalk, radians
    first: int  # first heel strike
    step: float  # frames between heel strikes
    speed: float  # metres per second
    stance: float  # half the distance between foot tracks, metres
    toe: float
    heel: float
    push: float  # degrees of plantar flexion
    strike: float
    lead: int  # +1 left, -1 right
    lift: float  # swing clearance in metres, before the shoe rolls
    sway: float  # lateral travel over the stance foot


# Distances from each ankle to the loaded toe and heel, measured on the
# shoes. The trainers can roll much further than the two pairs of boots.
_GAITS = {
    "amber": _Gait(0, -1.12, 157, 11.69, .97, .067, .183, .038, 13, 5, 1, .046, .033),
    "07": _Gait(0, 1.48, 157, 11.8, .99, .064, .170, .079, 18, 8, 1, .049, .032),
    "blue": _Gait(radians(25), -.73, 158, 12.1, .89, .058, .18, .030, 12, 4, 1, .039, .030),
    "red": _Gait(0, .384, 157, 12.45, .93, .060, .185, .027, 14, 5, -1, .044, .034),
    "pearl": _Gait(0, -1.25, 158, 11.55, 1.01, .069, .170, .079, 18, 8, 1, .052, .036),
}


def _ramp(f, a, b):
    t = max(0.0, min(1.0, (f - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _remaining(gait, f):
    # GridWalk turns the entire model in the reflected circuit coordinate
    # system. Undo the remaining rotation on planted feet and root travel.
    return gait.turn * (1 - _ramp(f, 145, 145 + 24 * 0.84))


def turn_angle(key, frame):
    """Root yaw in Blender, relative to the original starting pose."""
    gait = _GAITS[key]
    return _remaining(gait, frame) - gait.turn


def _distance(gait, f):
    # A longer initial acceleration, with a slight deceleration at each
    # transfer of support. All foot targets use this same travel curve.
    elapsed = f - gait.first + 8
    t = max(0.0, min(1.0, elapsed / 16))
    travel = 16 * t**3 * (1 - .5 * t) + max(elapsed - 16, 0)
    phase = (f - gait.first) * 2 * pi / gait.step
    return gait.speed / 24 * (travel - .095 * sin(phase) * _ramp(t, .25, 1))


def offset(key, frame):
    """Displacement from the start mark, in Blender metres and axes."""
    gait = _GAITS[key]
    yaw = gait.yaw - _remaining(gait, frame)
    d = _distance(gait, frame)
    return d * sin(yaw), -d * cos(yaw), 0.0


def _rotation(x, y, z):
    return Euler((radians(x), radians(y), radians(z)), "XYZ").to_quaternion()


def _ankle(f, side, gait, origin, rest, across, forward):
    # Author footsteps in one fixed (final direction) coordinate system,
    # including the original crossed or staggered stance during the turn.
    step = gait.step
    leading = side == gait.lead
    first = gait.first if leading else gait.first + step
    pose = rest.head_local.copy()
    yaw0 = math.atan2(rest.vector.x, -rest.vector.y)
    yaw1 = gait.yaw + radians(4 * side)
    home = origin + across * (side * gait.stance)
    home.z = pose.z

    def plant(frame):
        # The turning step is short. Reach cruising stride over two contacts.
        reach = .35 + .112 * _ramp(frame, gait.first, gait.first + 1.7 * step)
        distance = _distance(gait, frame) + reach * step * gait.speed / 24
        return home + forward * distance

    if f < first:
        release = 147.5 if leading else gait.first + .85
        start = Quaternion(_UP, gait.turn) @ pose
        land = first
        heading = yaw0 + gait.turn
        heading += math.remainder(yaw1 - heading, 2 * pi) * _ramp(f, release, land - .4)
        push = (.43 if leading else .78) * _ramp(f, release - 3.5, release + 1.5)
        strike = 0
    else:
        prev = f - (f - first) % (2 * step)
        start = plant(prev)
        release = prev + step + 1.1
        land = prev + 2 * step
        heading = yaw1
        push = _ramp(f, release - 4.4, release + 1.9)
        strike = 1 - _ramp(f, prev, prev + 2.8)

    phase = max(0.0, (f - release) / (land - release))
    ankle = start.lerp(plant(land), _ramp(phase, 0, 1)) - forward * _distance(gait, f)
    lift = sin(pi * phase) ** 2
    entry = f < first and leading
    ankle += across * (side * (.041 if f < first else .014) * lift)
    ankle.z += gait.lift * (.76 if entry else 1) * lift * (1 + .12 * cos(pi * phase))
    # Roll about the toe on push-off. Lift the heel early, pass the other
    # foot close to the road and present the heel just before touchdown.
    push *= (1 + .28 * lift) * (1 - _ramp(phase, .19, .74))
    strike += _ramp(phase, .57, .95)
    roll = radians(gait.push * push - gait.strike * strike)
    foot = Quaternion(_UP, heading)
    tilt = Quaternion((1, 0, 0), roll)
    # While airborne, transfer the pivot gradually. A sign switch at zero
    # pitch produces a visible kick in the knee during terminal swing.
    pivot_y = -gait.toe + (gait.toe + gait.heel) * _ramp(phase, .32, .87)
    if phase == 0 and strike > 0:
        pivot_y = gait.heel
    pivot = Vector((0, pivot_y, -pose.z))
    ankle += foot @ (pivot - tilt @ pivot)
    local = Quaternion(_UP, -_remaining(gait, f))
    return local @ ankle, local @ foot @ tilt @ Quaternion(_UP, -yaw0)


def apply(arm, key):
    """Append the grid exit to a posed rig's action, without writing files."""
    pb = arm.pose.bones
    gait = _GAITS[key]
    yaw = gait.yaw
    forward = Vector((sin(yaw), -cos(yaw), 0.0))
    across = Vector((cos(yaw), sin(yaw), 0.0))
    hips = pb["hips"].bone.head_local.copy()
    sides = ((".L", 1), (".R", -1))
    steps = {}
    prev = {}
    for suffix, side in sides:
        thigh = pb["thigh" + suffix].bone
        shin = pb["shin" + suffix].bone
        steps[suffix] = (thigh.head_local - hips, thigh.length + shin.length)

    def move(name, delta):
        b = pb[name]
        b.location = b.bone.matrix_local.to_quaternion().inverted() @ delta
        b.keyframe_insert(data_path="location", frame=f, group=name)

    def turn(name, q):
        b = pb[name]
        base = b.bone.matrix_local.to_quaternion()
        local = base.inverted() @ q @ base
        if local.dot(prev.get(name, Quaternion())) < 0:
            local.negate()
        prev[name] = local
        b.rotation_quaternion = local
        b.keyframe_insert(data_path="rotation_quaternion", frame=f, group=name)

    # Red rests one hand at the side of her hip. Guide the elbow out as
    # the wrist rises, then release the arm before the first full stride.
    rest = Vector((0.024, -0.042, 0.097))
    pole_out = Vector((-0.155, -0.099, 0.0))
    if key == "red":
        for f in range(1, 146, 4):
            breath = sin((f - 1) * pi / 72) ** 2
            move("CTRL_Wrist.R", rest + Vector((-0.005, -0.003, 0.004)) * breath)
            move("CTRL_Elbow.R", pole_out)
            turn("CTRL_Wrist.R", _rotation(-3, -11, -9))

    # The posed rigs were built from asymmetric stance sculpts. In particular
    # Blue's bent left leg is 69 mm longer than the right. Match tibia reach
    # as she straightens for walking, without scaling the boot or its heel.
    trim = max(0, steps[".L"][1] - steps[".R"][1])
    calf = pb["shin.L"]
    pb["foot.L"].bone.inherit_scale = "NONE"
    # The camera supplies the same carrier turn for every rig. Compose
    # separate world headings over it, so the look precedes the shoulders
    # and the hips finish coming through on the second step.
    angle = math.degrees(gait.turn)
    align, shoulders, gaze = {
        "amber": (0, 0, -2),
        "07": (13, 2, -19), "blue": (22, 11, 21),
        "red": (0, 0, -1), "pearl": (0, 0, 1),
    }[key]
    support = ".R" if gait.lead > 0 else ".L"
    stand = pb["CTRL_Ankle" + support].bone.head_local - hips
    stand.z = 0
    stand *= min(.32, .046 / stand.length)
    path = []
    for f in range(139, 246):
        u = _ramp(f, 145, gait.first + 6)
        carry = _ramp(f, 144, gait.first + 2)
        load = _ramp(f, 141, 149) - _ramp(f, 149, gait.first + 1)
        shorten = trim * _ramp(f, 148, gait.first + 2)
        calf.scale.y = 1 - shorten / calf.bone.length
        calf.keyframe_insert(data_path="scale", index=1, frame=f, group=calf.name)
        phi = (f - gait.first) * pi / gait.step
        # Stance runs from heel strike to the next foot landing. The centre
        # of mass moves towards the supporting leg before the other toe lifts.
        swing = gait.lead * cos(phi) * u
        shift = gait.lead * sin(phi + .25) * _ramp(f, gait.first - 4, gait.first + 4)
        bob = sin(phi - .24) ** 2 * u
        arm_swing = gait.lead * cos(phi - .26) * carry
        carrier = math.degrees(turn_angle(key, f))
        hip_yaw = (align - angle) * _ramp(f, 146, 166) - carrier - 4.8 * swing
        chest_yaw = (shoulders - angle) * _ramp(f, 143, 164) - carrier + 3.6 * arm_swing
        aim = (gaze - angle) * _ramp(f, 139, 162) - carrier + .72 * arm_swing
        aim -= .041 * angle * (_ramp(f, 150, 161) - _ramp(f, 161, 174))
        tilt = 2.45 * shift - 1.4 * gait.lead * load
        pelvis = Quaternion(_UP, radians(hip_yaw)) @ Quaternion(forward, radians(tilt))
        delta = stand * load + across * (gait.sway * shift) + forward * (.014 * load)
        rise = {"07": .008, "blue": -.003, "red": .002, "pearl": -.003, "amber": .001}[key]
        z = rise * u - .026 * (u - bob) - .013 * load
        for suffix, side in sides:
            ik = "CTRL_Ankle" + suffix
            ankle, rot = _ankle(f, side, gait, hips, pb[ik].bone, across, forward)
            move(ik, ankle - pb[ik].bone.head_local)
            turn(ik, rot)
            pole = "CTRL_Knee" + suffix
            # Guide the knee along the opening step and let the support
            # knee unwind later. Both knees face down the lane by toe-off.
            lead = side == gait.lead
            guide = _ramp(f, 145 if lead else 149, gait.first if lead else 166)
            target = hips + forward * .36 + across * (.113 * side) - _UP * .44
            move(pole, (target - pb[pole].bone.head_local) * guide)
            hip, length = steps[suffix]
            if side > 0:
                length -= shorten
            leg = hips + delta + pelvis @ hip - ankle
            reach = sqrt(max(0, length**2 - leg.x**2 - leg.y**2)) - leg.z
            z = min(z, reach - .0028 * carry)
        delta.z = z
        path.append(delta)
        turn("hips", pelvis)

        # Straighten out of the posed lean, then counterbalance the pelvis.
        lean = {"07": 5.6, "blue": 3.1, "pearl": 0, "red": 0, "amber": 0}[key] * u
        twist = chest_yaw - hip_yaw
        turn("spine", _rotation(2.65 * u + 1.6 * load, lean - 1.7 * shift, .56 * twist))
        turn("chest", _rotation(-.6 * u + .36 * bob, -.66 * shift, .44 * twist))
        look = aim - chest_yaw
        turn("neck", _rotation(-.85 * load, -.4 * tilt, .38 * look))
        turn("head", _rotation(-2.1 * load + .60 * bob, .7 * shift - .56 * lean, .62 * look))
        for suffix, side in sides:
            shrug = 7.5 * carry if key == "07" and side < 0 else 0.
            turn("clavicle" + suffix, _rotation(
                -.68 * bob, shrug + .79 * side * shift, 1.24 * arm_swing
            ))
            turn("earring" + suffix, _rotation(3 * swing, 2.3 * shift, 1.4 * bob))
        if key == "07":
            # Lift the board clear ahead of the step. A small counter-swing
            # and a delayed tilt let the pole settle in the grip.
            lift = _ramp(f, 141, 154)
            move("CTRL_Wrist.R", Vector((
                -.014 * lift + .025 * shift, -.046 * lift - .037 * arm_swing,
                .071 * lift + .010 * bob + .37 * min(0, z) * lift,
            )))
            turn("CTRL_Wrist.R", _rotation(1.3 * swing, 2.9 * lift, -7 * lift + 1.9 * shift))
            turn("board", _rotation(.84 * arm_swing, .84 * shift, 1.2 * shift))
            turn("pass", _rotation(5.4 * arm_swing, 7.4 * shift, 3.8 * shift))
            turn("curls", _rotation(2.6 * swing, .6 * bob, 2.4 * shift))
            continue

        # The free wrist travels on an arc, rising more on the forward
        # swing. Keep enough elbow flex to avoid snapping into IK extension.
        amplitude = {"blue": .104, "pearl": .131, "red": .112, "amber": .119}[key]
        for suffix, side in sides:
            if key == "blue" and side < 0:
                move("CTRL_Wrist.R", Vector((
                    -.013 * carry, -.026 * arm_swing, .031 * carry + .009 * bob
                )))
                turn("CTRL_Wrist.R", _rotation(1.7 * swing, 1.3 * shift, 2 * bob))
                continue
            pendulum = side * gait.lead * cos(phi - .36)
            back = amplitude * pendulum
            arc = .011 + (back - .041) ** 2 / .92 - .010 * pendulum
            arc += .0025 * side * sin(phi - .66)
            wrist = Vector((
                side * (.014 + .004 * pendulum**2), back - .016, arc
            )) * carry
            hand = _rotation(
                11 * side * gait.lead * cos(phi - .55) * carry,
                -2.8 * side * carry, 2.6 * shift
            )
            if key == "red" and side < 0:
                # Lower the hand past the hem before the first backswing.
                # Keep some bend while the wrist clears the side of the hip.
                release = _ramp(f, 143, 159)
                wrist += rest * (1 - release)
                wrist.z += .010 * (_ramp(f, 149, 157) - _ramp(f, 157, 165))
                move("CTRL_Elbow.R", pole_out * (1 - release))
                hand = _rotation(-3, -11, -9).slerp(hand, release)
            move("CTRL_Wrist" + suffix, wrist)
            turn("CTRL_Wrist" + suffix, hand)

        if key == "blue":
            parasol = pb["parasol"]
            parasol.rotation_quaternion = Quaternion(
                (0, 1, 0), radians(14 * carry - 3.2 * shift)
            )
            parasol.keyframe_insert(data_path="rotation_quaternion", frame=f, group="Parasol")
        elif key == "pearl":
            turn("waves", _rotation(-1.4 * swing, 1.2 * shift, 1.7 * swing))
        elif key == "amber":
            turn("waves", _rotation(-1.9 * bob, 1.6 * shift, 2.3 * arm_swing))

    # Smooth the vertical trajectory, then distribute any required reach
    # correction over neighbouring keys so the knee never snaps straight.
    height = [v.z for v in path]
    for _ in range(3):
        height = [height[0], *(
            .25 * a + .5 * b + .25 * c
            for a, b, c in zip(height, height[1:], height[2:])
        ), height[-1]]
    correction = [max(0., z - v.z) for v, z in zip(path, height)]
    for i, delta in enumerate(path):
        f = 139 + i
        lower = max(
            correction[j] * (1 - _ramp(abs(i - j), 0, 5))
            for j in range(max(0, i - 4), min(len(path), i + 5))
        )
        delta.z = height[i] - lower
        move("hips", delta)

    (eyes,) = (o for o in arm.children if o.name.endswith(" | Eyes"))
    blink = eyes.data.shape_keys.key_blocks["Blink"]
    for mark in {
        "amber": (149, 198, 248),
        "07": (151, 217, 269),
        "red": (150, 203, 267),
        "blue": (155, 214, 277),
        "pearl": (153, 204, 266),
    }[key]:
        for df, val in [(-3, 0), (-1, 0.8), (0, 1), (1, 0.85), (3, 0.21), (5, 0)]:
            blink.value = val
            blink.keyframe_insert(data_path="value", frame=mark + df, group="Blink")
