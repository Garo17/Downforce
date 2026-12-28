"""A face-to-face sale with two animated grips and a level, supported tray."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, hypot, pi, sin

import numpy as np

from . import crew_rig
from . import pedestrian_mesh as people
from .car_mesh import _Mesh
from .scene3d import rotation

DISTANCE = 1.04
_CASH_GRIP = 0.113
_SELLER_CUP_GRIP = (0.069, -0.054, 0.072)


@lru_cache(maxsize=1)
def banknote():
    """An unbranded two-sided banknote, with its long dimension along Y."""
    mesh = _Mesh()
    mesh.box((0, 0, 0), (0.0014, 0.126, 0.062), 0xA7BC56, 0.03)
    for side in (-1, 1):
        x = side * 0.0008
        for tint, y, z, width, height in (
            (0x328454, 0.0, 0.0, 0.115, 0.049),
            (0x86B76B, 0.0, 0.0, 0.100, 0.040),
            (0xE5CE73, 0.023, 0.0, 0.028, 0.033),
            (0x467C46, -0.032, 0.004, 0.018, 0.009),
            (0x467C46, -0.032, -0.008, 0.018, 0.004),
        ):
            x += side * 0.0001
            corners = [
                (x, y + i * width / 2, z + j * height / 2)
                for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))
            ]
            mesh.face(tint, corners[::side], 0.03)
    return mesh.finish()


def _placed(position, yaw=0.0, roll=0.0, pitch=0.0):
    matrix = rotation(yaw, y=roll, x=pitch)
    matrix[:3, 3] = position
    return matrix


def _offset(matrix, local):
    return matrix[:3, 3] + matrix[:3, :3] @ local


def _ease(beat, start, stop):
    return people._smooth(min(1.0, max(0.0, (beat - start) / (stop - start))))


def _mix(a, b, weight):
    """Interpolate nearby wrist frames, rebuilding perpendicular axes."""
    mixed = a + weight * (b - a)
    x, y = mixed[:3, 0], mixed[:3, 1]
    x /= np.linalg.norm(x)
    y -= x * np.dot(x, y)
    y /= np.linalg.norm(y)
    mixed[:3, 2] = np.cross(x, y)
    return mixed


def _wrist(beat, keys):
    for (start, a), (stop, b) in pairwise(keys):
        if beat <= stop:
            return _mix(a, b, _ease(beat, start, stop))
    return keys[-1][1]


def _arm(bones, size, prefix, side, hand):
    torso = bones["torso"]
    shoulder = _offset(torso, size.shoulder(side))
    palm = hand[:3, 3]
    upper, lower = crew_rig.UPPER_ARM * size.arm, crew_rig.FOREARM * size.arm
    pole = (0.29 * side, -0.80, -0.72)
    elbow = crew_rig._joint(shoulder, palm, upper, lower, pole)
    bones[prefix + "upper_arm"] = crew_rig._bone(shoulder, elbow, upper, hanging=True)
    bones[prefix + "forearm"] = crew_rig._bone(elbow, palm, lower, hanging=True)
    bones[prefix + "hand"] = hand


def _look_at(bones, target, weight, nod):
    head = bones["head"]
    x, y, z = target - head[:3, 3]
    yaw = max(-0.49, min(0.49, atan2(-x, y)))
    pitch = max(-0.54, min(0.18, atan2(z, hypot(x, y))))
    bones["head"] = _placed(head[:3, 3], weight * yaw, pitch=weight * pitch + nod)


def _cash_hands(note):
    """Flat vendor fingers and the shopper's thumb pinch opposite edges."""
    seller = note @ _placed((0, -_CASH_GRIP, -0.010), roll=-0.23)
    buyer = note @ _placed((0, _CASH_GRIP, 0.015), pi, roll=0.19)
    return seller, buyer


