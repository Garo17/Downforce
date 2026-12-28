"""Low-nose DF-89 bodywork for the Adelaide field. All dimensions in metres."""

from functools import lru_cache
from itertools import pairwise
from math import sqrt

from .car_mesh import _circle, _Mesh, _unit
from .constructors_1989 import GOLD, NAVY, WHITE, team_for, windscreen_height
from .driver_1989_mesh import SIGMA_NUMBER, driver
from .driver_1989_suit import ShiftArm, TearoffArm, arm
from .livery_1989 import Finish, cover_marks, nose_marks, paint_for, side_marks
from .wings_1989_mesh import wings

__all__ = ["GOLD", "NAVY", "chassis", "livery"]
CARBON, BLACK, METAL = 0x141C26, 0x05090D, 0x778190


# Four points per quarter ellipse, starting at the left shoulder.
_ARC = ((1, 0), (sqrt(0.75), 0.5), (0.5, sqrt(0.75)), (0, 1))


def _section(x, centre, width, bottom, top, radius, rise):
    """Clockwise former in the y-z plane, with a flat deck and tighter lower corners."""
    points, normals = [], []
    for side, up in ((-1, 1), (1, 1), (1, -1), (-1, -1)):
        a, b = (radius, rise) if up > 0 else (min(radius, 0.046), min(rise, 0.036))
        z = top if up > 0 else bottom
        for c, s in _ARC if side != up else reversed(_ARC):
            points.append((x, centre + side * (width - a + a * c), z + up * b * (s - 1)))
            normals.append((side * c / a, up * s / b))
    return points, normals


def _join(m, a, b, colour, shine, start=None, end=None):
    for i in range(len(a)):
        normals = None if start is None else (start[i - 1], end[i - 1], end[i], start[i])
        points = (a[i - 1], b[i - 1], b[i], a[i])
        if isinstance(colour, Finish):
            colour.face(m, points, shine, normals)
        else:
            m.face(colour, points, shine, normals)


def _loft(m, sections, colour, *, open_front=False, shine=0.59):
    """Smooth along each rail as well as around the formers. Keep the caps sharp."""
    rings = [row[0] for row in sections]

    def cap(ring):
        tint = colour.at(ring[0][0], ring[0][2]) if isinstance(colour, Finish) else colour
        m.face(tint, ring, shine)

    cap(rings[0])
    previous = None
    for i, (ring, cross) in enumerate(sections):
        before, after = rings[max(i - 1, 0)], rings[min(i + 1, len(rings) - 1)]
        normals = []
        for (ny, nz), p, q in zip(cross, before, after, strict=True):
            nx = -(ny * (q[1] - p[1]) + nz * (q[2] - p[2])) / (q[0] - p[0])
            normals.append(_unit((nx, ny, nz)))
        if i:
            _join(m, rings[i - 1], ring, colour, shine, previous, normals)
        previous = normals
    if not open_front:
        cap(rings[-1][::-1])
    return rings[-1]


def _inlet(m, rim, lip, throat, back, trim):
    """Round the lip forward, then return the skin inside the duct."""
    _join(m, rim, lip, trim, 0.52)
    _join(m, lip, throat, trim, 0.4)
    _join(m, throat, back, CARBON, 0.1)
    m.face(BLACK, back[::-1], 0.03)


def _stud(m, x, y, z, radius=0.009):
    for r, h, colour in ((radius, 0, CARBON), (radius * 0.57, 0.001, 0xCED3D3)):
        m.face(colour, [(x + c * r, y + s * r, z + h) for c, s in _circle(6)], 0.74)


@lru_cache(maxsize=26)
def livery(number):
    """Team colours shared with the timing tower, cockpit and pit wall."""
    team = team_for(number)
    return tuple(tuple((c >> shift) & 255 for shift in (16, 8, 0)) for c in (team.base, team.trim))


