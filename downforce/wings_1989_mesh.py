"""DF-89 wings. Dimensions in metres, using the 1989 1.50 / 1.00 m span limits."""

from typing import NamedTuple

from .car_mesh import _circle, _unit
from .constructors_1989 import BLACK, BLUE, NAVY, RED, WHITE, team_for
from .livery_1989 import lettering

_CARBON, _ALLOY = 0x141C26, 0x778190


class _Layout(NamedTuple):
    # Front leading and trailing edges at the tips, then endplate heights.
    lead: float
    tail: float
    chin: float
    crest: float
    # Cut back the lower leading corner of the rear plate and set flap depth.
    cut: float
    chord: float
    split: bool = False


# Approximate street-circuit trims. The short flap on the 640 exposes more
# mainplane, the 101 has tall front fences and the CG891 rolls down at the tips.
_LAYOUT = {
    "FW13": _Layout(2.315, 1.845, 0.163, 0.308, 0.074, 0.210, True),
    "640": _Layout(2.257, 1.893, 0.148, 0.269, 0.118, 0.186),
    "B189": _Layout(2.300, 1.838, 0.187, 0.319, 0.052, 0.219, True),
    "101": _Layout(2.342, 1.821, 0.227, 0.365, 0.036, 0.212),
    "BT58": _Layout(2.294, 1.823, 0.178, 0.328, 0.097, 0.181),
    "ORE-1": _Layout(2.302, 1.871, 0.166, 0.291, 0.064, 0.197),
    "A11": _Layout(2.335, 1.860, 0.196, 0.316, 0.126, 0.207),
    "CG891": _Layout(2.269, 1.859, 0.141, 0.253, 0.143, 0.194, True),
    "M189": _Layout(2.317, 1.877, 0.159, 0.287, 0.049, 0.202),
    "JS33": _Layout(2.325, 1.839, 0.207, 0.321, 0.082, 0.215),
    "BMS189": _Layout(2.285, 1.848, 0.176, 0.275, 0.101, 0.189),
    "LC89": _Layout(2.331, 1.832, 0.194, 0.329, 0.086, 0.198),
    "MP4/5": _Layout(2.297, 1.840, 0.172, 0.300, 0.041, 0.226, True),
}

_MARKS = {
    "FW13": ("SONITEC", RED),
    "640": ("SLICK", WHITE),
    "B189": ("SOTTO", WHITE),
    "101": ("SONITEC", NAVY),
    "BT58": ("AUTOLOGIC", NAVY),
    "ORE-1": ("PMS", WHITE),
    "CG891": ("RIVIERA", NAVY),
    "M189": ("CASH", BLACK),
    "JS33": ("PMS", WHITE),
    "MP4/5": ("FOSSIL", BLACK),
}


def _paint(code, base, trim, ink):
    """Mainplane, flap and endplate at each end, then the rear number."""
    dark = _CARBON
    return {
        "FW13": (WHITE, base, base, WHITE, WHITE, base, WHITE),
        "640": (dark, dark, dark, dark, dark, dark, WHITE),
        "B189": (trim, trim, trim, base, base, dark, WHITE),
        "101": (base, base, base, base, base, base, trim),
        "BT58": (trim, base, trim, base, trim, trim, WHITE),
        "ORE-1": (base, trim, base, base, base, base, WHITE),
        "A11": (base, trim, base, base, base, trim, WHITE),
        "CG891": (base, base, base, base, base, base, ink),
        "M189": (trim, base, base, trim, trim, base, WHITE),
        "JS33": (base, trim, base, base, base, base, WHITE),
        "BMS189": (trim, trim, trim, base, trim, dark, WHITE),
        "LC89": (base, trim, BLUE, BLUE, WHITE, BLUE, RED),
        "MP4/5": (base, dark, base, base, base, trim, WHITE),
    }[code]


# Counterclockwise in the x-z plane. The shallow upper surface and curved
# underside meet at a sharp trailing edge, five points round from the nose.
_SECTION = (
    (0, 0),
    (0.024, 0.024),
    (0.11, 0.031),
    (0.34, 0.027),
    (0.72, 0.013),
    (1, 0),
    (0.72, -0.046),
    (0.39, -0.081),
    (0.19, -0.083),
    (0.057, -0.059),
    (0.009, -0.027),
)


