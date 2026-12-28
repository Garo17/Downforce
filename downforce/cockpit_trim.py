"""Driver-eye trim for the DF-89 scuttle, in chassis coordinates."""

from math import pi, sin, sqrt

from .car_mesh import _Mesh, _unit

ACRYLIC = -16
_RUBBER = 0x14191E
_HALF_WIDTH = 0.205


def tub_x(y):
    return 0.508 - 0.104 * (y / 0.35) ** 2


def tub_z(y):
    return 0.663 - 0.058 * (y / 0.35) ** 2


def _foot(y, dx=0, dz=0):
    return tub_x(y) + 0.026 + dx, y, tub_z(y) + dz


def windscreen_mesh(height):
    """One clear sheet with a curved tip and rounded ends in the rubber seal."""
    m = _Mesh()
    last = None
    for i in range(-32, 33):
        u = sin(i * pi / 64)
        y = _HALF_WIDTH * u
        rise = 0.002 + (height - 0.002) * (1 - 0.18 * u**2) * sqrt(1 - u**4)
        row = []
        for j in range(7):
            h = rise * j / 6
            # Turn the last few mm up into the airflow. The derivative of
            # the rake gives a smooth reflection across the curved sheet.
            bend = (h / height) ** 3
            dx = h * (-0.57 + 0.09 * bend)
            slope = -0.57 + 0.36 * bend
            normal = _unit((-1, -2 * y * (0.104 - 0.058 * slope) / 0.35**2, slope))
            # Millimetres to the cut edge, height above the seal, span.
            row.append(
                (*_foot(y, dx, h), *normal, (rise - h) * 1000, h * 1000, u, ACRYLIC)
            )
        if last:
            for j in range(6):
                a, b = last[j : j + 2]
                c, d = row[j : j + 2]
                m.vertices.extend((a, b, c, c, b, d))
        last = row
    return m.finish()


def _screen_seal(m):
    # Rubber extrusion and a thin retaining strip on the driver's side.
    # Only the opaque parts of the assembly cast a shadow.
    profile = (
        (0.005, -0.002, _RUBBER),
        (0.004, 0.004, _RUBBER),
        (0.002, 0.006, 0x41494E),
        (-0.004, 0.006, _RUBBER),
        (-0.006, 0.005, 0x30373B),
        (-0.007, 0.0035, 0x697377),
        (-0.007, 0.001, 0x30373B),
        (-0.009, -0.001, _RUBBER),
    )
    last = None
    for i in range(-24, 25):
        y = _HALF_WIDTH * i / 24
        row = [_foot(y, dx, dz) for dx, dz, _ in profile]
        if last:
            for j, (_, _, colour) in enumerate(profile[1:], 1):
                m.face(colour, (last[j - 1], last[j], row[j], row[j - 1]), 0.23)
        if abs(i) == 24:
            m.face(_RUBBER, row, 0.2)
        last = row

    for y in (-0.181, -0.122, -0.054, 0.054, 0.122, 0.181):
        last = None
        for dx, dz, colour in (
            (-0.015, -0.001, _RUBBER),
            (-0.014, 0.002, 0x50565B),
            (-0.009, 0.006, 0x686D70),
            (-0.008, 0.013, 0x43494F),
            (-0.006, 0.014, 0xA4A8A1),
            (-0.004, 0.004, 0x2D3438),
        ):
            edge = [_foot(y + dy, dx, dz) for dy in (-0.006, 0.006)]
            if last:
                m.face(colour, (*last, *reversed(edge)), 0.47)
            last = edge
        for x0, x1, r, colour, n in (
            (-0.006, -0.009, 0.0038, _RUBBER, 12),
            (-0.009, -0.010, 0.0031, 0xAFB2AD, 10),
            (-0.010, -0.0103, 0.0014, 0x23282E, 6),
        ):
            m.rod(_foot(y, x0, 0.009), _foot(y, x1, 0.009), r, colour, n=n, caps=True)


def _loom(m, side):
    """Route the harness in the gap between the vent and the scuttle screws."""

    def cable(y, depth, offset=0):
        return tub_x(y) - depth, side * y, tub_z(y) - 0.0355 + offset

    start = cable(0.244, -0.001)
    m.rod(start, cable(0.244, 0.002), 0.0048, _RUBBER, n=12, caps=True)
    m.rod(cable(0.244, 0.002), cable(0.244, 0.003), 0.0034, 0x454A50, n=10, caps=True)
    for offset, r, colour in (
        (-0.0007, 0.0020, 0x34393B),
        (0.0019, 0.00095, 0xB46237 if side < 0 else 0xB79857),
    ):
        last = start
        for y, depth in (
            (0.244, 0.004),
            (0.247, 0.006),
            (0.258, 0.006),
            (0.274, 0.004),
            (0.291, 0.005),
            (0.304, 0.006),
            (0.317, 0.004),
            (0.321, -0.002),
        ):
            point = cable(y, depth, offset)
            m.rod(last, point, r, colour, n=7, shine=0.23)
            last = point
    for y, depth in ((0.257, 0.006), (0.294, 0.005), (0.316, 0.004)):
        a, b = cable(y - 0.0014, depth), cable(y + 0.0014, depth)
        m.rod(a, b, 0.0034, 0x818682, n=10, shine=0.43, caps=True)


def scuttle_trim(m):
    _screen_seal(m)
    for side in (-1, 1):
        _loom(m, side)