def _number(m, number, point, colour, normal):
    """Forward-slanted two-digit block lettering on the sloped panel."""

    def stroke(x0, y0, x1, y1, shift=0):
        quad = [(x0, y0), (x1, y0), (x1 + shift, y1), (x0 + shift, y1)]
        pts = [point((x + offset + 0.1 * y) / 12, y / 10) for x, y in quad]
        m.face(colour, pts, 0.35, [normal] * 4)

    for offset, d in zip((-5.5, 0.5), divmod(number, 10), strict=True):
        if d == 1:
            stroke(1.8, -5, 3.6, 5)
            stroke(0, 2, 1.8, 3.7, 1.8)
            stroke(0, -5, 5, -3.4)
        elif d == 7:
            stroke(0, 3.3, 5, 5)
            stroke(0.2, -5, 2.2, 3.3, 2.8)
        else:
            if d != 4:
                stroke(0, 3.3, 5, 5)
                stroke(0, -5, 5, -3.3)
            if d:
                stroke(0, -0.85, 5, 0.85)
            if d in (0, 4, 5, 6, 8, 9):
                stroke(0, 0, 1.6, 5)
            if d in (0, 2, 6, 8):
                stroke(0, -5, 1.6, 0)
            if d not in (5, 6):
                stroke(3.4, 0, 5, 5)
            if d != 2:
                stroke(3.4, -5, 5, 0)


def _nose(m, team, paint, number):
    # Retain the common scuttle and wishbone pickups. The step is strongest
    # at the front bulkhead and dies away where the mainplane enters the tip.
    w, t, h, step, end = team.nose
    rows = (
        (0.49, 0.315, 0.075, 0.580, 0.091, 0.089),
        (0.63, 0.305, 0.075, 0.571, 0.087, 0.085),
        (0.86, w + 0.062, 0.078, 0.552, 0.076, 0.075),
        (1.12, w + 0.033, 0.082 + step * 0.54, 0.531, 0.066, 0.071),
        (1.42, w + 0.011, 0.085 + step, h, 0.059, 0.066),
        (1.64, w, 0.086 + step, h - 0.049, 0.052, 0.061),
        (2.06, w * 0.53 + t * 0.48, 0.092 + step * 0.37, h * 0.46 + 0.069, 0.043, 0.052),
        (end - 0.116, t + 0.029, 0.094, 0.214, 0.038, 0.045),
        (end - 0.043, t, 0.098, 0.176, 0.036, 0.037),
        (end - 0.011, t * 0.86, 0.107, 0.154, 0.029, 0.020),
        (end, t * 0.66, 0.116, 0.141, 0.022, 0.011),
    )
    _loft(m, [_section(x, 0, *profile) for x, *profile in rows], paint.nose)
    if team.code == "ORE-1":
        for a, b in pairwise(rows):
            normal = _unit((a[3] - b[3], 0, b[0] - a[0]))
            for width, col, dz in ((0.96, team.trim, 0.0015), (0.77, WHITE, 0.003)):
                m.face(
                    col,
                    [
                        (r[0], s * (r[1] - r[4]) * width, r[3] + dz)
                        for r, s in ((a, -1), (b, -1), (b, 1), (a, 1))
                    ],
                    0.5,
                    [normal] * 4,
                )
    a, b = rows[5:7]
    slope = (b[3] - a[3]) / (b[0] - a[0])

    def panel(u, v):
        x = 1.858 - v * 0.301
        return x, -u * 0.165, a[3] + (x - a[0]) * slope + (0.005 if team.code == "ORE-1" else 0.002)

    _number(m, number, panel, team.ink, _unit((-slope, 0, 1)))
    nose_marks(m, team, rows)
    # Duct ahead of the scuttle, flaring towards the driver. The raised
    # rear lip shades the slot, with a shallow ramp running into the nose.
    for x, z, width, col in ((0.892, 0.551, 0.076, CARBON), (0.905, 0.552, 0.064, BLACK)):
        m.face(
            col, [(x, -width, z), (1.091, -0.022, 0.536), (1.091, 0.022, 0.536), (x, width, z)], 0.1
        )
    m.face(
        paint.nose.at(0.9, 0.56),
        [
            (0.856, -0.081, 0.553),
            (0.907, -0.074, 0.564),
            (0.907, 0.074, 0.564),
            (0.856, 0.081, 0.553),
        ],
        0.53,
    )
    m.face(
        BLACK,
        [
            (0.907, -0.074, 0.549),
            (0.907, 0.074, 0.549),
            (0.907, 0.074, 0.564),
            (0.907, -0.074, 0.564),
        ],
        0.09,
    )
    # A demountable nose cone and paired quick-release fasteners.
    for i in (1, 5):
        x, w, _, z, r, _ = rows[i]
        m.face(
            CARBON,
            [
                (x + dx, side * (w - r), z + 0.002)
                for dx, side in ((-0.004, -1), (0.004, -1), (0.004, 1), (-0.004, 1))
            ],
        )
        for s in (-1, 1):
            _stud(
                m,
                x - 0.034,
                s * (w - r) * 0.73,
                z + 0.035 * (rows[i - 1][3] - z) / (x - rows[i - 1][0]) + 0.003,
            )


