"""Bring two axle trolleys through the garage doors for each pit order."""

from functools import lru_cache
from math import pi, sin

import numpy as np

from . import garage_mesh, pedestrian_mesh, pit_compact
from .car_1989_mesh import _number
from .car_mesh import _Mesh, wheel_mesh
from .crew_motion import Part, WheelChange, _at, _body, _proportions, ease
from .scene3d import WHEEL_NAMES, rotation, tyre_half_width
from .stint import WET

_DOOR = -8.74
_DOCK = -3.70
HANDOFF = 0.42


@lru_cache(maxsize=48)
def _plate(number, compound, returning):
    """A team's car number, compound stripe and red reject tag on the cart."""
    m = _Mesh()
    colour = (0xEEEEDE, 0xF4B529, 0xE24230, 0x229DE3)[compound]
    m.box((0, 1.546, 0.435), (0.65, 0.038, 0.47), 0xA72519 if returning else 0x1C2736)
    m.box((0, 1.568, 0.624), (0.65, 0.018, 0.098), colour)
    _number(m, number, lambda u, v: (u * 0.425, 1.569, 0.39 + v * 0.305),
            0xFFFCEB, (0, 1, 0))
    return m.finish()


def _cart(name, base, colour, variant, now, distance, movement, label):
    kit = variant, colour, "tyres"
    bones = garage_mesh.pose(variant, "tyres", distance, movement, now,
                             yaw=0.16 * sin(now * 2.4 + variant), pitch=-0.22)
    for bone, mesh in garage_mesh.rig(*kit).items():
        if bone not in garage_mesh.LOAD:
            yield Part(f"{name}/{bone}", ("garage", *kit, bone), mesh, base @ bones[bone])
    yield Part(f"{name}/plate", ("delivery plate", *label), _plate(*label), base)


@lru_cache(maxsize=8)
def _bay(index, extended):
    if not extended:
        return pit_compact.Corner(index, 0).spare(False)
    change = WheelChange(0)
    _, (x, y), _ = change.positions(index < 2)
    model = _at(x, y if index % 2 else -y, 0.306 if index < 2 else 0.344)
    change.position_spare(model, index)
    return model


def _carry(index, stack, phase, extended):
    """Lift the upper wheel first and go around the car to the opposite bay."""
    far = index % 2
    start = 0 if far else 0.115
    t = max(0.0, (phase - start) / (HANDOFF - start))
    bay = _bay(index, extended)
    if t >= 1:
        return bay
    lift = ease(t, 0, 0.19)
    down = ease(t, 0.80, 1)
    along = ease(t, 0.43 if far else 0.10, 0.90)
    across = ease(t, 0.10, 0.52 if far else 0.86)
    centre = stack[:3, 3].copy()
    centre[0] += (bay[0, 3] - centre[0]) * along
    centre[1] += (bay[1, 3] - centre[1]) * across
    centre[2] += (1.18 - centre[2]) * lift + (bay[2, 3] - 1.18) * down
    upright = ease(t, 0.14, 0.80)
    wheel = rotation(x=(1 - upright) * pi / 2)
    wheel[:3, :3] = wheel[:3, :3] @ bay[:3, :3]
    wheel[:3, 3] = centre
    return wheel


def _runner(view, colour, index, wheel, phase):
    """Support the tread with both gloves, then step back from the wheel bay."""
    far = index % 2
    start = 0 if far else 0.115
    t = (phase - start) / (HANDOFF - start)
    if t <= 0 or phase >= 0.83:
        return
    kit = colour, view.wren, view.crew_variant
    size = _proportions(kit)
    x, y, z = wheel[:3, 3]
    side = 1 if far else -1
    back = ease(phase, HANDOFF, 0.83)
    release = ease(phase, HANDOFF, 0.47)
    # The near pair approach from behind the trolley. The far pair
    # back away from the stack, keeping the load between their hands.
    # In the short box there is a tool wall behind the crew. Follow it
    # towards a doorway, keeping clear of the other car's parked carts.
    end = 1 if index < 2 else -1
    frame = _at(x + end * 8.6 * back, y + side * (0.50 + 0.44 * release),
                yaw=(pi if far else 0) - side * end * pi / 2 * release)
    movement = ease(t, 0.03, 0.18) - ease(t, 0.8, 1) + ease(phase, 0.43, 0.52)
    distance = (7.2 if far else 3.4) * min(1, t) + 8.6 * back
    feet = tuple(pedestrian_mesh._foot(sign, (-distance / 1.3 + offset) % 1, 1.3,
                                       movement, size.leg) for sign, offset in ((-1, 0), (1, 0.5)))
    crouch = min(1, max(0, (1.04 - z) / 0.73)) * (1 - release)
    grip = 0.275 if index < 2 else 0.307
    palms = [np.array((sign * grip, 0.41 - 0.26 * release,
                       z + 0.15 + (0.73 - z) * release)) for sign in (-1, 1)]
    joints = pit_compact.compact_pose(
        "carrier", (0, 0, 0.91 - 0.38 * crouch), 0.13 + 0.63 * crouch,
        0, -0.25, feet, palms, size=size,
    )
    body = _body if view.crew89 else pit_compact.compact_body
    yield from body(WHEEL_NAMES[index] + " fitter", "carrier", kit, frame, joints,
                    "fresh_alt" if far else "fresh")


