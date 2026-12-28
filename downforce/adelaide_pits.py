"""Victoria Park's temporary pits, presentation balcony and support vehicles."""

import math

from . import spectators
from .adelaide_ads import EDS, EDS_PODIUM, EDS_TILE, PARC_FERME, panel
from .adelaide_boxes import CENTRES, HATCH, corporate_boxes
from .adelaide_cranes import beam

_WHITE = 0xFFFCED
_BLUE = 0x124B9F
_STEEL = 0xA4B3BC
_DARK = 0x354754
_CLADDING = 0xDCE1DF
_LOUVRES = 0xAEB9BD
_ROOF = 0x46645A
_FRAME = 0xE3DCC3
_DECKING = 0x8D8673
_BENCH = 0x46634F
_HANDRAIL = 0x886B48
_FRONT = 5.34
_FASCIA = 3.15
_DECK = 3.92
CONTROL_ROOF = (7.72, 4.15, 7.69)
_SHIRTS = (
    _WHITE,
    _WHITE,
    0xECE7C9,
    0xF84028,
    0xFFAD18,
    0x2CA59B,
    0x2673C5,
    0x283D6E,
    0x82B6EA,
    0xFF8175,
    0xE8DC55,
    0x1B734F,
)
_CAPS = (_WHITE, _WHITE, _WHITE, _WHITE, 0x22418D, 0xD63323, 0x332B26, 0xD5AF76)


def _panel(site, x, y, z, w, h, paint):
    a, b = x - w / 2, x + w / 2
    p = site.p
    site.mesh.quad(p(a, y, z + h), p(b, y, z + h), p(b, y, z), p(a, y, z), paint)


def _fan(site, rng, x, y, z, *, flag=None, standing=False):
    """Keep the seat jitter and colour draws independent of poses and flags."""
    x += rng.uniform(-0.07, 0.07)
    y += rng.uniform(-0.09, 0.09)
    size = rng.uniform(0.91, 1.08)
    turn = rng.uniform(-0.34, 0.34)
    if not standing:
        # The Adelaide decks specify hip height. The shared model starts
        # at the seat surface, just below the centre of the upper leg.
        z -= 0.09 * size
    skin = rng.choice((0xE7B182, 0xB57850, 0xF2C397, 0x925638))
    shirt, cap = rng.choice(_SHIRTS), rng.choice(_CAPS)
    spectators.fan(site, x, y, z, shirt, skin, cap, turn, size, standing=standing, flag=flag)
    if standing and site.mesh.spectators is None:
        # The classic paddock map paints the top faces of the same assembly.
        site.box(x, y, z, 0.47, 0.27, 0.01, shirt)
        site.box(x, y, z + 0.02, 0.24, 0.30, 0.01, cap)