def _mirror(m, s, paint):
    """One faired housing on a black stalk, with rear-facing glass and gasket."""
    y = s * 0.439
    m.rod((0.433, s * 0.278, 0.522), (0.388, s * 0.409, 0.607), 0.013, CARBON)
    _loft(
        m,
        [
            _section(0.334, y, 0.095, 0.567, 0.656, 0.023, 0.019),
            _section(0.365, y, 0.096, 0.566, 0.657, 0.023, 0.021),
            _section(0.416, y, 0.087, 0.572, 0.651, 0.025, 0.021),
            _section(0.44, y, 0.061, 0.595, 0.632, 0.023, 0.016),
        ],
        paint,
    )
    for x, w, h, colour in ((0.332, 0.089, 0.039, CARBON), (0.330, 0.08, 0.031, 0x7DA1AF)):
        glass, _ = _section(x, y, w, 0.612 - h, 0.612 + h, 0.016, 0.014)
        m.face(colour, glass, 0.88)


def _screen(m, team):
    # A low wraparound wind deflector ahead of the wheel, with a tinted
    # upper edge. Some teams ran just the narrow lip on the scuttle.
    height = windscreen_height(team.code)
    for s in (-1, 1):
        curve = (
            (0.519, 0, 0.580),
            (0.509, 0.106, 0.580),
            (0.477, 0.169, 0.575),
            (0.428, 0.190, 0.568),
            (0.361, 0.207, 0.553),
        )
        rails = []
        for x, y, z in curve:
            rise = height * (x - 0.360) / 0.159
            rails.append(((x, s * y, z - 0.011), (x - rise * 0.48, s * y, z + rise)))
        for (a, b), (c, d) in pairwise(rails):
            m.face(0x324451, (a, b, d, c)[::-s], 0.84)
            m.rod(b, d, 0.003, 0x88969A, shine=0.85)
    if team.code in ("FW13", "640", "B189", "A11", "LC89", "ORE-1", "MP4/5"):
        m.rod((0.723, 0.063, 0.558), (0.723, 0.063, 0.587), 0.012, CARBON, caps=True)
        m.rod((0.723, 0.063, 0.587), (0.698, 0.063, 0.755), 0.003, BLACK)


