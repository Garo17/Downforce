"""DF-89 cockpit close-ups, in metres in the chassis frame."""

from math import cos, pi, sin

from .car_mesh import _Mesh
from .cockpit_trim import scuttle_trim, tub_x, tub_z
from .dashboard_1989_faces import ATLAS_TOP, PANELS, dial_angle
from .scene3d import rotation

# Ordinary metal and plastic use the car mesh's 0..1 polish. Negative values
# identify the special finishes used by the cockpit shader.
CARBON, PAINT, TRIM, LCD, PRINT, MIRROR, OIL, SHIFT, TEMP = range(-1, -10, -1)
BLACK, METAL = 0x0C1016, 0xA6AFB6
SWITCHES = ("FIRE", "PUMP", "IGN", "MAIN", "RADIO", "DRINKS", "REV")
PITCH = 0.0006  # metres per faceplate pixel
PLATE = -15  # -10 through -14 belong to the gloves and sleeves


def _rim(x, y, z, w, h, r):
    """Rounded rectangular section of a housing, seen from behind."""
    if w == h and r == w / 2:
        for i in range(48):
            a = i * pi / 24
            yield x, y + r * cos(a), z + r * sin(a)
        return
    for i, (u, v) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for j in range(6):
            a = (i + j / 5) * pi / 2
            yield x, y + u * (w / 2 - r) + r * cos(a), z + v * (h / 2 - r) + r * sin(a)


def _housing(m, y, z, sections, face=None):
    """Run the outer shell forward and back around the lip to the recessed face."""
    last = None
    for x, w, h, r, colour, polish in sections:
        ring = list(_rim(x, y, z, w, h, r))
        if last:
            for i in range(len(ring)):
                m.face(colour, (last[i - 1], ring[i - 1], ring[i], last[i]), polish)
        last = ring
    if face is not None:
        m.face(face, ring[::-1])
    return ring


def _decal(m, points, uv, material, pane=0):
    # UV replaces the first two colour channels on glass and printed legends.
    vertices = [(*p, -1, 0, 0, u, v, pane, material) for p, (u, v) in zip(points, uv, strict=True)]
    for i in range(2, len(vertices)):
        m.vertices.extend((vertices[0], vertices[i - 1], vertices[i]))


def _label(m, x, y, z, w, h, u, v, width, height=20):
    corners = ((-1, 1), (1, 1), (1, -1), (-1, -1))
    _decal(
        m,
        [(x, y + a * w / 2, z + b * h / 2) for a, b in corners],
        [(u, v), (u + width, v), (u + width, v + height), (u, v + height)],
        PRINT,
    )


def _fastener(m, x, y, z):
    for inset, r, col, sides in (
        (0.001, 0.0039, BLACK, 12),
        (0.002, 0.0032, METAL, 12),
        (0.0023, 0.0017, 0x303643, 6),
    ):
        m.rod((x + 0.001, y, z), (x - inset, y, z), r, col, n=sides, caps=True)