def _stack(index, slot, vintage, y, extended):
    x = (1 if index < 2 else -1) * (3.58 + 1.15 * slot)
    width = tyre_half_width(index < 2, vintage)
    z = 0.20 + (1 + 2 * (index % 2)) * width
    stack = _at(x, y + garage_mesh.LOAD_Y, z, pitch=pi / 2)
    stack[:3, :3] = stack[:3, :3] @ _bay(index, extended)[:3, :3]
    return stack


def _set(view, colour, car, code, compound, slot, progress, returning, phase=None):
    number = car + 7
    vintage = view.vintage
    if phase is not None:
        progress = 1 - ease(phase, 0.21, 0.76)
    distance = (_DOCK - _DOOR) * ease(progress, 0, 1)
    movement = ease(progress, 0, 0.12) - ease(progress, 0.88, 1)
    for axle, side in enumerate((1, -1)):
        x = side * (3.58 + 1.15 * slot)
        name = f"Order {number:02} {code}/" + ("Rear" if axle else "Front")
        if progress or phase is None:
            yield from _cart(name, _at(x, _DOOR + distance), colour, 2 * slot + axle,
                             view.elapsed, distance, movement, (number, compound, returning))
        if phase is not None and phase >= 0.83:
            continue
        front = axle == 0
        wet = compound == WET
        for level in (0, 1):
            index = 2 * axle + level
            y = _DOCK if phase is not None else _DOOR + distance
            stack = _stack(index, slot, vintage, y, view.crew89)
            model = stack if phase is None else _carry(index, stack, phase, view.crew89)
            if phase is None or phase < HANDOFF:
                key = ("delivery tyre", front, wet, vintage, number)
                mesh = wheel_mesh(front, wet, vintage=vintage, number=number, servicing=vintage)
                yield Part(f"{name}/{WHEEL_NAMES[index]}", key, mesh, model)
            if phase is not None and not view.crew89:
                yield from _runner(view, colour, index, model, phase)


def deliveries(view, colour):
    for order in view.staging:
        returning = order.phase == "return"
        progress = 1 - order.progress if returning else order.progress
        yield from _set(view, colour, order.car, order.set_id, order.compound,
                        order.slot, progress, returning)
    job = view.box
    if not job or not job.prepared or job.tyre is None or job.tyre >= 0.9:
        return
    car = job.car.number - 7
    if any(order.car == car for order in view.staging):
        return
    yield from _set(view, colour, car, job.prepared, job.compound, car % 2,
                    1, False, view.transfer_phase)


def fitters(view, colour, crew):
    """On the large team the existing four fitters collect the new set."""
    phase = view.transfer_phase
    if phase is None or not 0 < phase < 0.47:
        yield from crew
        return
    poses = {}
    slot = (view.box.car.number - 7) % 2
    for index in range(4):
        start = 0 if index % 2 else 0.115
        blend = ease(phase, start, start + 0.065) - ease(phase, HANDOFF, 0.47)
        if not blend:
            continue
        stack = _stack(index, slot, view.vintage, _DOCK, True)
        wheel = _carry(index, stack, phase, True)
        for runner in _runner(view, colour, index, wheel, min(HANDOFF, phase)):
            poses[runner.name] = runner.model, blend
    for part in crew:
        if part.name in poses:
            model, blend = poses[part.name]
            part = part._replace(model=part.model + blend * (model - part.model))
        yield part
