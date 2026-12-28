"""Fuel rig, low-profile jacks and release signals for the compact pit box."""

from functools import lru_cache
from math import atan2, hypot, pi, sin

import numpy as np

from . import crew_tools
from .car_mesh import _Mesh, _shell
from .crew_motion import Part, _at, _point, _proportions, _watch_parts, ease
from .pit_compact import (
    _mix,
    _pulse,
    _stride,
    compact_body,
    compact_pose,
    hose_sections,
    lift_at,
)

_STEEL = 0x9EA4A1
_RUBBER = 0x242929
_RED = 0xD74A2C
_YELLOW = 0xECA52F
_HOSE_END = (0, -0.34, 0.07)
_FUEL_GRIPS = ((-0.084, -0.263, 0.098), (0.036, -0.133, 0.046))
_FUEL_STOP = _at(-0.35, -1.92, 0.77, yaw=0.17, pitch=-0.51)
_FUEL_FEET = ((-0.53, -2.41, 0.11), (-0.19, -2.54, -0.19))
_VALVE = (0.38, 0.39, 0.91)
_FUEL_STEPS = (
    (-0.091, 0.087, 0, -0.52, -1.78, 0.14),
    (0.087, 0.205, 1, 0.04, -1.38, -0.21),
    (0.205, 0.304, 0, -0.38, -1.10, -0.07),
    (0.754, 0.832, 0, -0.53, -1.70, 0.15),
    (0.832, 0.929, 1, *_FUEL_FEET[1]),
    (0.929, 0.993, 0, *_FUEL_FEET[0]),
)
_CHIEF_FEET = ((-0.19, 0.10, 0.22), (0.178, -0.13, -0.28))
_CHIEF_STEPS = (
    (0.13, 0.52, 1, 0.33, -0.38, -0.40),
    (0.52, 1.0, 0, -0.014, -0.17, 0.10),
    (1.08, 1.28, 0, *_CHIEF_FEET[0]),
    (1.28, 1.52, 1, *_CHIEF_FEET[1]),
)


@lru_cache(maxsize=1)
def _equipment():
    nozzle, port, stand, board, jack, piston, valve = (_Mesh() for _ in range(7))
    nozzle.rod((0, 0.012, 0), (0, -0.101, 0), 0.036, _STEEL, caps=True)
    nozzle.rod((0, -0.036, 0), (0, -0.17, 0.057), 0.053, _YELLOW, caps=True)
    nozzle.rod((0, -0.156, 0.049), _HOSE_END, 0.057, _STEEL, caps=True)
    nozzle.rod((-0.088, -0.263, 0.098), (0.088, -0.263, 0.098), 0.025, _RUBBER, caps=True)
    nozzle.rod((-0.088, -0.263, 0.098), (0, -0.242, 0.076), 0.015, _STEEL)
    nozzle.rod((0, -0.313, 0.07), _HOSE_END, 0.058, 0x988565, caps=True)
    port.rod((0, -0.012, 0), (0, 0.007, 0), 0.058, _STEEL, caps=True)
    port.rod((0, -0.015, 0), (0, -0.011, 0), 0.043, _RUBBER, caps=True)
    stand.box((0, 0, 0.032), (0.24, 0.27, 0.064), _RUBBER)
    stand.rod((0, 0, 0.065), (0, 0, 0.79), 0.025, _STEEL, n=8, caps=True)
    stand.rod((-0.08, 0, 0.80), (0.08, 0, 0.80), 0.026, _RUBBER, caps=True)
    board.rod((0, 0, -0.57), (0, 0, 0.42), 0.016, 0xF1E4BF, n=9)
    board.rod((0, 0, -0.16), (0, 0, 0.16), 0.022, _RUBBER, n=9)
    crew_tools.brake_disc(board, 0, 0.51)
    jack.box((0, -0.37, 0.054), (0.25, 0.77, 0.055), _RED)
    jack.box((0, -0.62, 0.085), (0.212, 0.20, 0.027), _RED)
    jack.rod((0, -0.09, 0.06), (0, 0, 0.06), 0.08, _STEEL, n=12, caps=True)
    for y in (-0.66, -0.15):
        jack.rod((-0.16, y, 0.047), (0.16, y, 0.047), 0.017, _STEEL, caps=True)
        for sign in (-1, 1):
            jack.rod((0.122 * sign, y, 0.046), (0.166 * sign, y, 0.046),
                     0.046, _RUBBER, n=14, caps=True)
    piston.rod((0, 0, -0.085), (0, 0, -0.01), 0.043, _STEEL, n=12)
    piston.box((0, 0, -0.008), (0.166, 0.181, 0.024), _RUBBER)
    valve.box((0, 0, 0.023), (0.26, 0.22, 0.048), _RUBBER)
    valve.rod((0, 0, 0.04), (0, 0, 0.88), 0.032, _STEEL, n=10)
    valve.box((0, 0, 0.86), (0.105, 0.111, 0.078), _RED)
    valve.rod((0, 0, .895), (0, 0, .912), .035, _YELLOW, n=10, caps=True)
    return {name: m.finish() for name, m in zip(
        ("Nozzle", "Fuel port", "Nozzle stand", "Paddle", "Jack frame", "Saddle", "Lift valve"),
        (nozzle, port, stand, board, jack, piston, valve), strict=True,
    )}