def _cluster(m):
    # Die-cast case and bevel, four socket screws, then a deep rubber seal
    # around the separate liquid crystal cell.
    _housing(
        m,
        0,
        0.615,
        (
            (0.521, 0.221, 0.116, 0.013, BLACK, 0.3),
            (0.491, 0.221, 0.116, 0.013, 0x181D22, 0.29),
            (0.486, 0.216, 0.111, 0.011, 0x59616B, 0.56),
            (0.485, 0.214, 0.109, 0.010, 0xA5ACB2, 0.70),
            (0.484, 0.211, 0.106, 0.009, 0x3D454B, 0.52),
        ),
        0x1B2027,
    )
    for y in (-0.096, 0.096):
        for z in (0.573, 0.656):
            _fastener(m, 0.484, y, z)
    w, h = 0.174, 0.064
    ring = _housing(
        m,
        0,
        0.613,
        (
            (0.484, 0.185, 0.073, 0.005, BLACK, 0.24),
            (0.478, 0.184, 0.072, 0.005, BLACK, 0.22),
            (0.477, 0.181, 0.070, 0.004, 0x42484D, 0.32),
            (0.477, 0.178, 0.067, 0.003, 0x202527, 0.26),
            (0.482, w, h, 0.002, BLACK, 0.21),
        ),
    )
    _decal(m, ring, [(174 + y * 286 / w, 93 - (z - 0.613) * 104 / h) for _, y, z in ring], LCD)
    for i, (y, offset, lens, col) in enumerate(
        (
            (-0.055, 0.017, OIL, 0xFF321C),
            (-0.018, 0.022, SHIFT, 0xFFB214),
            (0.029, 0.019, TEMP, 0xFF321C),
        )
    ):
        for x, r, c in ((0.483, 0.0067, 0x626A70), (0.481, 0.0059, BLACK)):
            m.rod((0.484, y, 0.657), (x, y, 0.657), r, c, n=20, caps=True)
        m.ball((0.481, y, 0.657), (0.0036, 0.0047, 0.0047), col, lens, n=20, m=8)
        _label(m, 0.4836, y + offset, 0.656, 0.032, 0.012, i * 54, 184, 54)
    _label(m, 0.4836, 0, 0.568, 0.087, 0.012, 166, 184, 144)
    for s in (-1, 1):
        m.box((0.4835, s * 0.062, 0.568), (0.0012, 0.032, 0.0016), 0xF6AD19)


def _position(u, v):
    return (u - 174) * PITCH, 0.615 + (92 - v) * PITCH


def needle_mesh():
    """A balanced pointer, with its hub at the origin and tip along +Y."""
    m = _Mesh()
    # Painted spine on a folded aluminium pointer, with a short counterweight.
    outline = ((-8, 1.65), (1, 1.55), (31, 0.45), (31, -0.45), (1, -1.55), (-8, -1.65))
    front = [(-0.0006, y * 0.001, z * 0.001) for y, z in outline]
    back = [(0.0006, y, z) for _, y, z in front]
    m.face(0xFF5626, front)
    for i in range(len(front)):
        m.face(0x9E260F, (front[i - 1], back[i - 1], back[i], front[i]))
    m.face(
        0xFFAD55,
        [
            (-0.00065, y, z)
            for y, z in ((0.004, 0.00038), (0.03, 0.0001), (0.03, -0.0001), (0.004, -0.00038))
        ],
    )
    m.rod((0.001, 0, 0), (-0.001, 0, 0), 0.0046, 0x161619, n=24, caps=True)
    m.rod((-0.001, 0, 0), (-0.0015, 0, 0), 0.0038, METAL, n=24, caps=True)
    m.rod((-0.0015, 0, 0), (-0.0019, 0, 0), 0.003, 0x28282A, n=20, caps=True)
    return m.finish()


def needle_transform(chassis, rpm):
    if chassis:
        for window in PANELS[chassis].windows:
            if window.tach == "dial":
                u, v, w, h = window.rect
                model = rotation(x=-dial_angle(rpm))
                model[:3, 3] = (0.476, *_position(u + w / 2, v + h / 2))
                return model
    return None


def _instrument(m, window, pane, edging):
    u, v, width, height = window.rect
    y, z = _position(u + width / 2, v + height / 2)
    w, h = width * PITCH, height * PITCH
    circular = window.tach in ("dial", "round")
    # A turned crimp ring holds the round glass. The rectangular displays
    # sit inside a moulded two-step seal with a small chamfer at the surface.
    if circular:
        profile = (
            (0.485, 0.009, BLACK, 0.18),
            (0.477, 0.009, 0x1D1D20, 0.30),
            (0.475, 0.008, 0x555961, 0.45),
            (0.474, 0.0065, METAL, 0.65),
            (0.474, 0.004, 0x36373A, 0.42),
            (0.475, 0.002, 0x75777A, 0.52),
            (0.478, 0, BLACK, 0.14),
        )
    else:
        profile = (
            (0.485, 0.009, BLACK, 0.15),
            (0.481, 0.009, 0x1B1D1F, 0.20),
            (0.479, 0.007, edging, 0.42),
            (0.479, 0.006, 0x313236, 0.24),
            (0.4785, 0.0045, 0x16181B, 0.18),
            (0.479, 0.002, 0x242629, 0.18),
            (0.482, 0, BLACK, 0.13),
        )
    sections = []
    for x, growth, colour, gloss in profile:
        r = (w + growth) / 2 if circular else 0.002 + growth * 0.25
        sections.append((x, w + growth, h + growth, r, colour, gloss))
    ring = _housing(m, y, z, sections)
    uv = [(174 + a / PITCH, ATLAS_TOP + 92 - (b - 0.615) / PITCH) for _, a, b in ring]
    # Zero is reserved for the shared DF-89 LCD. Negative indices denote
    # circular glass so the shader can follow the bezel all the way around.
    _decal(m, ring, uv, LCD, -pane if circular else pane)