def _cash_path(beat, vendor, buyer, seller_size, buyer_size, buyer_frame):
    seller_hip = vendor["torso"][2, 3]
    buyer_hip = buyer["torso"][2, 3]
    buyer_z = buyer_frame[2, 3]

    # The buyer pays with their left hand so both arms meet beside the tray.
    take = _placed(
        _offset(buyer_frame, (-0.226 * buyer_size.torso[0], 0.204, buyer_hip - 0.084)),
        yaw=-0.20,
        pitch=-0.21,
    )
    show = _placed((0.273, 0.728, buyer_hip + buyer_z + 0.220), -0.13, pitch=-0.13)
    pass_bill = _placed((0.270, 0.558, seller_hip + 0.342), -0.12, pitch=-0.045)
    withdraw = _placed((0.302, 0.376, seller_hip + 0.304), -0.28, pitch=0.19)
    pocket = _placed(
        (0.237 * seller_size.torso[0], 0.199, seller_hip + 0.017), -0.45, pitch=0.66
    )
    steps = (
        (0.47, take),
        (1.0, show),
        (2.0, pass_bill),
        (2.42, withdraw),
        (3.0, pocket),
    )
    note = _wrist(beat, steps)
    seller_grip, buyer_grip = _cash_hands(note)
    receive, offer = _cash_hands(pass_bill)
    file_away, _ = _cash_hands(pocket)
    _, reach_pocket = _cash_hands(take)
    visible = _ease(beat, 0.47, 0.70) * (1 - _ease(beat, 2.79, 3.0))
    if visible > 0:
        # Uncover the bill from a pocket, keeping its held edge attached.
        edge = (0.063 if beat <= 2.0 else -0.063) * note[:3, 1].copy()
        note[:3, 3] += (1 - visible) * edge
        note[:3, :3] *= visible
    else:
        note = None
    return note, seller_grip, buyer_grip, receive, offer, file_away, reach_pocket


def _tray(vendor, beat):
    tray = vendor["tray"].copy()
    brace = _ease(beat, 0.08, 0.87) * (1 - _ease(beat, 5.53, 6.0))
    tray[:3, 3] += brace * np.array((-0.156, -0.038, -0.014))
    # Glide the left hand under the weight as the right hand lets go.
    grip = people._TRAY_HAND * (-1, 1, 1) + brace * np.array((0.160, 0.018, 0))
    return tray, _placed(_offset(tray, grip))


def _cup(beat, stock, carry):
    raised = stock + np.array((0.035, 0.018, 0.164))
    pass_cup = np.array((0.012, 0.600, stock[2] + 0.116))
    yaw = pi + 0.25
    if beat <= 4.0:
        return _placed(stock)
    if beat <= 4.42:
        lift = _ease(beat, 4.0, 4.42)
        return _placed(stock + lift * (raised - stock), 0.24 * lift)
    if beat <= 5.0:
        extend = _ease(beat, 4.42, 5.0)
        return _placed(
            raised + extend * (pass_cup - raised), 0.24 + extend * (yaw - 0.24)
        )
    settle = _ease(beat, 5.0, 6.0)
    return _placed(pass_cup + settle * (carry[:3, 3] - pass_cup), yaw - 0.25 * settle)


def _serving_hand(cup):
    return _placed(cup[:3, 3] + _SELLER_CUP_GRIP, 0.73, roll=-1.11, pitch=0.09)


def _receiving_hand(cup):
    hand = cup.copy()
    hand[:3, 3] = _offset(cup, -people._CUP_HAND)
    return hand