def _blade(m, side, root, tip, paint, underside=None, *, cap=True):
    """Each station gives half-span and the x,z of the leading and trailing edges."""

    def section(y, x, z, tail, height):
        return [
            (x + u * (tail - x), side * y, z + u * (height - z) + h * (x - tail))
            for u, h in _SECTION
        ]

    a, b = section(*root), section(*tip)
    if root[0] and cap:
        m.face(paint if underside is None else underside, a if side > 0 else a[::-1])
    # The endplates enclose the outer tips, and the rear halves share a root.
    for i in range(len(a)):
        corners = []
        for j in (i - 1, i):
            lo, hi = (i - 1, i) if j == 5 else (j - 1, (j + 1) % len(a))
            dx, dy, dz = (q - p for p, q in zip(a[j], b[j]))
            for ring in (a, b):
                tx, _, tz = (q - p for p, q in zip(ring[lo], ring[hi]))
                normal = _unit((tz, (dz * tx - dx * tz) / dy, -tx))
                corners.append((*ring[j], *normal))
        quad = (corners[0], corners[1], corners[3], corners[2])
        m.face(
            underside if underside is not None and 6 <= i <= 9 else paint,
            [v[:3] for v in quad],
            0.56,
            [v[3:] for v in quad],
        )


def _plate(m, y, half, profile, colour, edge):
    """Extrude a convex counterclockwise side elevation across the car."""
    a = [(x, y - half, z) for x, z in profile]
    b = [(x, y + half, z) for x, z in profile]
    m.face(colour, a, 0.5)
    m.face(colour, b[::-1], 0.5)
    for i in range(len(a)):
        m.face(edge, (a[i - 1], b[i - 1], b[i], a[i]), 0.55)


def _fasteners(m, side, y, screws):
    normal = (0, side, 0)
    for x, z in screws:
        for radius, offset, colour in ((0.012, 0.001, 0x202834), (0.007, 0.002, 0xCED0C8)):
            points = [(x + u * radius, side * (y + offset), z + v * radius) for u, v in _circle(6)]
            m.face(colour, points, 0.78, [normal] * 6)


def _panel(m, s, y, colour, points):
    m.face(colour, [(x, s * y, z) for x, z in points], 0.5, [(0, s, 0)] * len(points))


def _on_plane(root, tip, centre, width):
    """Map the lettering to the broad 34–72% chord face, including sweep."""
    (a, h), (b, k) = _SECTION[3:5]

    def point(u, v):
        y = centre - width * u
        t = abs(y) / tip[0]
        x, z, back, high = (p + t * (q - p) for p, q in zip(root[1:], tip[1:]))
        f = 0.5 + 0.86 * v
        chord, camber = a + (b - a) * f, h + (k - h) * f
        return x + chord * (back - x), y, z + chord * (high - z) + camber * (x - back) + 0.002

    p, q, r = point(0, 0), point(0, 0.5), point(0.5, 0)
    slope = (q[2] - p[2]) / (p[0] - q[0])
    roll = ((r[2] - p[2]) + slope * (r[0] - p[0])) / (p[1] - r[1])
    return point, _unit((slope, roll, 1))


def _front(m, s, code, layout, paint, trim, number):
    from .car_1989_mesh import _number

    main, flap, fence = paint
    lead, tail = layout.lead, layout.tail
    high, low = layout.crest, layout.chin
    # The mainplane runs through the underside of the nose. The flap is
    # mounted on an inboard stay, its tip fastened to the outer fence.
    root = (0, 2.349, 0.127, 1.968, 0.166)
    tip = (0.737, lead, 0.111, 1.955, 0.155)
    if code == "CG891":
        elbow = (0.580, 2.303, 0.121, 1.972, 0.169)
        _blade(m, s, root, elbow, main, _CARBON)
        _blade(m, s, elbow, tip, main, _CARBON, cap=False)
    else:
        _blade(m, s, root, tip, main, _CARBON)
    _blade(
        m,
        s,
        (0.227, 2.019, 0.196, 1.871, 0.245),
        (0.737, 2.004, 0.184, tail, high - 0.034),
        flap,
    )
    _plate(
        m,
        s * 0.239,
        0.007,
        ((2.034, 0.153), (1.98, 0.203), (1.942, 0.214), (1.982, 0.156)),
        _CARBON,
        _ALLOY,
    )
    profile = (
        (lead + 0.028, 0.088),
        (lead + 0.025, low - 0.028),
        (lead - 0.005, low),
        (tail + 0.086, high),
        (tail, high),
        (tail - 0.022, high - 0.024),
        (tail - 0.022, 0.093),
        (tail, 0.068),
        (lead + 0.007, 0.068),
    )
    _plate(m, s * 0.738, 0.008, profile, fence, fence)
    # A wider, deeper skid and inset skirt on the BT58.
    width = 0.095 if code == "BT58" else 0.052
    m.box(
        ((lead + tail) / 2, s * (0.749 - width / 2), 0.066),
        (lead - tail + 0.042, width, 0.016),
        _CARBON,
    )
    if code == "BT58":
        _plate(
            m,
            s * 0.663,
            0.005,
            (
                (lead, 0.07),
                (lead - 0.024, 0.123),
                (tail + 0.05, 0.149),
                (tail, 0.116),
                (tail, 0.07),
            ),
            _CARBON,
            _ALLOY,
        )
    elif code == "A11":
        _panel(
            m,
            s,
            0.747,
            trim,
            ((tail - 0.02, 0.114), (lead, 0.114), (lead - 0.113, 0.187), (tail - 0.02, 0.187)),
        )
    elif code == "101":
        lettering(
            m,
            "SONITEC",
            trim,
            lambda u, v: (2.054 + s * u * 0.339, s * 0.748, 0.231 + v * 0.059),
            (0, s, 0),
        )
    elif code == "LC89":
        point, normal = _on_plane(root, tip, s * 0.448, 0.218)
        _number(m, number, point, RED, normal)
    elif code in ("FW13", "MP4/5"):
        lettering(m, *_MARKS[code], *_on_plane(root, tip, s * 0.460, 0.412))

    _fasteners(
        m,
        s,
        0.7475,
        ((lead - 0.063, 0.111), (1.976, 0.155), (2.004, 0.186), (tail + 0.017, high - 0.041)),
    )