def _socket(m, y, z):
    """A machined washer and a recessed hex drive in the screw head."""
    for x, r, colour, n in (
        (0.4834, 0.0043, BLACK, 20),
        (0.4828, 0.0038, 0x606366, 20),
        (0.4823, 0.0033, 0x222528, 20),
    ):
        m.rod((0.485, y, z), (x, y, z), r, colour, n=n, caps=True)
    last = None
    for x, r, colour in (
        (0.4825, 0.0031, METAL),
        (0.4817, 0.0027, 0xA6A59E),
        (0.4817, 0.0015, 0x777A7D),
        (0.4822, 0.0013, 0x292A2C),
    ):
        ring = [(x, y + r * cos(i * pi / 6), z + r * sin(i * pi / 6)) for i in range(12)]
        if r <= 0.0015:
            for i in range(1, 12, 2):
                ring[i] = tuple((a + b) / 2 for a, b in zip(ring[i - 1], ring[(i + 1) % 12]))
        if last:
            for i in range(12):
                m.face(colour, (last[i - 1], last[i], ring[i], ring[i - 1]), 0.58)
        last = ring


def _tell_tale(m, y, z, lens):
    # Shoulder of the threaded holder, polished lip and domed coloured cap.
    sections = [
        (x, d, d, d / 2, colour, gloss)
        for x, d, colour, gloss in (
            (0.4845, 0.0139, BLACK, 0.15),
            (0.483, 0.0139, 0x202124, 0.20),
            (0.4818, 0.0132, 0x848781, 0.55),
            (0.4814, 0.0119, 0xABADA6, 0.56),
            (0.4806, 0.0111, 0x27292D, 0.29),
            (0.4806, 0.0099, BLACK, 0.16),
            (0.4814, 0.0090, 0x45413C, 0.40),
        )
    ]
    _housing(m, y, z, sections)
    colour = 0xFFAB12 if lens == SHIFT else 0xFF3017
    m.ball((0.481, y, z), (0.0036, 0.0048, 0.0048), colour, lens, n=24, m=12)


def _corners(outline):
    """Small radii on the folded case, without rounding off its silhouette."""

    def towards(origin, other):
        du, dv = other[0] - origin[0], other[1] - origin[1]
        scale = min(0.35, 6 / (du * du + dv * dv) ** 0.5)
        return du * scale, dv * scale

    for i, (u, v) in enumerate(outline):
        a, b = towards((u, v), outline[i - 1])
        c, d = towards((u, v), outline[(i + 1) % len(outline)])
        for t in (0, 0.33, 0.67, 1):
            yield u + a * (1 - t) ** 2 + c * t * t, v + b * (1 - t) ** 2 + d * t * t