def _tub(m, team, paint):
    m.box((0.14, 0, 0.195), (0.78, 0.565, 0.225), CARBON)
    _screen(m, team)
    # Form a radiused opening round the shoulders and elbows. Black padding
    # follows its inboard edge down from the hoop to the instrument binnacle.
    rails = (
        (-0.239, 0.13, 0.334, 0.657),
        (-0.147, 0.163, 0.331, 0.636),
        (-0.045, 0.187, 0.325, 0.596),
        (0.124, 0.198, 0.319, 0.557),
        (0.252, 0.199, 0.314, 0.546),
        (0.363, 0.182, 0.31, 0.553),
        (0.445, 0.161, 0.312, 0.571),
        (0.49, 0.113, 0.315, 0.580),
    )
    for s in (-1, 1):
        sections = []
        for x, a, b, z in rails:
            if team.code in ("CG891", "101", "M189", "640"):
                b -= 0.033 * min(1, (0.49 - x) / 0.18, (x + 0.239) / 0.17)
            flare = max(0, x - 0.363) / 0.127
            sections.append(
                _section(
                    x,
                    s * (a + b) / 2,
                    (b - a) / 2,
                    0.075,
                    z,
                    min(0.041 + 0.050 * flare, (b - a) * 0.44),
                    0.045 + 0.044 * flare,
                )
            )
        _loft(m, sections, paint.cockpit)
        lip = [(x, s * (max(a, 0.158) + 0.022), z - 0.006) for x, a, _, z in rails]
        for a, b in pairwise(lip):
            m.rod(a, b, 0.017, CARBON, shine=0.15)
        _mirror(m, s, paint.mirror)
    _loft(
        m,
        [
            _section(0.456, 0, 0.162, 0.356, 0.556, 0.059, 0.066),
            _section(0.50, 0, 0.193, 0.35, 0.577, 0.053, 0.054),
        ],
        CARBON,
        shine=0.12,
    )


def _sidepod(m, s, team, paint):
    w, h, x, r, inset, waist, slots = team.pods
    # A tangent panel for the lettering between the rear cut-in and the
    # inlet sweep. Long pods wrap forward to just behind the wishbones.
    end = max(0.143, x - max(0.095, 3 * inset))
    mouth = w - inset
    stations = (
        (-1.114, 0.151, 0.323, 0.244),
        (-0.922, 0.175, 0.358, 0.286),
        (-0.755, 0.197, waist, 0.307),
        (-0.661, 0.200, waist + 0.078, h - 0.069),
        (-0.592, 0.209, (w + waist) * 0.5 + 0.065, h - 0.031),
        (-0.518, 0.217, w - 0.025, h - 0.009),
        (-0.432, 0.221, w, h),
        (end, 0.248, w, h),
        (end + (x - end) * 0.50, 0.258, w - inset * 0.28, h - 0.004),
        (end + (x - end) * 0.85, 0.267, w - inset * 0.78, h - 0.011),
        (x, 0.282, mouth, h - 0.019),
    )
    rim = _loft(
        m,
        [
            _section(
                u,
                s * (a + b) / 2,
                (b - a) / 2,
                0.098 if u < -1 else 0.071,
                z,
                min(r, (b - a) * 0.41),
                r,
            )
            for u, a, b, z in stations
        ],
        paint.pods,
        open_front=True,
    )
    centre, half = s * (mouth + 0.282) / 2, (mouth - 0.282) / 2
    lip = _section(x + 0.012, centre, half - 0.012, 0.085, h - 0.033, r * 0.77, r * 0.84)[0]
    throat = _section(x + 0.006, centre, half - 0.023, 0.097, h - 0.046, r * 0.65, r * 0.68)[0]
    back = _section(x - 0.134, centre, half - 0.032, 0.117, h - 0.064, 0.036, 0.042)[0]
    _inlet(m, rim, lip, throat, back, paint.pods.at(x, h * 0.6))
    # Recessed radiator ribs behind a vertical splitter.
    for i in range(1, 9):
        z = 0.139 + i * (h - 0.227) / 9
        m.face(
            0x30373D,
            [
                (x - 0.13, centre + t * (half - 0.045), z + dz)
                for t, dz in ((-1, 0), (1, 0), (1, 0.006), (-1, 0.006))
            ],
            0.1,
        )
    m.box((x - 0.055, centre - s * 0.022, h / 2 + 0.022), (0.118, 0.012, h - 0.132), CARBON, 0.19)
    if team.code == "A11":
        # Turning vane just ahead of the short radiator mouth.
        m.rod((x + 0.012, s * 0.376, 0.139), (x + 0.111, s * 0.422, 0.139), 0.008, METAL)
        for u, v, a, b in ((0.04, 0.094, 0.454, 0.417), (0.094, 0.171, 0.417, 0.391)):
            m.face(
                WHITE,
                [
                    (x + u, s * a, 0.094),
                    (x + v, s * b, 0.094),
                    (x + v, s * b, 0.305),
                    (x + u, s * a, 0.322),
                ],
                0.55,
                [_unit((0.4, 0.9165 * s, 0))] * 4,
            )

    # Shaded cooling slots and kicked-up blades on the deck.
    for i in range(slots):
        u = -0.196 + 0.041 * i
        z = h
        y = s * (w - r - 0.15)
        span = 0.102 + i * 0.005
        m.face(
            BLACK,
            [
                (u + dx, y + dy, z + 0.002)
                for dx, dy in ((0, -span), (0.033, -span), (0.033, span), (0, span))
            ],
            0.06,
        )
        m.face(
            paint.pods.at(u, h),
            [
                (u + dx, y + dy, z + rise)
                for dx, rise, dy in (
                    (0.016, 0.014, -span),
                    (0.034, 0.002, -span),
                    (0.034, 0.002, span),
                    (0.016, 0.014, span),
                )
            ],
            0.59,
        )
        for edge in (-span, span):
            m.face(
                CARBON,
                [
                    (u + dx, y + edge, z + rise)
                    for dx, rise in ((0.016, 0.002), (0.034, 0.002), (0.016, 0.014))
                ],
                normals=[(0, 1 if edge > 0 else -1, 0)] * 3,
            )
    for u in (-0.265, end - 0.018):
        _stud(m, u, s * (w - r - 0.018), h + 0.001)

    side_marks(m, team, s)