def _part(name, model):
    return Part(name, ("compact", name), _equipment()[name], model)


def _port(body, skirt):
    if skirt:
        position, axis = (-0.18, -0.63, 0.524), (0, 0.34, -0.94)
    else:
        position, normal = _shell(-0.175, -1.19, 0.010)
        axis = -np.asarray(normal)
    direction = body[:3, :3] @ axis
    yaw = atan2(-direction[0], direction[1])
    pitch = atan2(direction[2], hypot(*direction[:2]))
    return _at(*_point(body, position), yaw=yaw, pitch=pitch)


def _filler(kit, clock, dock, attention, number):
    feet, weight = _stride(clock, _FUEL_FEET, _FUEL_STEPS)
    support = _mix(feet[0][:3, 3], feet[1][:3, 3], 0.27 + 0.48 * weight)
    walk = ease(clock, -0.091, 0.30) - ease(clock, 0.769, 0.982)
    bend = ease(clock, 0.16, 0.36) - ease(clock, 0.731, 0.885)
    lock = ease(clock, 0.274, 0.383) - ease(clock, 0.721, 0.797)
    carry = ease(clock, 0.0, 0.107) - ease(clock, 0.849, 0.953)
    if dock is not None:
        # The port insertion starts only once the fitter has closed the gap.
        grip_height = 0.91 + 0.07 * walk - 0.14 * bend
        at_belt = np.array((support[0] - 0.03, support[1] + 0.562, grip_height))
        lip = dock[:3, 3] - 0.14 * (1 - lock) * dock[:3, 1]
        approach = _mix(_mix(_FUEL_STOP[:3, 3], at_belt, carry), lip, lock)
        yaw = atan2(-dock[0, 1], dock[1, 1])
        pitch = atan2(dock[2, 1], hypot(*dock[:2, 1]))
        nozzle = _at(*approach, yaw=_mix(0.17, yaw, lock),
                     pitch=_mix(_mix(-0.51, -0.16, carry), pitch, lock))
        yield _part("Nozzle", nozzle)
        hose = _point(nozzle, _HOSE_END)
        pull = 0.10 * walk
        yield from hose_sections("Fuel/Hose", (
            (-1.13, -2.84, 0.89), (-0.87, -2.65, 0.32),
            (-0.50, -2.53 + pull, 0.09), (-0.09, -2.39 + 2.2 * pull, 0.16),
            (hose[0] + 0.06, hose[1] - 0.22, hose[2] * 0.57), hose,
        ), rubber_radius=3.4)
        yield _part("Nozzle stand", _at(-0.31, -2.12))
        yield _part("Fuel port", dock)
        grip = ease(clock, -0.144, -0.038) - ease(clock, 0.940, 0.998)
    else:
        nozzle = _FUEL_STOP
        grip = 0.0
    size = _proportions(kit)
    hip_z = 0.871 - 0.235 * bend - 0.042 * walk - 0.043 * _pulse(clock, 0.74, 0.82, 0.90)
    hips = (support[0] - 0.015 * bend, support[1] + 0.072 * bend, hip_z)
    idle = ((support[0] - 0.25, support[1] + 0.20, 0.97 * size.leg),
            (support[0] + 0.26, support[1] + 0.13, 0.93 * size.leg))
    hands = tuple(_mix(np.array(a), _point(nozzle, offset), grip)
                  for a, offset in zip(idle, _FUEL_GRIPS, strict=True))
    lean = 0.12 + 0.235 * walk + 0.39 * bend
    joints = compact_pose(
        "carrier", hips, lean, 0.16 * (1 - grip), -0.20 - 0.39 * grip, feet, hands,
        twist=0.16 * walk, pelvis=0.18 * walk, tuck=0.41 * lock, size=size,
    )
    yield from _watch_parts(compact_body("Fuel", "carrier", kit, np.eye(4), joints),
                            attention, 0.85 * (1 - grip), number)