def _mechanic(site, rng, x, team):
    """Ground-floor crew are seen at eye level, including from either side."""
    # Match the six draws of a uniformed fan so the rest of the circuit stays put.
    x += rng.uniform(-0.07, 0.07)
    y = 4.12 + rng.uniform(-0.09, 0.09)
    shoulder = 0.93 + rng.uniform(0.47, 0.67)
    turn = rng.uniform(-0.48, 0.48)
    skin = rng.choice((0xE7B182, 0xB57850, 0xF2C397, 0x925638))
    cap = rng.choice(_CAPS)
    if site.mesh.spectators is not None:
        spectators.fan(site, x, y, 0.05, team, skin, cap, turn, shoulder / 1.5,
                       standing=True, quiet=True)
        return
    c, s = math.cos(turn), math.sin(turn)
    mesh = site.mesh
    rubber, denim = 0x151D25, 0x394863

    def p(u, v, z):
        return site.p(x + c * u - s * v, y + s * u + c * v, z)

    def ring(u, v, z, w, d):
        return [
            p(u + w * a, v + d * b, z)
            for a, b in ((-1, 0), (-0.6, -1), (0.6, -1), (1, 0), (0.6, 1), (-0.6, 1))
        ]

    def lid(r, paint):
        mesh.quad(*r[:4], paint)
        mesh.quad(r[0], *r[3:], paint)

    waist = 0.66 * shoulder
    for side in (-1, 1):
        step = side * 0.064
        foot = side * 0.145
        sole = ring(foot, step + 0.055, 0.05, 0.085, 0.15)
        shoe = ring(foot, step + 0.035, 0.135, 0.079, 0.128)
        mesh.rings(sole, shoe, _WHITE)
        lid(shoe, _WHITE)
        knee = ring(side * 0.13, step + 0.025, waist * 0.56, 0.087, 0.088)
        mesh.rings(ring(foot, step, 0.12, 0.078, 0.077), knee, denim)
        mesh.rings(knee, ring(side * 0.087, 0, waist, 0.112, 0.129), denim)

        sleeve = ring(side * 0.233, 0.01, shoulder - 0.169, 0.084, 0.091)
        elbow = ring(side * 0.268, 0.035, shoulder - 0.304, 0.055, 0.062)
        cuff = ring(side * 0.234, 0.014, shoulder - 0.192, 0.082, 0.087)
        mesh.rings(elbow, cuff, skin)
        mesh.rings(cuff, sleeve, _WHITE)
        seam = ring(side * 0.18, 0, shoulder - 0.025, 0.074, 0.087)
        mesh.rings(sleeve, seam, team)
        lid(seam, team)
        # One hand on the belt, the other arm down by the thigh.
        if side * turn > 0:
            wrist = ring(side * 0.187, 0.123, waist + 0.072, 0.041, 0.037)
            hand = ring(side * 0.158, 0.135, waist - 0.026, 0.057, 0.038)
        else:
            wrist = ring(side * 0.234, 0.078, shoulder - 0.512, 0.039, 0.036)
            hand = ring(side * 0.218, 0.087, shoulder - 0.633, 0.042, 0.056)
        mesh.rings(wrist, elbow, skin)
        mesh.rings(hand, wrist, skin)
        lid(hand[::-1], skin)

    belt = ring(0, 0, waist + 0.026, 0.199, 0.132)
    chest = ring(0, 0, shoulder - 0.105, 0.23, 0.136)
    collar = ring(0, 0, shoulder + 0.019, 0.103, 0.083)
    mesh.rings(ring(0, 0, waist - 0.023, 0.202, 0.136), belt, rubber)
    mesh.rings(belt, chest, team)
    stripe = ring(0, 0, shoulder - 0.064, 0.243, 0.13)
    mesh.rings(chest, stripe, _WHITE)
    mesh.rings(stripe, collar, team)
    lid(collar, _WHITE)
    chin = ring(0, 0.044, shoulder + 0.072, 0.069, 0.085)
    temples = ring(0, 0.018, shoulder + 0.21, 0.11, 0.118)
    mesh.rings(ring(0, 0, shoulder, 0.073, 0.075), chin, skin)
    cheek = ring(0, 0.021, shoulder + 0.154, 0.104, 0.119)
    mesh.rings(chin, cheek, skin)
    # Wraparound glasses, then the baseball cap and peak.
    mesh.rings(cheek, temples, rubber)
    crown = ring(0, 0, shoulder + 0.31, 0.075, 0.083)
    mesh.rings(ring(0, 0.014, shoulder + 0.205, 0.116, 0.135), crown, cap)
    lid(crown, cap)
    h = shoulder + 0.22
    mesh.quad(
        p(-0.102, 0.09, h),
        p(0.102, 0.09, h),
        p(0.084, 0.226, h - 0.018),
        p(-0.084, 0.226, h - 0.018),
        cap,
    )


def _tool_chest(site, x, team):
    """Rolling drawer stack with recessed pulls and a stainless worktop."""
    box = site.box
    for dx in (-0.543, 0.543):
        for y in (3.34, 3.8):
            box(x + dx, y, 0.05, 0.123, 0.083, 0.16, 0x141E29)
        box(x + dx, 3.8, 0.13, 0.147, 0.104, 0.07, _STEEL)
    box(x, 3.57, 0.19, 1.34, 0.68, 0.94, team, 0.13)
    box(x, 3.57, 1.13, 1.38, 0.72, 0.043, _STEEL, 0.25)
    box(x, 3.57, 1.173, 1.31, 0.65, 0.016, _DARK)
    _panel(site, x, 3.917, 0.232, 1.236, 0.85, 0x111C28)
    for bottom, top in ((0.24, 0.47), (0.47, 0.67), (0.67, 0.83), (0.83, 0.96), (0.96, 1.08)):
        _panel(site, x, 3.925, bottom, 1.206, top - bottom - 0.016, team)
        _panel(site, x, 3.933, top - 0.072, 0.87, 0.054, _DARK)
        _panel(site, x, 3.941, top - 0.045, 0.87, 0.022, _STEEL)
        _panel(site, x - 0.526, 3.933, top - 0.086, 0.103, 0.042, _WHITE)