def _twin_intakes(m, team):
    # B189: the two inlets straddle the cockpit. Only a slim, faired
    # rollover hoop projects above the low yellow spine.
    h = team.cover.roof
    _loft(
        m,
        [
            _section(x, 0, w, 0.505, z, w * 0.8, 0.073)
            for x, w, z in (
                (-0.87, 0.112, 0.576),
                (-0.61, 0.172, 0.663),
                (-0.39, 0.184, 0.721),
                (-0.226, 0.167, 0.768),
            )
        ],
        team.trim,
    )
    for s in (-1, 1):
        y = 0.383 * s
        rim = _loft(
            m,
            [
                _section(-0.784, 0.276 * s, 0.109, 0.325, 0.523, 0.086, 0.084),
                _section(-0.558, 0.307 * s, 0.149, 0.343, 0.614, 0.110, 0.106),
                _section(-0.242, 0.358 * s, 0.152, 0.451, 0.667, 0.092, 0.072),
                _section(0.014, y, 0.137, 0.504, 0.683, 0.062, 0.058),
                _section(0.234, y, 0.131, 0.516, 0.677, 0.052, 0.063),
            ],
            team.trim,
            open_front=True,
        )
        _inlet(
            m,
            rim,
            _section(0.247, y, 0.124, 0.522, 0.668, 0.047, 0.056)[0],
            _section(0.24, y, 0.109, 0.533, 0.655, 0.041, 0.044)[0],
            _section(0.076, y, 0.105, 0.549, 0.652, 0.036, 0.032)[0],
            team.trim,
        )
        hoop = [
            (-0.201, s * 0.146, 0.651),
            (-0.208, s * 0.086, h - 0.088),
            (-0.215, s * 0.049, h - 0.036),
            (-0.217, s * 0.025, h - 0.021),
        ]
        for a, b in pairwise(hoop):
            m.rod(a, b, 0.022, team.base, n=8)
            m.ball(b, (0.022, 0.022, 0.022), team.base, n=8, m=4)
        m.rod(hoop[2], (-0.421, s * 0.105, 0.688), 0.018, team.base, n=8)
    m.rod((-0.217, -0.025, h - 0.021), (-0.217, 0.025, h - 0.021), 0.022, team.base, n=8)