def _team_cluster(m, panel):
    # The rolled brow projects towards the driver across the crown then
    # runs out at the sides. Rake it up to preserve the sightline to the lamps.
    outline = list(_corners(panel.outline))
    profile = [_position(u, v) for u, v in outline]
    case = panel.case
    last = None
    for x, scale, reach, colour, gloss in (
        (0.520, 1.05, 0, BLACK, 0.16),
        (0.491, 1.05, 0, 0x181A1D, 0.22),
        (0.489, 1.055, 0, 0x393B3E, 0.29),
        (0.487, 1.055, 0, BLACK, 0.16),
        (0.483, 1.049, 1, 0x1D1E20, 0.24),
        (0.482, 1.034, 1, case.edging, 0.42),
        (0.482, 1.018, 1, 0x35383A, 0.24),
        (0.484, 1, 0, BLACK, 0.14),
    ):
        ring = []
        for y, z in profile:
            extension = reach * case.brow * min(1, max(0, (z - 0.622) / 0.039))
            ring.append((x - extension, y * scale, 0.615 + (z - 0.615) * scale + 0.36 * extension))
        if last:
            for i in range(len(ring)):
                m.face(colour, (last[i - 1], last[i], ring[i], ring[i - 1]), gloss)
        last = ring
    _decal(m, ring, [(u, ATLAS_TOP + v) for u, v in outline], PLATE)
    for pane, window in enumerate(panel.windows, 1):
        _instrument(m, window, pane, case.edging)
    for u, v in panel.screws:
        _socket(m, *_position(u, v))
    for (u, v, _), lens in zip(panel.lamps, (OIL, SHIFT, TEMP), strict=True):
        _tell_tale(m, *_position(u, v), lens)


def _scuttle_vent(m, side):
    """Flanged inlet with folded vanes over a shallow duct."""

    def point(depth, lateral, height):
        y = side * 0.277 + lateral
        return tub_x(y) + depth, y, 0.570 + height - side * lateral * 0.33

    last = None
    for depth, w, h, r, colour, gloss in (
        (0.001, 0.070, 0.033, 0.005, BLACK, 0.18),
        (-0.004, 0.070, 0.033, 0.005, 0x23282C, 0.32),
        (-0.006, 0.066, 0.030, 0.004, 0x53585B, 0.56),
        (-0.006, 0.054, 0.023, 0.003, 0x303538, 0.22),
        (-0.0007, 0.054, 0.023, 0.003, 0x1B2023, 0.18),
    ):
        ring = [point(depth, y, z) for _, y, z in _rim(0, 0, 0, w, h, r)]
        if last:
            for i in range(len(ring)):
                m.face(colour, (last[i - 1], ring[i - 1], ring[i], last[i]), gloss)
        last = ring
    m.face(0x090C10, last[::-1], 0.08)
    for height in (-0.0065, 0.001, 0.0085):
        front = [point(-0.0055, y, height) for y in (-0.027, 0.027)]
        back = [point(-0.001, y, height + 0.0024) for y in (-0.027, 0.027)]
        lower = [point(-0.0053, y, height - 0.001) for y in (-0.027, 0.027)]
        m.face(0x454B4E, (front[1], front[0], back[0], back[1]), 0.32)
        m.face(0x25292D, (lower[1], lower[0], front[0], front[1]), 0.24)
    for lateral in (-0.030, 0.030):
        _fastener(m, *point(-0.0055, lateral, 0))