def _balcony(site, rng):
    """Recessed rostrum at the chicane end of the presentation bay."""
    box = site.box
    box(-9, 1.5, _DECK, 11.8, 0.20, 2.72, _CLADDING)
    # The podium and finish-line photographs show cobalt EDS chequers
    # behind the drivers and a plain metal frame around the recess.
    for row in range(4):
        for column in range(12):
            x = -12.96 + column * 0.72
            z = _DECK + 0.06 + row * 0.62
            if (row + column) % 2:
                panel(site, EDS_TILE, 0.72, z, z + 0.62, 1.61, centre=x)
            else:
                _panel(site, x, 1.61, z, 0.72, 0.62, _WHITE)
    for x in (-14.90, -4.55, -3.12):
        box(x, 1.71, _DECK, 0.13, 0.23, 2.67, _LOUVRES)
    for i, height in enumerate((0.48, 0.72, 0.32)):
        box(-10.6 + i * 1.6, 3.14, _DECK, 1.6, 1.34, height, _BLUE)
    for z in (_DECK + 0.48, _DECK + 0.93):
        box(-9, 5.17, z, 11.7, 0.052, 0.052, _STEEL)
    box(-9, 5.17, _DECK + 0.02, 11.8, 0.40, 0.20, 0x39513A)
    for i in range(44):
        x = -14.7 + i * 0.265
        blooms = rng.choice((_WHITE, 0xF93737, 0xFCA421, 0xF35785))
        _panel(site, x, 5.39, _DECK + 0.16, 0.26, rng.uniform(0.15, 0.35), blooms)
    panel(site, EDS_PODIUM, 11.8, _FASCIA + 0.03, _DECK - 0.05, _FRONT + 0.020, centre=-9)


def _canopy(site, x):
    """Shallow standing-seam panels over a lined canopy and steel rafters."""
    p, q, box = site.p, site.mesh.quad, site.box
    back, front = -5.49, 5.52
    eave, ridge = 6.23, 6.91
    thickness = 0.15
    for left, right, low, high, ink in (
        (x - 4.08, x, eave, ridge, _ROOF),
        (x, x + 4.08, ridge, eave, 0x657F71),
    ):
        q(p(left, back, low), p(right, back, high), p(right, front, high), p(left, front, low), ink)
        q(p(left, front, low - thickness), p(right, front, high - thickness),
          p(right, back, high - thickness), p(left, back, low - thickness), 0xBFBBA4)
        for y in (back, front):
            a, b = p(left, y, low), p(right, y, high)
            c, d = p(right, y, high - thickness), p(left, y, low - thickness)
            corners = (a, b, c, d) if y == front else (b, a, d, c)
            q(*corners, _FRAME)
        for quarter in (0.25, 0.50, 0.75):
            u = left + (right - left) * quarter
            z = low + (high - low) * quarter
            box(u, 0.015, z - 0.004, 0.037, 10.96, 0.027, 0x758C7C)
        for y in (0.34, 4.94):
            beam(site, (left, y, low - 0.19), (right, y, high - 0.19), 0.14, _FRAME)
    for u in (x - 4.08, x + 4.08):
        box(u, 0.015, eave - thickness, 0.07, 11.01, thickness, _FRAME)
    box(x, (front + back) / 2, ridge - 0.047, 0.09, front - back, 0.065, _CLADDING)