def _engine_cover(m, team, paint):
    # Lower cowl over the cylinder banks. Keep the narrow tail below the
    # beam wing, then pick up the shoulder of the monocoque by the seat.
    w, low, curve, h, (rear, mid, ramp, peak) = team.cover
    _loft(
        m,
        [
            _section(x, 0, a, floor, z, r, t)
            for x, a, floor, z, r, t in (
                (-1.365, 0.127, 0.127, 0.397, 0.089, 0.109),
                (-1.203, 0.197, 0.103, 0.451, 0.118, 0.131),
                (-1.002, 0.25, 0.077, min(0.537, rear - 0.02), 0.137, 0.151),
                (-0.795, 0.296, 0.073, min(0.583, mid - 0.024), 0.157, 0.171),
                (-0.547, 0.322, 0.073, 0.621, 0.169, 0.174),
                (-0.333, 0.335, 0.073, 0.652, 0.174, 0.176),
                (-0.198, 0.333, 0.073, 0.66, 0.165, 0.15),
            )
        ],
        paint.cowl,
    )
    if not w:
        _twin_intakes(m, team)
        return

    # The intake lip projects forward of the roll bar. Match the crown
    # of the duct to the height, width and cross section of its opening.
    crown = w * curve
    rise = (h - low) * 0.47
    rim = _loft(
        m,
        [
            _section(x, 0, a, floor, z, r, t)
            for x, a, floor, z, r, t in (
                (-1.300, 0.058, 0.339, 0.426, 0.047, 0.049),
                (-1.056, 0.082, 0.386, rear, 0.068, 0.073),
                (-0.800, 0.099, 0.445, mid, 0.078, 0.094),
                (-0.555, w + 0.008, 0.497, ramp, min(crown, 0.103), 0.082),
                (-0.390, w + 0.008, 0.527, peak, crown, 0.094),
                (-0.286, w + 0.008, 0.561, h - 0.005, crown, 0.094),
                (-0.217, w + 0.008, 0.596, h, crown, 0.094),
                (-0.179, w, 0.745, h, crown, rise),
                (-0.151, w, low, h - 0.002, crown, rise),
            )
        ],
        paint.cowl,
        open_front=True,
    )

    def oval(x, margin):
        # Use the same radii on both halves of the mouth.
        a, _ = _section(
            x, 0, w - margin, low + margin, h - margin, crown - margin * 0.9, rise - margin * 0.9
        )
        return a[:8] + [(u, y, low + h - z) for u, y, z in reversed(a[:8])]

    _inlet(
        m,
        rim,
        oval(-0.135, 0.009),
        oval(-0.141, 0.021),
        oval(-0.272, 0.031),
        paint.cowl.at(-0.15, h - 0.04),
    )
    for s in (-1, 1):
        m.rod((-0.218, s * 0.141, 0.578), (-0.203, s * (w - 0.024), low + 0.04), 0.019, CARBON, n=8)
        cover_marks(m, team, s)