def _scuttle_switch(m, x, y, z, size, legend, slope):
    """Assemble in the mount's frame, then align it to the tub or faceplate."""
    switch = SWITCHES[legend]
    part = _Mesh()
    _housing(
        part,
        0,
        -0.004,
        (
            (0.001, 0.036, 0.042, 0.005, BLACK, 0.22),
            (-0.004, 0.036, 0.042, 0.005, 0x23282A, 0.31),
            (-0.0055, 0.034, 0.040, 0.004, 0x565C5E, 0.46),
        ),
        0x1C2024,
    )
    _label(part, -0.0058, 0, -0.018, 0.028, 0.012, legend * 48, 208, 48)
    for edge in (-0.013, 0.013):
        base, head = (-0.0054, edge, 0.011), (-0.0064, edge, 0.011)
        part.rod(base, head, 0.0014, 0x939899, n=10, caps=True)
    part.rod((-0.0054, 0, 0), (-0.0075, 0, 0), 0.0093, BLACK, n=16, caps=True)
    part.rod((-0.0075, 0, 0), (-0.010, 0, 0), 0.0081, METAL, n=6, caps=True)
    if switch == "FIRE":
        # Pull knob protected against a sideswipe, with room to grasp it.
        part.rod((-0.010, 0, 0), (-0.017, 0, 0), 0.0038, METAL, n=12)
        part.rod((-0.016, 0, 0), (-0.020, 0, 0), 0.0067, 0xBE3020, n=16, caps=True)
        part.rod((-0.020, 0, 0), (-0.021, 0, 0), 0.0052, 0xDB442C, n=16, caps=True)
        for edge in (-0.012, 0.012):
            for sign in (-1, 1):
                foot, bend = (-0.005, edge, sign * 0.009), (-0.019, edge, sign * 0.006)
                part.rod(foot, bend, 0.0016, 0x82898A, n=10, caps=True)
            part.rod((-0.019, edge, -0.006), (-0.019, edge, 0.006), 0.0016, 0x82898A, n=10)
    elif switch in ("RADIO", "DRINKS", "REV"):
        # Pushbuttons sit within deep collars, with different cap finishes.
        cap = {"RADIO": 0xB5B7AC, "DRINKS": 0xDAD3B6, "REV": 0xBB3528}[switch]
        part.rod((-0.010, 0, 0), (-0.015, 0, 0), 0.0072, 0x303438, n=16, caps=True)
        part.rod((-0.015, 0, 0), (-0.017, 0, 0), 0.0054, cap, n=16, caps=True)
    else:
        # A hex nut, rubber boot and exposed toggle stem. The master switch
        # has a broad yellow grip in place of the smaller pump and ignition tips.
        part.rod((-0.010, 0, 0), (-0.013, 0, 0), 0.0059, 0x2C3031, n=16, caps=True)
        part.rod((-0.012, 0, 0), (-0.020, 0, 0.008), 0.0022, METAL, n=12)
        if switch == "MAIN":
            left, right = (-0.020, -0.006, 0.008), (-0.020, 0.006, 0.008)
            part.rod(left, right, 0.0027, 0xD1A135, n=12, caps=True)
        else:
            tip = 0x497B9C if switch == "PUMP" else 0xB24129
            part.rod((-0.018, 0, 0.006), (-0.022, 0, 0.010), 0.0029, tip, n=12, caps=True)
    cosine = (1 + slope**2) ** -0.5
    sine = -slope * cosine
    m.vertices.extend(
        (
            x + size * (a * cosine - b * sine),
            y + size * (a * sine + b * cosine),
            z + size * c,
            nx * cosine - ny * sine,
            nx * sine + ny * cosine,
            nz,
            *data,
        )
        for a, b, c, nx, ny, nz, *data in part.vertices
    )