def _deck_canopies(site, podium):
    box = site.box
    bays = (-10, 0) if podium else CENTRES
    for x in bays:
        _canopy(site, x)
    for x in (-14.55, -5, 5, 14.55):
        width = 1.95 if abs(x) == 5 else 0.90
        box(x, 0.02, 6.10, width, 11.0, 0.17, _FRAME)

    # Set the bay's front posts at the deck edge, clear of the footboards.
    end = 5 if podium else 15
    box((end - 15) / 2, 4.94, 6.055, end + 15, 0.16, 0.19, _FRAME)
    for x in ((-15, -10, -5, 0, 5, 15) if podium else range(-15, 16, 5)):
        x *= 0.994
        y = 4.94 if podium and x < -3 else 5.335
        box(x, y, _DECK, 0.125, 0.15, 6.23 - _DECK, _FRAME)
        box(x, y, _DECK, 0.18, 0.15, 0.043, _STEEL)
        if y > 5 and x < end:
            box(x, (y + 4.94) / 2, 6.10, 0.132, y - 4.94 + 0.13, 0.129, _FRAME)
    for x in bays:
        # Short king posts support the ridge without bracing across the view.
        box(x, 4.94, 6.245, 0.095, 0.121, 0.45, _FRAME)
        box(x, 0.34, 6.19, 0.095, 0.121, 0.505, _FRAME)
        box(x, 4.83, 6.04, 0.91, 0.095, 0.065, _WHITE)


def _deck_guard(site, left):
    box = site.box
    centre, width = (left + 15) / 2, 15 - left
    y = 5.36
    # Shallow kick plate and an open diagonal balustrade with a timber cap.
    box(centre, y, _DECK + 0.012, width, 0.070, 0.115, _BLUE)
    box(centre, y, _DECK + 0.17, width, 0.066, 0.046, _FRAME)
    box(centre, y, _DECK + 1.01, width, 0.085, 0.061, _HANDRAIL)
    for x in range(left, 15, 3):
        for offset in (0, 1.5):
            start = x + offset
            high = (start + 0.75, y, _DECK + 1.02)
            beam(site, (start + 0.02, y, _DECK + 0.18), high, 0.032, _FRAME)
            beam(site, high, (start + 1.48, y, _DECK + 0.18), 0.032, _FRAME)
        box(x + 0.03, y, _DECK, 0.06, 0.08, 1.05, _FRAME)
    box(14.97, y, _DECK, 0.06, 0.08, 1.05, _FRAME)
    for x in (left + 0.06, 14.94):
        box(x, 4.15, _DECK + 1.01, 0.075, 2.42, 0.061, _HANDRAIL)
        box(x, 4.15, _DECK + 0.47, 0.057, 2.42, 0.046, _FRAME)
        box(x, 2.94, _DECK, 0.07, 0.08, 1.05, _FRAME)


def _deck_benches(site, left):
    """Split-level benches with foot space in front of the seated crowd."""
    box = site.box
    centre, width = (left + 15) / 2, 15 - left - 0.12
    for y, level, tread, tread_depth, foot_level in (
        (4.56, 0.55, 4.89, 0.87, 0.178),
        (3.28, 0.93, 3.70, 0.74, 0.558),
    ):
        box(centre, y - 0.035, _DECK + level - 0.06, width, 0.48, 0.06, _BENCH)
        box(centre, tread, _DECK + foot_level - 0.065, width, tread_depth, 0.065, _DECKING)
        for x in range(left, 16, 3):
            u = min(max(x, left + 0.1), 14.9)
            box(u, y - 0.12, _DECK, 0.082, 0.14, level - 0.058, _DARK)
            box(u, tread, _DECK, 0.083, tread_depth, foot_level - 0.060, _DARK)


def _deck_service(site, left, podium):
    """Serving hatches and low counters against the back of the spectator deck."""
    box = site.box
    if podium:
        box((left + 15) / 2, 0.455, _DECK, 15 - left, 0.08, 2.18, 0xC3BDA9)
    for x in ((0, 5, 10) if podium else (centre + HATCH for centre in CENTRES)):
        box(x, 0.54, _DECK + 0.92, 2.59, 0.09, 0.94, _FRAME)
        box(x, 0.60, _DECK + 1.02, 2.38, 0.07, 0.74, _DARK)
        box(x, 0.59, _DECK + 1.80, 2.60, 0.18, 0.09, _BLUE)
        box(x, 0.75, _DECK + 0.075, 2.41, 0.58, 0.82, _BENCH)
        box(x, 0.75, _DECK, 2.31, 0.52, 0.075, _DARK)
        box(x, 0.76, _DECK + 0.895, 2.61, 0.67, 0.074, _WHITE)
        for dx in (-0.60, 0.60):
            box(x + dx, 1.041, _DECK + 0.70, 0.28, 0.028, 0.032, _STEEL)
        # The drink dispenser and cup stacks sit just inside the serving edge.
        box(x - 0.88, 0.77, _DECK + 0.969, 0.30, 0.36, 0.43, _STEEL, 0.18)
        box(x - 0.88, 0.77, _DECK + 1.399, 0.32, 0.38, 0.05, _DARK)
        box(x - 0.88, 0.97, _DECK + 1.075, 0.075, 0.09, 0.045, _DARK)
        box(x + 0.79, 0.78, _DECK + 0.969, 0.61, 0.28, 0.028, _HANDRAIL)
        for dx in (0.63, 0.77, 0.92):
            box(x + dx, 0.78, _DECK + 0.997, 0.084, 0.084, 0.10 + 0.08 * dx, _WHITE)