def _rear(m, s, code, layout, paint, trim, number):
    from .car_1989_mesh import _number

    main, flap, end, digit = paint
    # Twin pylons climb from the transaxle through the beam wing. Their
    # upper edges are buried in the underside of the mainplane.
    _plate(
        m,
        s * 0.093,
        0.011,
        ((-1.278, 0.292), (-1.253, 0.734), (-1.333, 0.760), (-1.431, 0.278)),
        _CARBON,
        _ALLOY,
    )

    def blade(colour, x, z, tail, height):
        root, tip = (0, x, z, tail, height), (0.487, x, z, tail, height)
        # The painted flaps are also visible from the chase camera.
        _blade(m, s, root, tip, colour, _CARBON if z < 0.8 else colour)
        return root, tip

    slot = -1.604 + layout.chord
    blade(_CARBON, -1.302, 0.566, -1.583, 0.622)
    root, tip = blade(main, -1.169, 0.716, slot - 0.043, 0.810)
    if s > 0 and code in _MARKS:
        # One mark spans the two halves of the rear mainplane.
        name, ink = _MARKS[code]
        width = min(0.77, 0.103 * len(name))
        lettering(m, name, ink, *_on_plane(root, tip, 0, width))
    if layout.split:
        blade(flap, slot, 0.821, -1.521, 0.897)
        blade(flap, -1.502, 0.911, -1.604, 0.969)
    else:
        blade(flap, slot, 0.822, -1.604, 0.969)

    cut = layout.cut
    _plate(
        m,
        s * 0.488,
        0.008,
        (
            (-1.119, 0.627 + cut * 0.5),
            (-1.119, 0.944 - cut * 0.3),
            (-1.133 - cut * 0.27, 0.996),
            (-1.603, 0.996),
            (-1.627, 0.979),
            (-1.627, 0.592),
            (-1.574, 0.532),
            (-1.148 - cut, 0.509),
            (-1.130 - cut * 0.6, 0.534),
        ),
        end,
        end,
    )
    if code == "M189":
        for z in (0.560, 0.635):
            _panel(
                m,
                s,
                0.498,
                trim,
                ((-1.585, z), (-1.190, z), (-1.190, z + 0.016), (-1.585, z + 0.016)),
            )
    elif code == "FW13":
        _panel(
            m, s, 0.498, trim, ((-1.593, 0.57), (-1.190, 0.57), (-1.166, 0.647), (-1.496, 0.647))
        )
    _fasteners(m, s, 0.4975, ((-1.156, 0.722), (-1.318, 0.57), (-1.531, 0.606), (-1.577, 0.951)))
    _number(
        m,
        number,
        lambda u, v: (-1.379 + u * s * 0.339, 0.498 * s, 0.801 + v * 0.253),
        digit,
        (0, s, 0),
    )


def wings(m, base, trim, number, ink):
    code = team_for(number).code
    layout = _LAYOUT[code]
    paints = _paint(code, base, trim, ink)
    for s in (-1, 1):
        _front(m, s, code, layout, paints[:3], trim, number)
        _rear(m, s, code, layout, paints[3:], trim, number)
