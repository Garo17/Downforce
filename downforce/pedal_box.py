"""DF-89 floor-hinged pedals, master cylinders and chassis footwell."""

from math import atan2, cos, hypot, pi, sin

from .car_mesh import _Mesh
from .dashboard_1989_mesh import CARBON, _fastener
from .scene3d import rotation

# Clutch, brake, accelerator. The two-pedal box has a wider brake and
# independent foot positions either side of the steering column.
MANUAL = (-0.105, -0.005, 0.099)
PADDLES = (None, -0.076, 0.076)
PIVOT = (1.001, 0.101)  # X and Z in the chassis, metres
TRAVEL = (0.35, 0.19, 0.36)
_INK, _ALLOY, _STEEL, _GOLD = 0x111620, 0xB8C0C6, 0x505966, 0xBA8F54
_STRIPE = (0xF5BD45, 0xE65038, 0x48C6AF)


def pedal_pose(index, lateral, pressure):
    """From a flat sole facing +X to the pedal's current contact plane."""
    model = rotation(y=0.14 + TRAVEL[index] * pressure)
    model[:3, 3] = (PIVOT[0] + 0.015, lateral, PIVOT[1]) - 0.015 * model[:3, 0]
    return model


def pushrod_pose(pedal):
    """Slide the piston into its fixed cylinder as the pedal arm swings."""
    head = pedal @ (0.021, 0, 0.153, 1)
    dx, dz = 1.130 - head[0], 0.251 - head[2]
    model = rotation(y=-atan2(dz, dx))
    model[:3, 0] *= hypot(dx, dz)
    model[:3, 3] = head[:3]
    return model


def pushrod_mesh():
    m = _Mesh()
    m.rod((0, 0, 0), (1, 0, 0), 0.006, _ALLOY, n=12, shine=0.8)
    return m.finish()


def _outline(x, half, bottom, top, bevel):
    for sign, z in ((1, top), (-1, top), (-1, bottom), (1, bottom)):
        direction = 1 if z == top else -1
        for i in range(4):
            a = (i if sign == direction else 3 - i) * pi / 6
            yield x, sign * (half - bevel + bevel * cos(a)), z + direction * bevel * (sin(a) - 1)


def pedal_mesh(index, wide=False):
    """Rounded, drilled shoe on a pivot arm. The tread is at local X=0."""
    mesh = _Mesh()
    half = (0.036, 0.048 if wide else 0.039, 0.033)[index]
    bottom = 0.065 if index == 2 else 0.121
    top = 0.257
    mesh.rod((0.015, -0.025, 0), (0.015, 0.025, 0), 0.011, _STEEL, caps=True)
    mesh.box((0.014, 0, 0.097), (0.018, 0.022, 0.194), _STEEL)
    mesh.box((0.016, 0, 0.166), (0.020, 0.035, 0.067), _INK)
    mesh.rod((0.021, -0.021, 0.153), (0.021, 0.021, 0.153), 0.008, _GOLD, caps=True)
    last = None
    for x, cut, col in ((0.012, 0.002, _STEEL), (0.004, 0, _STEEL), (0.001, 0.002, 0xE0E5E9)):
        ring = list(_outline(x, half - cut, bottom + cut, top - cut, 0.009))
        if last is None:
            mesh.face(col, ring)
        else:
            for i in range(len(ring)):
                mesh.face(col, (last[i - 1], last[i], ring[i], ring[i - 1]), 0.52)
        last = ring
    mesh.face(_ALLOY, ring[::-1], 0.39)
    mesh.box((0.0005, 0, top - 0.012), (0.001, 2 * half - 0.015, 0.007), _STRIPE[index])
    # Black recesses and a bright countersunk edge.
    for row in range(7 if index == 2 else 5):
        for y in (-half + 0.012, 0, half - 0.012):
            z = top - 0.029 - row * 0.020
            for x, radius, colour in ((0.0006, 0.0062, _STEEL), (0.0002, 0.0045, _INK)):
                mesh.rod((0.002, y, z), (x, y, z), radius, colour, n=10, caps=True)
    return mesh.finish()


def footwell_mesh(paddles):
    """Folded carbon tub, heel tray, linkage mounts and braided lines."""
    m = _Mesh()
    # The side walls taper towards the front bulkhead.
    for side in (-1, 1):
        last = None
        for x, width in ((0.15, 0.242), (0.68, 0.224), (1.04, 0.199), (1.19, 0.188)):
            section = [(x, side * (width - inset), z) for inset, z in (
                (width, 0.078), (0.040, 0.078), (0.003, 0.115), (0, 0.380), (0.025, 0.433), (0.025, 0.73)
            )]
            if last is not None:
                for i in range(1, len(section)):
                    m.face(0x323B48, (last[i - 1], section[i - 1], section[i], last[i]), CARBON)
            last = section
        # A rigid brake line with brass unions and retaining clips.
        for h, radius, colour in ((0.290, 0.007, _INK), (0.266, 0.004, _ALLOY)):
            for a, b, r, col in ((0.50, 1.17, radius, colour), (1.112, 1.145, 0.011, _GOLD)):
                m.rod((a, (0.238 - 0.055 * a) * side, h), (b, (0.238 - 0.055 * b) * side, h),
                      r, col, n=10, caps=True)
        for x in (0.73, 0.88, 1.046):
            m.box((x, (0.238 - 0.055 * x) * side, 0.278), (0.017, 0.023, 0.046), _STEEL)
        m.rod((0.51, 0.214 * side, 0.365), (1.18, 0.182 * side, 0.365), 0.006, 0xC0C7CD)
    m.box((1.197, 0, 0.402), (0.020, 0.418, 0.665), 0x202630, CARBON)
    m.box((1.17, 0, 0.294), (0.026, 0.338, 0.260), 0x39414C)
    m.box((1.155, 0, 0.285), (0.012, 0.310, 0.215), 0x242C37)
    for z in (0.330, 0.357):
        m.box((1.145, 0, z), (0.008, 0.303, 0.007), _STEEL)
    for z in (0.181, 0.405):
        for y in (-0.156, -0.055, 0.055, 0.156):
            _fastener(m, 1.157, y, z)
    m.box((0.885, 0, 0.086), (0.503, 0.318, 0.013), 0x606975, 0.48)
    m.box((0.880, 0, 0.096), (0.203, 0.306, 0.017), 0x343B44)
    for i in range(-8, 9):
        m.box((0.88, i * 0.0178, 0.105), (0.201, 0.007, 0.002), 0x151A21)
    for y in PADDLES if paddles else MANUAL:
        if y is None:
            continue
        for radius, x, col in ((0.042, 1.144, _STEEL), (0.035, 1.124, _INK), (0.019, 1.115, _GOLD)):
            m.rod((1.152, y, 0.251), (x, y, 0.251), radius, col, n=16, caps=True)
        for sign in (-1, 1):
            m.box((1.016, y + sign * 0.030, 0.102), (0.046, 0.010, 0.025), _ALLOY)
        m.rod((1.016, y - 0.038, 0.101), (1.016, y + 0.038, 0.101), 0.006, _GOLD, caps=True)
    return m.finish()