def _scuttle(m, layout="split", *, period=False):
    # Continuous rolled lip. As the sides wrap towards the driver, bring
    # the carbon bulkhead and switch mountings forward with them.
    profile = (
        (0.075, -0.055, BLACK, 0.3),
        (0.040, -0.002, 0xFFFFFF, PAINT),
        (0.032, 0.000, 0xFFFFFF, PAINT),
        (0.017, -0.001, 0xFFFFFF, PAINT),
        (0.010, -0.004, 0xFFFFFF, PAINT),
        (0.005, -0.008, 0xFFFFFF, TRIM),
        (0.002, -0.012, BLACK, 0.3),
        (0.001, -0.016, 0x474F59, 0.46),
        (0.000, -0.017, 0x818B91, 0.56),
        (0.000, -0.227, 0x2D333D, CARBON),
    )
    if period:
        profile = profile[:-1] + (
            (-0.0004, -0.0185, 0x20262B, 0.18),
            (0.000, -0.020, 0x0F1418, 0.12),
            profile[-1],
        )
    last = None
    for i in range(-36, 37):
        y = i * 0.011
        z = tub_z(y)
        row = [(tub_x(y) + dx, y, z + dz) for dx, dz, _, _ in profile]
        if last:
            for j, (_, _, colour, finish) in enumerate(profile[1:], 1):
                m.face(colour, (last[j - 1], last[j], row[j], row[j - 1]), finish)
        last = row
    for side in (-1, 1):
        for at in (0.133, 0.174, 0.224, 0.271, 0.328):
            y = side * at
            _fastener(m, tub_x(y), y, tub_z(y) - 0.027)
        if period:
            _scuttle_vent(m, side)
            continue
        for i in range(6):
            y = side * (0.25 + i * 0.008)
            z = 0.579 - 0.003 * i
            x = tub_x(y)
            m.box((x - 0.001, y, z), (0.004, 0.005, 0.022), 0x12151B)
            m.box((x - 0.002, y, z + 0.010), (0.005, 0.005, 0.001), 0x636D76)
    # Lateral positions in mm along the curved tub, height, switch legend.
    switches = {
        "split": ((-220, 595, 0), (-119, 593, 1), (119, 593, 2), (220, 595, 3)),
        "right": ((-219, 587, 0), (116, 611, 1), (153, 605, 2), (221, 584, 3)),
        "left": ((-219, 583, 0), (-151, 606, 1), (-116, 612, 2), (219, 583, 3)),
        "stack": ((-115, 615, 0), (-115, 573, 1), (115, 604, 2), (222, 587, 3)),
        "radio": ((-121, 573, 4), (-111, 614, 5), (114, 610, 2), (221, 585, 3)),
        "ferrari": ((-83, 621, 0), (-86, 592, 1), (83, 621, 6), (86, 592, 3)),
    }
    for lateral, height, i in switches[layout]:
        y, z = lateral / 1000, height / 1000
        colour = (0xE83013, 0x4195CE, 0xE83013, 0xF9BA1A, 0xE6E8E5, 0xE6E8E5, 0xE83013)[i]
        # The 640's small controls sit on the sloping sides of the plate,
        # inside the paddles. Other cars mount the toggles on the bulkhead.
        compact = layout == "ferrari"
        x = 0.484 if compact else tub_x(y)
        size = 0.70 if compact else 1.0
        if period:
            slope = 0.0 if compact else -2 * 0.104 * y / 0.35**2
            _scuttle_switch(m, x, y, z, size, i, slope)
            continue
        for depth, r, c, sides in (
            (0.004, 0.012, BLACK, 20),
            (0.006, 0.0104, METAL, 6),
            (0.008, 0.0084, 0x252930, 20),
            (0.010, 0.007, colour, 20),
        ):
            m.rod((x + 0.006, y, z), (x - depth * size, y, z), r * size, c, n=sides, caps=True)
        end = (x - 0.019 * size, y, z + 0.010 * size)
        m.rod((x - 0.009 * size, y, z), end, 0.0026 * size, METAL, n=12)
        m.ball(end, (0.0036 * size, 0.0036 * size, 0.0041 * size), colour, 0.52)
        _label(
            m, x - 0.008 * size, y, z - 0.018 * size, 0.028 * size, 0.012 * size, i * 48, 208, 48
        )


def _mirror_mount(m, side):
    """A bolted foot follows the rolled scuttle and carries the stalk pivot."""
    y = side * 0.191
    last = None
    for depth, w, h, r, colour, polish in (
        (0.010, 0.033, 0.030, 0.006, BLACK, 0.20),
        (-0.004, 0.033, 0.030, 0.006, BLACK, 0.24),
        (-0.009, 0.029, 0.027, 0.005, 0x4E575E, 0.43),
    ):
        ring = [(tub_x(a) + x, a, z) for x, a, z in _rim(depth, y, 0.620, w, h, r)]
        if last:
            for i in range(len(ring)):
                m.face(colour, (last[i - 1], ring[i - 1], ring[i], last[i]), polish)
        last = ring
    # The face follows the curvature, so use a fan around its centre.
    centre = (tub_x(y) - 0.009, y, 0.620)
    for i in range(len(ring)):
        m.face(0x333B43, (centre, ring[i], ring[i - 1]), 0.31)
    for a in (y - 0.008, y + 0.008):
        x = tub_x(a) - 0.009
        seat, head = (x + 0.001, a, 0.612), (x - 0.0014, a, 0.612)
        m.rod(seat, head, 0.0026, 0x899198, n=8, caps=True)
    m.rod((0.470, y, 0.628), (0.457, y, 0.628), 0.0088, 0x3C464F, n=12, caps=True)
    m.rod((0.4576, y, 0.628), (0.4558, y, 0.628), 0.0066, METAL, n=12, caps=True)
    m.rod((0.4563, y, 0.628), (0.4531, y, 0.628), 0.0050, 0x646B71, n=6, caps=True)


