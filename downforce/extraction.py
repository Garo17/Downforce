"""Two helmeted rescuers on the wall side of the cockpit during the lift."""

from functools import lru_cache
from math import pi, sin

import numpy as np

from . import crew_rig as rig
from . import human_mesh as human
from .car_mesh import _Mesh
from .crew_motion import ease
from .human_heads import Head
from .human_mesh import INK, IVORY, METAL
from .medical_crew import _face, _point, _pose, _turn
from .medical_mesh import _text
from .recovery_crew import _at, _helmet, _meshes

_RED, _GOLD, _NAVY = 0xC52D1F, 0xFFD737, 0x1B3043
_GEAR = human.Uniform(
    _RED, IVORY, yoke=_NAVY, trousers=_NAVY, gloves=0xFFE9BF, long_sleeves=True
)
_HEADS = (
    Head(0xA36346, 0x30231D, 53, cap=0, headset=True, microphone=True),
    Head(0xDF9965, 0x532F22, 60, cap=0, moustache=True),
)


def _jacket(m):
    for side in (-1, 1):
        y = 0.146 * side
        m.box((0, y, 0.215), (0.254, 0.017, 0.045), _GOLD)
        m.box((0, y + side * 0.01, 0.215), (0.252, 0.006, 0.024), IVORY)
        m.box((0, y, 0.395), (0.268, 0.018, 0.081), _NAVY)
        _text(
            m, "RESCUE", (0, y + 0.012 * side, 0.395), 0.224, 0.044, IVORY, (0, side, 0)
        )
        x = side * 0.124
        m.box((x, 0.151, 0.295), (0.063, 0.032, 0.081), _NAVY)
        m.box((x, 0.169, 0.311), (0.053, 0.008, 0.021), IVORY)
        m.rod((x, 0.134, 0.447), (x, 0.073, 0.533), 0.02, _GOLD)
        m.box((0.192 * side, 0.01, 0.075), (0.061, 0.132, 0.13), INK)
    m.box((0, 0.149, 0.081), (0.091, 0.021, 0.057), METAL)
    m.box((0, 0.162, 0.081), (0.059, 0.009, 0.033), INK)


@lru_cache(maxsize=1)
def kit():
    workwear = _meshes()
    data = {key: workwear[key] for key in ("shoe", "shin", "thigh")}
    for i, face in enumerate(_HEADS):
        m = _Mesh()
        m.ball((0, 0, 0), (0.196, 0.144, 0.137), _NAVY, 0.08, 12, 6)
        m.vertices.extend(human._shirt(_GEAR, face.skin, _jacket))
        human._limb(
            m,
            (0, 0, 0.51),
            (0, 0.018, 0.67),
            [(0, 0.073, face.skin), (1, 0.058, face.skin)],
        )
        data["torso", i] = m.finish()
        data["head", i] = _helmet(i, badge="RES", wearer=face, colour=(IVORY, _RED)[i])
    upper, lower = _Mesh(), _Mesh()
    human._upper_arm(upper, np.zeros(3), (0, rig.UPPER_ARM, 0), None, _GEAR)
    human.forearm(lower, (0, 0, 0), (0, rig.FOREARM - 0.022, 0), None, _GEAR)
    for pos, shade in ((0.121, _GOLD), (0.143, IVORY), (0.165, _GOLD)):
        upper.rod((0, pos - 0.012, 0), (0, pos + 0.012, 0), 0.081, shade, n=12)
    data["upper_arm"] = upper.finish()
    data["forearm"] = lower.finish()
    for name, side in (("left_hand", -1), ("right_hand", 1)):
        data[name] = rig._glove("gun", side, _GEAR)
    return data


def _support(index, scene, side, t, jacket, legs, terrain):
    # Approach single file from behind the rear wing. The ankles remain
    # between the bodywork and the barrier as the crew lean over the driver.
    head = index == 0
    walk_in = ease(t, -8.7 if head else -9.4, -4.4 if head else -5.2)
    walk_out = ease(t, 2.3 if head else 3.1, 6.7 if head else 7.6)
    position = walk_in - walk_out
    weight = ease(t, -0.12, 1.1)
    reach = ease(t, -4.2, -2.7) - ease(t, 1.15, 1.78)
    home = -3.62 if head else -2.78
    mark = -0.299 - 0.183 * weight if head else 0.584 - 0.101 * weight
    x = home + (mark - home) * position
    p = _point(scene.patient, x, side * (1.191 - 0.236 * position))
    p[2] = terrain.sample(*p[:2])
    care = _point(
        scene.patient, -0.064 if head else 0.487, side * 0.20, 0.722 if head else 0.622
    )
    hold = (
        _point(jacket, 0, side * 0.155, 0.443)
        if head
        else _point(legs, 0.411, side * 0.112, 0.051)
    )
    target = care + ease(t, 0, 0.83) * (hold - care)
    yaw = _face(target - p)
    direction = scene.patient[:3, 0] * (-1 if walk_out else 1)
    base = _at(p, _turn(_face(direction), yaw, ease(position, 0.69, 1.0)))
    grips = [target + base[:3, 0] * s * 0.101 for s in (-1, 1)]
    lean = 0.074 + reach * (0.952 - 0.536 * weight + 0.015 * sin(t * 4 + index))
    walking = min(1, 2.25 * sin(pi * position))
    joints = _pose(
        base,
        target,
        x - home,
        walking,
        grips,
        reach,
        reach * (0.206 - 0.197 * weight),
        lean,
        0.098 * reach,
    )
    for name, matrix in joints.items():
        if name in ("torso", "head"):
            key = (name, index)
        elif name.endswith("_hand"):
            key = name
        else:
            key = name.split("_", 1)[1]
        yield key, base @ matrix


def parts(scene, side, t, jacket, legs, terrain):
    """Share the driver's actual jacket and leg transforms on either verge."""
    for i, (start, stop) in enumerate(((-8.7, 6.7), (-9.4, 7.6))):
        if start <= t < stop:
            yield from _support(i, scene, side, t, jacket, legs, terrain)