def pose(seller_variant, buyer_variant, beat, now, dz=0.0):
    """Return vendor bones, buyer bones, the cup and the optional bill.

    The buyer is at (0, DISTANCE, dz) facing back towards the vendor. Each
    character's bones are in their own frame. Both props are in the vendor's
    frame. Use the customer rig from beat 5 and draw the separate cup.
    The buyer's usual drink bone is supplied from beat 5 for rig parity.
    """
    vendor = people.pose(seller_variant, "vendor", 0, 0, now)
    buyer = people.pose(buyer_variant, "customer" if beat >= 5.0 else "fan", 0, 0, now)
    buyer_frame = _placed((0, DISTANCE, dz), pi)
    fan_frame = _placed((0, DISTANCE, -dz), pi)
    if beat <= 0.0:
        return vendor, buyer, _placed(_offset(vendor["tray"], people.SALE_SLOT)), None

    carry = buyer_frame @ buyer["drink"] if beat >= 5.0 else None
    if beat >= 6.0:
        return vendor, buyer, carry, None

    seller_size = people._LOOKS[seller_variant].size
    buyer_size = people._LOOKS[buyer_variant].size
    tray, brace_hand = _tray(vendor, beat)
    stock = _offset(tray, people.SALE_SLOT)
    cup = _cup(beat, stock, carry)
    note, take, pay, receive, offer, file_away, pocket = _cash_path(
        beat, vendor, buyer, seller_size, buyer_size, buyer_frame
    )
    handle = _placed(_offset(tray, people._TRAY_HAND))
    grasp = _serving_hand(_placed(stock))
    grasp_high = grasp.copy()
    grasp_high[:3, 3] += (0.100, -0.001, 0.098)
    pass_cup = _cup(5.0, stock, carry)
    release = _serving_hand(pass_cup)
    clear = release.copy()
    clear[:3, 3] += (0.126, -0.145, 0.004)
    restock = handle.copy()
    restock[:3, 3] += (0.083, 0.020, 0.058)
    if beat <= 2.0:
        seller_hand = _wrist(beat, ((0.48, handle), (2.0, receive)))
    elif beat <= 3.0:
        seller_hand = take
    elif beat <= 4.0:
        seller_hand = _wrist(beat, ((3.0, file_away), (3.58, grasp_high), (4.0, grasp)))
    elif beat <= 5.0:
        seller_hand = _serving_hand(cup)
    else:
        seller_hand = _wrist(
            beat, ((5.0, release), (5.29, clear), (5.63, restock), (6.0, handle))
        )

    idle_left = buyer["left_hand"]
    if beat <= 0.47:
        shopper_left = _wrist(beat, ((0.0, idle_left), (0.47, fan_frame @ pocket)))
    elif beat <= 2.0:
        shopper_left = fan_frame @ pay
    else:
        withdraw = offer.copy()
        withdraw[:3, 3] += (-0.016, 0.184, -0.097)
        shopper_left = _wrist(
            beat,
            ((2.0, fan_frame @ offer), (2.49, fan_frame @ withdraw), (3.46, idle_left)),
        )

    if beat < 5.0:
        reach = _receiving_hand(pass_cup)
        hover = reach.copy()
        hover[:3, 3] += (-0.020, 0.099, 0.032)
        shopper_right = _wrist(
            beat,
            (
                (4.02, buyer["right_hand"]),
                (4.58, fan_frame @ hover),
                (5.0, fan_frame @ reach),
            ),
        )
    else:
        shopper_right = fan_frame @ _receiving_hand(cup)
        buyer["drink"] = fan_frame @ cup

    vendor["tray"] = tray
    _arm(vendor, seller_size, "left_", -1, brace_hand)
    _arm(vendor, seller_size, "right_", 1, seller_hand)
    _arm(buyer, buyer_size, "left_", -1, shopper_left)
    _arm(buyer, buyer_size, "right_", 1, shopper_right)
    eye_contact = buyer_frame @ buyer["head"]
    seller_face = fan_frame @ vendor["head"]
    action = (take[:3, 3] + pay[:3, 3]) / 2
    action += _ease(beat, 2.82, 3.58) * (cup[:3, 3] + (0, 0, 0.13) - action)
    glance = _ease(beat, 0.10, 0.70) * (1 - _ease(beat, 5.0, 5.84))
    glance *= 1 - 0.84 * sin(pi * _ease(beat, 2.54, 3.57))
    buyer_target = _offset(fan_frame, action)
    _look_at(
        vendor,
        eye_contact[:3, 3] + glance * (action - eye_contact[:3, 3]),
        _ease(beat, 0.0, 0.59) * (1 - _ease(beat, 5.48, 6.0)),
        -0.105 * sin(pi * _ease(beat, 2.6, 3.47)),
    )
    _look_at(
        buyer,
        seller_face[:3, 3] + glance * (buyer_target - seller_face[:3, 3]),
        _ease(beat, 0.0, 0.58) * (1 - _ease(beat, 5.52, 6.0)),
        -0.13 * sin(pi * _ease(beat, 5.0, 5.81)),
    )
    return vendor, buyer, cup, note