def _mirror_stalk(m, side):
    """Taper the cast stem between the scuttle pivot and the housing ferrule."""
    run, rise = 0.080, 0.107
    length = (run**2 + rise**2) ** 0.5
    last = None
    for t, radius, colour, polish in (
        (0.00, 0.0068, 0x343E46, 0.38),
        (0.12, 0.0062, 0x343E46, 0.38),
        (0.60, 0.0046, 0x222A32, 0.34),
        (0.63, 0.0058, 0x323B43, 0.44),
        (0.66, 0.0058, 0x6E787E, 0.51),
        (0.78, 0.0058, 0x2A323A, 0.34),
    ):
        ring = []
        for i in range(12):
            angle = i * pi / 6
            across = radius * sin(angle) / length
            ring.append(
                (
                    0.468 + radius * cos(angle),
                    side * (0.191 + run * t) + across * rise,
                    0.628 + rise * t - side * across * run,
                )
            )
        if last:
            for i in range(len(ring)):
                m.face(colour, (last[i - 1], last[i], ring[i], ring[i - 1]), polish)
        last = ring


def _mirrors(m):
    # Same overlapping 57.2% slices as the software mirrors, reflected once.
    w, h = 0.115, 0.046
    for s in (-1, 1):
        y, z = s * 0.272, 0.734
        _mirror_mount(m, s)
        _mirror_stalk(m, s)
        ring = _housing(
            m,
            y,
            z,
            (
                (0.508, 0.082, 0.038, 0.017, BLACK, 0.2),
                (0.478, 0.131, 0.063, 0.012, 0xFFFFFF, PAINT),
                (0.472, 0.131, 0.063, 0.012, 0xFFFFFF, PAINT),
                (0.471, 0.130, 0.062, 0.0115, 0x272D32, 0.32),
                (0.470, 0.131, 0.063, 0.012, 0xFFFFFF, PAINT),
                (0.460, 0.131, 0.063, 0.012, 0xFFFFFF, PAINT),
                (0.454, 0.128, 0.060, 0.010, 0xFFFFFF, PAINT),
                (0.452, 0.124, 0.056, 0.009, 0xFFFFFF, TRIM),
                (0.451, 0.122, 0.054, 0.008, 0x31373D, 0.32),
                (0.451, 0.120, 0.052, 0.007, 0x858D93, 0.61),
                (0.453, 0.118, 0.050, 0.006, 0x31383D, 0.24),
                (0.4545, 0.1165, 0.0475, 0.0055, 0x1A1E23, 0.16),
                (0.455, w, h, 0.005, BLACK, 0.15),
            ),
        )
        for a in (-0.043, 0.043):
            z_head = z - 0.0265
            seat, head = (0.453, y + a, z_head), (0.4503, y + a, z_head)
            m.rod(seat, head, 0.0012, METAL, n=6, caps=True)
        u = 1 if s < 0 else 0.572
        _decal(
            m,
            ring,
            [(u - 0.572 * ((a - y) / w + 0.5), 0.5 - (b - z) / h) for _, a, b in ring],
            MIRROR,
        )


def dashboard_mesh(chassis=""):
    m = _Mesh()
    if chassis:
        panel = PANELS[chassis]
        _scuttle(m, panel.switches, period=True)
        scuttle_trim(m)
        _team_cluster(m, panel)
    else:
        _scuttle(m)
        _cluster(m)
    _mirrors(m)
    return m.finish()