def _chief(kit, release, departure, jack, attention, number, approach):
    base = _at(2.76, -1.51, yaw=0.41)
    handoff = release + 0.54 * ease(departure, 0.12, 0.96)
    feet, weight = _stride(handoff, _CHIEF_FEET, _CHIEF_STEPS)
    support = _mix(feet[0][:3, 3], feet[1][:3, 3], 0.29 + 0.42 * weight)
    check_front = _pulse(jack, .75, .84, .91)
    check_rear = _pulse(jack, .31, .52, .71)
    controls = _pulse(jack, .006, .058, .139) + _pulse(jack, .861, .907, .950)
    recover = 1 - ease(departure, 0.73, 1.0)
    release *= recover
    sweep = ease(departure, 0.32, 0.63)
    pos = np.array((-0.31, 0.31, 1.02))
    pos += support * np.array((0.49, 0.62, 0))
    pos += release * np.array((0.12, -0.10, 0.49))
    pos[2] += 0.033 * approach
    pos[2] -= 0.33 * sweep * recover
    board = _at(*pos, yaw=0.90 - 0.22 * release,
                pitch=-0.21 + 0.75 * release - 0.37 * sweep * recover)
    wave = np.array((support[0] + 0.23, support[1] + 0.30, 1.10))
    stop = ease(approach, 0.14, 0.78)
    wave += stop * np.array((0.13, 0.13, 0.22))
    raised = release * (1 - sweep)
    wave += raised * np.array((0.17, -0.10, 0.28))
    wave[0] += 0.075 * raised * sin(23 * departure + release * 4)
    wave[2] -= 0.23 * sweep * recover
    wave = _mix(wave, np.array(_VALVE), controls)
    hips = (support[0], support[1] + 0.035, 0.88 - 0.05 * stop - 0.08 * controls)
    joints = compact_pose(
        "chief", hips, 0.10 + 0.18 * controls + 0.12 * stop - 0.08 * release,
        0.48 - 0.86 * release - 0.37 * check_front + 0.55 * check_rear,
        -0.08 - 0.32 * controls - 0.16 * check_front,
        feet, (pos, wave), twist=0.18 - 0.23 * release, size=_proportions(kit),
    )
    yield from _watch_parts(compact_body("Chief", "chief", kit, base, joints), attention,
                            0.60 * (1 - controls) * (1 - release), number)
    yield _part("Paddle", base @ board)
    if jack >= -0.49:
        yield _part("Lift valve", base @ _at(*_VALVE[:2]))


def _jacks(phase, chassis):
    feed = ease(phase, -0.01, 0.055) - ease(phase, 0.936, 0.997)
    high = lift_at(phase)
    # Keep the chassis between the saddles. After lowering, park the frames
    # beyond the nose and gearbox, clear of the old tyres and the exit track.
    for x, parked, height, yaw in ((1.95, 2.68, 0.15, pi / 2),
                                   (-1.52, -2.30, 0.204, -pi / 2)):
        pose = _at(_mix(parked, x, feed), 1.10 * (1 - feed), yaw=yaw)
        contact = ease(phase, 0.026, 0.055) - ease(phase, 0.943, 0.964)
        level = _point(chassis, (x, 0, height))[2] if chassis is not None else height + high
        saddle = _mix(0.099, level, contact)
        yield _part("Jack frame", pose)
        yield _part("Saddle", pose @ _at(0, 0, saddle))


def _fuel_clock(visit, phase, outgoing):
    if outgoing:
        return 1.0
    pump = visit.fuel
    if visit.phase != "service" or pump is None:
        return -0.16
    if visit.tyre is not None:
        return pump if pump > 0 else _mix(-0.16, 0.0, ease(phase, 0.894, 1.0))
    if visit.wait and visit.repair_seconds < 0.75:
        if visit.service_age <= 0.75:
            return -0.16
        # The service clock includes the roll up to the box. Rescale the
        # remaining fill time so the fitter starts at the nozzle stand.
        delay = 0.75 - visit.repair_seconds
        age = visit.service_age - visit.repair_seconds
        pump *= (age - delay) / (age - pump * delay)
    return _mix(-0.16, 1.0, pump)


def attendants(kit, visit, phase, chassis, attention, handover=False):
    """The paddles, nozzle and fingers share contact poses throughout the stop."""
    outgoing = visit.phase in ("out", "merge")
    depart = visit.progress if outgoing else 0.0
    service = visit.phase == "service"
    approach = ease(visit.progress, 0.41, 0.96) if visit.phase == "in" else 0.0
    if service:
        approach = 1 - ease(visit.service_age, 0.03, 0.55)
        if visit.wait:
            approach = ease(visit.service_age, 0.30, 0.68) * (1 - ease(visit.service_age, 0.75, 1.17))
    pump = visit.fuel
    fuel_clock = _fuel_clock(visit, phase, outgoing)
    dock = _port(chassis, visit.car.skirt) if pump is not None and chassis is not None else None
    # The fuel port stays on the car. The filler pays out hose only inside the stall.
    yield from _filler(kit, fuel_clock, dock, attention, visit.car.number)
    if visit.tyre is not None or (getattr(visit, "jam", None) and visit.jam.phase == "release"):
        yield from _jacks(phase, chassis)
    released = ease(visit.progress, 0.914, 1.0) if service else float(outgoing)
    if pump is not None:
        released *= ease(fuel_clock, 0.805, 0.973)
    if visit.tyre is not None:
        released *= ease(phase, 0.94, 0.997)
    if handover and service and visit.service_age < 0.75:
        # Complete the previous release while the next car rolls up.
        released = 1.0
        depart = visit.service_age / 0.75
    jack = phase if visit.tyre is not None else -1.0
    yield from _chief(kit, released, depart, jack, attention, visit.car.number, approach)