def _floor(m, spec):
    # Flat bottom cut around the tyres, rising into the rear diffuser.
    stations = (
        (-1.61, 0.446, 0.161),
        (-1.32, 0.45, 0.102),
        (-0.954, 0.455, 0.052),
        (-0.704, 0.48, 0.052),
        (-0.605, spec.waist + 0.097, 0.052),
        (-0.447, spec.span + 0.009, 0.052),
        (max(0.15, spec.inlet - max(0.08, 3 * spec.inset)), spec.span + 0.009, 0.052),
        (spec.inlet - 0.022, spec.span - spec.inset * 0.58, 0.052),
        (spec.inlet + 0.031, spec.span - spec.inset, 0.052),
        (spec.inlet + 0.055, 0.308, 0.052),
    )
    rings = [[(x, -w, z + 0.024), (x, w, z + 0.024), (x, w, z), (x, -w, z)] for x, w, z in stations]
    for a, b in pairwise(rings):
        _join(m, a, b, CARBON, 0.23)
    m.face(CARBON, rings[0])
    m.face(CARBON, rings[-1][::-1])
    for y in (-0.434, -0.15, 0.15, 0.434):
        for s in (-1, 1):
            m.face(
                0x272F36,
                [
                    (x, y + s * 0.005, z)
                    for x, z in ((-1.61, 0.055), (-1.61, 0.167), (-1.32, 0.111), (-1.019, 0.055))
                ][::s],
            )
        m.box((-1.604, y, 0.11), (0.012, 0.011, 0.11), CARBON)


def _transaxle(m):
    _loft(
        m,
        [
            _section(-1.493, 0, 0.128, 0.151, 0.386, 0.045, 0.047),
            _section(-1.34, 0, 0.157, 0.116, 0.422, 0.053, 0.067),
            _section(-1.204, 0, 0.161, 0.109, 0.409, 0.054, 0.064),
        ],
        0x3C4751,
    )
    # Ribbed casing and a recessed rain light below the wing supports.
    for x in (-1.459, -1.41, -1.361):
        m.box((x, 0, 0.272), (0.014, 0.321, 0.175), METAL)
    m.box((-1.511, 0, 0.265), (0.056, 0.152, 0.149), BLACK)
    m.box((-1.544, 0, 0.265), (0.015, 0.119, 0.118), 0xA61113)
    for i in range(4):
        m.box((-1.554, 0, 0.225 + i * 0.027), (0.008, 0.106, 0.018), 0xFF3920, 0.72)
    # Heat-stained exhaust sleeves with a rolled edge and a dark bore.
    for s in (-1, 1):
        sections = (
            (-0.81, 0.217, 0.291, 0.047, 0x635544),
            (-1.32, 0.246, 0.251, 0.05, METAL),
            (-1.392, 0.249, 0.251, 0.052, 0x746958),
            (-1.585, 0.256, 0.251, 0.054, 0xAB9C83),
            (-1.6, 0.256, 0.251, 0.054, 0xD2CBC1),
            (-1.6, 0.256, 0.251, 0.045, 0xD2CBC1),
            (-1.507, 0.254, 0.251, 0.044, BLACK),
        )
        previous = None
        for x, y, z, radius, col in sections:
            ring = [(x, s * y + radius * c, z + radius * t) for c, t in _circle(14)]
            if previous is not None:
                _join(m, previous, ring, col, 0.08 if col == BLACK else 0.68)
            previous = ring
        m.face(BLACK, ring[::-1], 0.04)


@lru_cache(maxsize=26)
def shift_arm(number):
    team = team_for(number)
    return ShiftArm(team.base, team.trim)


@lru_cache(maxsize=26)
def tearoff_arm(number):
    team = team_for(number)
    return TearoffArm(team.base, team.trim)


def chassis(number, *, vacant=False, separate_head=False):
    m = _Mesh()
    team = team_for(number)
    paint = paint_for(team)
    # The wing block begins at vertex zero so damage and pit work can
    # change either end without disturbing the animated cockpit offsets.
    wings(m, team.base, team.trim, number, team.ink)
    _nose(m, team, paint, number)
    _tub(m, team, paint)
    driver(
        m, number, team.base, team.trim, vacant=vacant,
        include_arms=False, include_head=not separate_head,
    )
    _engine_cover(m, team, paint)
    _floor(m, team.pods)
    _transaxle(m)
    for s in (-1, 1):
        _sidepod(m, s, team, paint)
    # Keep both gloves and the movable right sleeve in the chassis buffer tail.
    if not vacant and number != SIGMA_NUMBER:
        for side in (-1, 1):
            arm(m, side, team.base, team.trim)
    return m.finish()