def _timing_box(site):
    """Glazed timing level and landing underneath the live race-control room."""
    x, y, roof = CONTROL_ROOF
    box = site.box
    # The room above has a 7.58 x 3.70 m floor and a door at the back.
    box(x, y - 2.6, 6.09, 8.0, 7.32, 0.27, _CLADDING)
    box(x, y - 2.6, 6.36, 7.84, 7.26, 1.09, 0x435766)
    for dx in (-3.93, -2.03, 0, 2.03, 3.93):
        box(x + dx, y + 1.04, 6.36, 0.105, 0.14, 1.10, _CLADDING)
    for side in (-1, 1):
        for dy in (1, -0.8, -2.6, -4.4, -6.2):
            box(x + side * 3.94, y + dy, 6.36, 0.12, 0.09, 1.10, _CLADDING)
    box(x, y - 2.6, 7.45, 8.25, 7.82, roof - 7.45, _WHITE)
    # The canopy on the podium side is two bays wide.
    for dx in (-3.9, 3.9):
        for dy in (-6.1, 1):
            box(x + dx, y + dy, _DECK, 0.16, 0.16, 6.09 - _DECK, _CLADDING)


def _parc_ferme(site, x):
    """Black and gold sign and its flanking Grand Prix pennants."""
    _panel(site, x, _FRONT + 0.012, 2.44, 4.10, 0.61, int(PARC_FERME.paper, 16))
    if x == 7.5:
        panel(site, PARC_FERME, 2.6, 2.47, 3.02, _FRONT + 0.019, centre=x)
        return
    for row, (width, colour) in enumerate(((2.14, 0xE6BC49), (1.92, 0x275836), (1.66, 0xE6BC49))):
        _panel(site, x - 0.27, _FRONT + 0.019, 2.56 + 0.102 * row, width, 0.045, colour)
    for row in range(3):
        for column in range(4):
            if (row + column) % 2:
                _panel(site, x + 0.83 + column * 0.16 - row * 0.07, _FRONT + 0.019,
                       2.57 + row * 0.115, 0.16, 0.115, _WHITE)


def garage(site, rng, podium: bool, *, pavilion=0):
    """Demountable race garages and the pit pavilions above them."""
    box, p, q = site.box, site.p, site.mesh.quad
    box(0, -1.26, 0.05, 30, 8.48, 2.99, 0x293238)
    box(0, -0.14, 0, 30, 10.72, 0.05, 0x939185)
    box(0, -0.06, 3.04, 30, 10.76, _DECK - 3.04, _CLADDING)
    if podium:
        box(0, -2.53, _DECK, 30, 5.90, 2.28, 0x514E47)
    else:
        corporate_boxes(site, _DECK, pavilion)
    box(0, -5.54, 0.06, 30, 0.13, 6.13 if podium else _DECK - 0.06, _CLADDING)
    _panel(site, 0, _FRONT, _FASCIA, 30, _DECK - _FASCIA, int(EDS.paper, 16))
    box(0, _FRONT, _FASCIA - 0.09, 30, 0.16, 0.10, _CLADDING)
    box(0, _FRONT, _DECK - 0.018, 30, 0.14, 0.054, _CLADDING)
    if podium:
        _balcony(site, rng)
        _timing_box(site)
    _deck_canopies(site, podium)

    for x in (-14.85, -10, -5, 0, 5, 10, 14.85):
        box(x, 4.12, 0, 0.32, 2.42, 3.05, _CLADDING)
        _panel(site, x, _FRONT - 0.005, 0.06, 0.36, 2.98, _CLADDING)
        for j in range(15):
            _panel(site, x, _FRONT - 0.002, 0.11 + 0.198 * j, 0.36, 0.025, _LOUVRES)
    teams = rng.sample((_BLUE, 0xCC1D24, 0x078A74, 0xEEB41C, 0x373F57), 3)
    for i in range(6):
        x = -12.5 + 5 * i
        if not podium or i >= 3:
            panel(site, EDS, 3.12, _FASCIA + 0.032, _DECK - 0.045, _FRONT + 0.018, centre=x)
        team = teams[i // 2]
        closed = podium and i >= 3
        shutter_bottom = 0.06 if closed else 2.70
        _panel(site, x, 5.18, shutter_bottom, 4.59, 3.04 - shutter_bottom, _CLADDING)
        for j in range(0 if closed else 22, 25):
            _panel(site, x, 5.184, 0.10 + j * 0.118, 4.59, 0.018, _LOUVRES)
        if closed:
            _parc_ferme(site, x)
        _panel(site, x, 2.994, 1.4, 4.72, 0.18, team)
        _panel(site, x, 2.994, 1.61, 4.72, 0.032, _STEEL)
        box(x, -5.63, 0.06, 4.57, 0.10, 2.95, 0xB3BDBE)
        for j in range(15):
            z = 0.12 + j * 0.195
            q(p(x + 2.28, -5.685, z + 0.023), p(x - 2.28, -5.685, z + 0.023),
              p(x - 2.28, -5.685, z), p(x + 2.28, -5.685, z), _LOUVRES)
        box(x, 3.04, 2.55, 3.58, 0.14, 0.18, _DARK)
        for dx in (-0.855, 0.855):
            _panel(site, x + dx, 3.12, 2.59, 1.666, 0.095, 0xD7EEEC)
        _tool_chest(site, x - 1.27, team)
        for j in range(rng.randint(0, 2)):
            cx = x + j * 0.9 + rng.uniform(0.0, 0.37)
            _mechanic(site, rng, cx, team)

    a = -3 if podium else -15
    _deck_guard(site, a)
    _deck_benches(site, a)
    _deck_service(site, a, podium)
    for i in range(a, 15, 3):
        for z, y in ((_DECK + 0.65, 4.56), (_DECK + 1.03, 3.28)):
            for j in range(5):
                if rng.random() < 0.93:
                    _fan(site, rng, i + 0.36 + j * 0.57, y, z)


def paddock(site, team):
    """The service road behind the garages is visible on the return to the park."""
    box, p = site.box, site.p
    colour = (0x015866, 0xC94333, 0x23408A, 0xE9A621)[team % 4]
    # White peaked work awnings, open down the aisle on the paddock side.
    for x in (-10.5, -2.5):
        for a in (-3.8, 3.8):
            for b in (-3.8, 3.8):
                box(x + a, b, 0, 0.085, 0.085, 3.53, _STEEL)
        box(x, 0, 3.4, 8, 8, 0.29, _WHITE)
        low, high = [], []
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            low.append(p(x + 4 * a, 4 * b, 3.69))
            high.append(p(x + 0.11 * a, 0.11 * b, 5.96))
        site.mesh.rings(low, high, _WHITE)
        site.mesh.quad(*high, _WHITE)
        box(x, 4.01, 3.38, 7.98, 0.08, 0.14, colour)
        for j in (-2, 1):
            box(x + j, 1, 0, 1.8, 1.22, 1.05, _DARK)
            box(x + j, 1, 1.05, 1.82, 1.24, 0.09, _STEEL)
    # A low, flat-front support truck, with the cab facing the infield.
    box(8, -1, 0.61, 3.2, 9, 3.3, _WHITE)
    box(8, -1, 2.67, 3.26, 9.04, 0.47, colour)
    box(8, 4.85, 0.42, 3.21, 2.6, 2.87, colour)
    box(8, 4.85, 1.94, 3.25, 2.66, 1.14, 0x203749, 0.28)
    box(8, 6.20, 0.81, 2.38, 0.10, 0.71, _DARK)
    for dx in (-1.31, 1.31):
        for y in (-4, -2.6, 4.88):
            box(8 + dx, y, 0, 0.74, 1.1, 1.1, 0x22222A)
        box(8 + dx, 6.19, 1.08, 0.46, 0.13, 0.31, 0xFFE7B7)
    box(8, 6.18, 0.51, 3.25, 0.18, 0.26, _STEEL)
    box(8, 4.88, 3.29, 3.29, 2.73, 0.14, _WHITE)
