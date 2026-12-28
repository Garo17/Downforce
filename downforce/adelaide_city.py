"""Adelaide CBD seen from the 1995 Grand Prix circuit.

Positions are in the circuit's east, south, up frame, in metres. Ground levels
are independent of the local road grid, which ends at the parklands. See
circuits/Adelaide_1995.md for dates, sources and reconstruction limits.
"""

from math import cos, radians, sin
from typing import NamedTuple

from .adelaide_cranes import beam
from .goldstone import _Mesh, _Site


class Tower(NamedTuple):
    name: str
    year: int
    x: float
    y: float
    ground: float
    height: float


# Architectural heights above the street exclude aerials. The list is fixed
# to November 1995, including the city's then nine buildings of 75 m or more.
TOWERS = (
    Tower("91 King William Street", 1988, -1073, 336, 44.7, 131.6),
    Tower("30 Pirie Street", 1987, -871, 400, 45.6, 104),
    Tower("Grenfell Centre", 1975, -881, 335, 44.9, 103),
    Tower("Hyatt Regency", 1989, -1275, -132, 35.5, 91),
    Tower("Australis House", 1991, -706, 307, 45.7, 91),
    Tower("AMP Building", 1968, -1042, 16, 41.6, 75),
    Tower("33 King William Street", 1971, -1039, 104, 42.6, 75),
    Tower("Wakefield House", 1980, -785, 709, 45.1, 75),
    Tower("Myer Centre", 1991, -893, 17, 43.2, 75),
)

STONE = 0xD0BDA2
SLATE = 0x495562
COPPER = 0x596F69


def _block(mesh, x, y, angle=-3.5):
    # North Terrace and the CBD grid turn slightly north towards the east.
    a = radians(angle)
    return _Site(mesh, (x, y), (-sin(a), cos(a)))


def _prism(site, plan, base, top, colour, pitch=0, taper=1):
    """Build a convex footprint, with an optional setback at the top."""
    p, quad = site.p, site.mesh.quad
    lower = [p(x, y, base) for x, y in plan]
    upper = [p(x * taper, y * taper, top) for x, y in plan]
    for i in range(len(plan)):
        quad(lower[i - 1], lower[i], upper[i], upper[i - 1], colour, pitch)
        quad(upper[i - 1], upper[i], p(0, 0, top), p(0, 0, top), colour)


def _tower(mesh, tower):
    """Window pitch in the last channel. Negative values favour vertical ribs."""
    name, _, x, y, z, height = tower
    site = _block(mesh, x, y)
    box = site.box
    top = z + height
    if name == "91 King William Street":
        # Rose granite. The blunt end of the wedge faces the eastern parklands.
        plan = ((-21, -21), (-12, -25), (22, -5), (22, 5), (-11, 24), (-21, 19))
        _prism(site, plan, z, top - 11, 0xBF8676, 3.9)
        _prism(site, plan, top - 11, top - 8, 0x614A46)
        _prism(site, plan, top - 8, top - 2, 0xC18C7A)
        _prism(site, plan, top - 2, top, 0x805B52, taper=0.94)
        for a, b in plan:
            box(a, b, z, 1.5, 1.5, height - 2, 0xCD9785)
        # Recesses in the granite cap follow the two oblique returns.
        for a, b in ((plan[1], plan[2]), (plan[3], plan[4])):
            face = [
                (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])) for t in (0.23, 0.46, 0.69)
            ]
            for u, v in face:
                box(u, v, top - 8, 1.52, 1.52, 6, 0x805C56)
    elif name == "30 Pirie Street":
        plan = ((-24, -10), (-14, -20), (7, -20), (23, -4), (24, 10), (13, 20), (-8, 20), (-25, 4))
        _prism(site, plan, z, top - 8, 0xAFBCC2, 4.15)
        _prism(site, plan, top - 8, top - 4, SLATE)
        _prism(site, plan, top - 4, top, 0xCCCFCA)
        for a, b in ((-9, -18), (8, 18), (21, 3), (-21, -3)):
            box(a, b, z, 4, 5, height - 4, 0x98A2A9)
        for side in (-1, 1):
            box(0, side * 20, top - 7.5, 14, 0.6, 2.9, 0x404E58)
    elif name == "Grenfell Centre":
        # The Black Stump had a 10 m aerial by 1980.
        box(0, -13, z, 36, 60, 12, 0x595451)
        box(0, 0, z + 12, 33, 34, height - 16, 0x343D45, 3.8)
        box(0, 0, top - 4, 33.2, 34.2, 4, 0x282C32)
        for corner in (-1, 1):
            box(16.5, 16.8 * corner, z + 12, 0.63, 0.72, height - 13, 0x222D35)
        box(0, 0, top, 3.6, 3.6, 1.6, 0x313C42)
        box(0, 0, top, 1.15, 1.15, 10, SLATE)
    elif name == "Hyatt Regency":
        box(0, 0, z, 57, 73, 15, STONE)
        plan = ((-24, -8), (-9, -22), (9, -22), (24, -8), (24, 8), (9, 22), (-9, 22), (-24, 8))
        _prism(site, plan, z + 15, top - 4, 0xE4BFA2, -3.35)
        _prism(site, plan, top - 4, top, 0xD9B599, taper=0.88)
        for a, b in plan:
            box(a, b, z + 15, 2, 2, height - 19, 0xE6C4A9)
    elif name == "Australis House":
        box(0, 0, z, 55, 46, 14, STONE)
        for low, high, w, d in (
            (14, 72, 35, 26),
            (72, 82, 30, 24),
            (82, 88, 24, 21),
            (88, 91, 18, 17),
        ):
            box(0, 0, z + low, w, d, high - low, 0xD7C6B0, 3.85)
            for side in (-1, 1):
                for edge in (-1, 1):
                    box(
                        side * (w / 2 - 0.8),
                        edge * (d / 2 - 0.8),
                        z + low,
                        2,
                        2,
                        high - low,
                        0xDFCDB4,
                    )
    elif name == "AMP Building":
        box(0, 0, z, 29, 53, height - 5, 0xBBB5A5, -3.75)
        box(0, 0, top - 5, 29, 53, 5, 0xA39987)
    elif name == "33 King William Street":
        box(0, 0, z, 29, 26, height - 4, 0x9C998D, 3.42)
        box(-3, 0, top - 4, 20, 20, 4, 0x858885)
    elif name == "Wakefield House":
        box(0, 0, z, 51, 27, 10, STONE)
        box(0, 0, z + 10, 30, 27, height - 14, 0xCDB495, -3.6)
        for rib in range(-12, 13, 4):
            box(15, rib, z + 10, 0.6, 0.69, height - 14, 0xD9C3A5)
        for side in (-1, 1):
            box(0, side * 13, z + 10, 31, 1.6, height - 10, 0xCFB597)
        box(0, 0, top - 4, 30, 26, 4, 0xB59C82)
        for rib in range(-9, 10, 3):
            box(15.1, rib, top - 3.68, 0.48, 1.98, 2.57, 0x827568)
    elif name == "Myer Centre":
        box(-4, 32, z, 100, 131, 36, 0xC4AE95, 4.5)
        plan = ((-23, -4), (-5, -22), (5, -22), (23, -5), (23, 5), (5, 23), (-4, 23), (-23, 5))
        _prism(site, plan, z + 36, top - 4, 0xC8A075, 5.8)
        _prism(site, plan, top - 4, top, SLATE, taper=0.86)
        box(18, -20, z + 36, 11, 11, 36, 0xC39F83)


def _steeple(site, z, height, width, roof):
    box = site.box
    box(0, 0, z, width, width, height * 0.63, STONE)
    box(0, 0, z + height * 0.54, width + 0.6, width + 0.6, 1, 0xAD997A)
    r = 0.53 * width
    _prism(
        site, ((-r, -r), (r, -r), (r, r), (-r, r)), z + height * 0.63, z + height, roof, taper=0.035
    )


def _civic(mesh):
    # Albert Tower and Victoria Tower on opposite sides of King William Street.
    for x, y, z, w, h in ((-963, 475, 45.3, 6.4, 46), (-999, 573, 44.9, 7.5, 48)):
        site = _block(mesh, x, y)
        site.box(0, 0, z, w, w, h - 11, STONE)
        site.box(0, 0, z + h - 14, w + 1, w + 1, 1.5, 0xDAC8A8)
        site.box(0, 0, z + h - 11, w - 0.6, w - 0.6, 5, 0xAA987D, -3)
        r = w * 0.55
        _prism(site, ((-r, -r), (r, -r), (r, r), (-r, r)), z + h - 6, z + h, COPPER, taper=0.26)
    _block(mesh, -1019, 545).box(0, 0, 45, 46, 64, 17, STONE, 4.7)
    _block(mesh, -935, 481).box(0, 0, 45, 48, 44, 19, STONE, 4.7)
    _block(mesh, -869, 614).box(0, 0, 44.9, 33, 26, 67, 0x9A9D96, 3.8)  # Reserve Bank
    _block(mesh, -866, 647).box(0, 0, 45, 36, 39, 70, 0xC7B39C, 4.3)  # State Administration
    _block(mesh, -592, 301).box(0, 0, 45.4, 36, 41, 66, 0xA6988A, 4.1)  # Wyatt House
    _block(mesh, -1033, 155).box(0, 0, 43.2, 23, 32, 52, 0xB0917D, -3.7)  # CML
    _block(mesh, -944, 360).box(0, 0, 45.3, 46, 41, 69, 0xD6CFBF, 4.3)  # Commonwealth Bank
    _block(mesh, -1222, 492).box(0, 0, 44.6, 22, 64, 65, 0x997D70, 4.65)  # Waymouth exchange
    _block(mesh, -1089, 10).box(0, 0, 40.1, 47, 17, 70, 0xD5C2A8, -3.6)  # North Terrace hotel
    hilton = _block(mesh, -1081, 809)
    hilton.box(0, 0, 44.2, 50, 52, 14, STONE)
    hilton.box(0, 0, 58.2, 49, 33, 52, 0xCEC1B2, 3.25)
    hilton.box(-5, 0, 110.2, 38, 21, 3, 0xADA191)
    _block(mesh, -431, -178).box(0, 0, 37.9, 52, 34, 39, 0xB39783, 3.9)  # Napier
    # St Peter's twin spires and the nearer Scots and St Stephen's churches.
    _block(mesh, -1127, -1002, -38.8).box(0, 0, 31.2, 28, 71, 21, STONE)
    for x, y in ((-1116, -975), (-1103, -985)):
        _steeple(_block(mesh, x, y, -38.8), 31.2, 51, 10, 0xA28F73)
    _block(mesh, -483, -23).box(0, 0, 43.2, 16, 33, 14, STONE)
    _steeple(_block(mesh, -478, -36), 43.2, 37, 6, SLATE)
    _block(mesh, -340, 675).box(0, 0, 47.8, 11, 27, 11, 0xB38670)
    _steeple(_block(mesh, -340, 686), 47.8, 29, 5, SLATE)
    # St Francis Xavier's tower was still under construction in November 1995.
    _block(mesh, -827, 797).box(0, 0, 45.2, 28, 52, 18, STONE)
    _block(mesh, -837, 777).box(0, 0, 45.2, 8, 8, 24, STONE)
    # ETSA headquarters south of the parklands, before the apartment conversion.
    etsa = _block(mesh, 1156, 2072)
    etsa.box(0, 0, 57.5, 76, 21, 50, 0xC1BBAF, 3.6)
    etsa.box(0, -12, 57.5, 9, 6, 52, 0xBAA98E)


def _hospitals(mesh):
    # Royal Adelaide Hospital before the move to the west end of North Terrace.
    # Low wings face the street, with the ward blocks behind them.
    for x, y, w, d, floors in (
        (-224, -124, 29, 33, 3),
        (-189, -145, 17, 38, 3),
        (-159, -153, 25, 52, 4),
        (-125, -156, 15, 52, 3),
        (-34, -186, 23, 113, 6),
        (-134, -213, 136, 39, 8),
        (-155, -284, 99, 67, 4),
    ):
        roof = 37 + floors * 3.75
        box = _block(mesh, x, y).box
        box(0, 0, 33, w, d, roof - 33, 0xC2AB94, 3.75)
        box(0, 0, roof, w + 0.5, d + 0.5, 0.7, 0xE0DCCB)
        box(0, 0, roof + 0.7, w * 0.54, d * 0.56, 2.8, 0x99897D)
        if floors >= 6:
            # Recessed ward windows behind continuous sunshades.
            for floor in range(2, floors):
                box(0, d / 2, 37 + floor * 3.75, w, 1.5, 0.33, 0xE4D9C4)
                box(w / 2, 0, 37 + floor * 3.75, 1.5, d, 0.33, 0xE4D9C4)
            for offset in (-0.34, 0.34):
                box(w * offset, 0, roof + 0.7, 4.5, 5, 2.3, SLATE)
                box(w * offset, 0, roof + 3, 4.9, 5.4, 0.4, 0xD3D2BE)
    # The V-shaped red brick residential wing opened in 1969.
    for x, y, angle in ((-186, -334, -23), (-139, -336, 17)):
        _block(mesh, x, y, angle).box(0, 0, 32.9, 48, 13, 35, 0xAA7463, 3.2)
    _block(mesh, -163, -344).box(0, 0, 32.9, 12, 15, 37, 0xB28475)
    # Rose Park. The six-storey Queen Victoria Hospital still stood in
    # November, before the additional penthouse floors of the conversion.
    box = _block(mesh, 1275, 1196).box
    box(0, 0, 53.8, 61, 16, 22, 0xD2BB9E, 3.65)
    box(0, 10, 53.8, 14, 5, 22, 0xA56C56, 3.65)
    box(0, -14, 53.8, 61, 9, 8, STONE, 4)
    box(0, 0, 75.8, 61.6, 16.6, 0.5, 0xDFDACC)
    box(-14, 0, 76.3, 12, 8, 2.1, 0xBAB5AC)


def _east_end(mesh):
    """Low-rise infill between the survey landmarks, arranged on the street grid.

    These are indicative shop, warehouse and office roofs. Leave openings for
    the main cross streets and Hindmarsh Square, and keep the east fringe low.
    """
    brick = (0xB88A6F, 0xD2BB92, 0xA9725E, 0xBFB7A6, 0xCAB793, 0x8E6956)
    iron = (0xA49786, 0xA05B43, 0x75848A, 0xBCC0B5, 0x8C7468)
    gravel = (0x93887C, 0xB7AA96, 0x797D7A, 0xA39D8F)

    def warehouse(site, w, d, top, wall, roof, lantern):
        # The gables face the parklands. Long glazed lanterns break up the
        # iron ridges on the deeper sheds without lifting the skyline.
        p = site.p
        r = w / 2
        bays = round(d / 14)
        span = d / bays
        ridge = top + min(2.3, span * 0.18)
        for i in range(bays):
            y = (i + 0.5) * span - d / 2
            a, b = y - span / 2, y + span / 2
            left, right = p(-r, y, ridge), p(r, y, ridge)
            mesh.quad(p(-r, a, top), p(r, a, top), right, left, roof)
            mesh.quad(left, right, p(r, b, top), p(-r, b, top), roof)
            mesh.quad(p(-r, b, top), p(-r, a, top), left, left, wall)
            mesh.quad(p(r, a, top), p(r, b, top), right, right, wall)
            if lantern and i % 2 == 0:
                site.box(0, y, ridge - 0.55, w * 0.64, 2.4, 1.1, 0x405661)
                site.box(0, y, ridge + 0.55, w * 0.66, 2.8, 0.24, 0xC6C2AF)

    # Rows run back from North Terrace through Rundle, Grenfell, Pirie,
    # Flinders, Wakefield and Angas. Heights taper south of the business core.
    for row, (start, stop) in enumerate(
        (
            (-31, 65),
            (94, 202),
            (233, 355),
            (385, 494),
            (523, 628),
            (666, 772),
            (802, 915),
            (944, 1044),
        )
    ):
        for col, west in enumerate((151, 213, 289, 373, 472, 550, 648, 747, 831)):
            if row in (1, 2) and 350 < west < 490:
                continue
            step = 33 if west < 300 else 46
            for j, y in enumerate(range(start + step // 2, stop, step)):
                pick = (row * 17 + col * 13 + j * 7 + row * col) % 23
                w, d = 31 + pick % 4 * 5, step - 2 - (pick % 3) * 3
                # Shorten the last lot where a full bay would jut into Pirie Street.
                overshoot = max(0, y + d / 2 - stop)
                y -= overshoot / 2
                d -= overshoot
                x = -west + 0.061 * y
                south = y + 0.061 * west
                if any(abs(x - t.x) < w / 2 + 26 and abs(south - t.y) < d / 2 + 26 for t in TOWERS):
                    continue
                if any(
                    abs(x - u) < w / 2 + a and abs(south - v) < d / 2 + b
                    for u, v, a, b in (
                        (-592, 301, 18, 21),
                        (-340, 675, 8, 15),
                        (-860, 630, 26, 39),
                        (-827, 797, 14, 26),
                        (-483, -23, 10, 17),
                    )
                ):
                    continue
                z = 42 + min(7, y * 0.008)
                floors = 1 + pick % 2 if row >= 5 or west < 260 else 2 + pick % 4
                top = z + floors * 3.6 + 1.5
                site = _block(mesh, x, south)
                box = site.box
                wall = brick[pick % len(brick)]
                style = (pick + row + j) % 7
                # Set back the penthouse on some of the taller office blocks.
                setback = 3.6 if floors >= 4 and style < 4 else 0
                pitch = -3.6 if floors >= 3 and style % 2 else 3.6
                box(0, 0, z - 5, w, d, top - z + 5 - setback, wall, pitch)
                if setback:
                    w, d = w - 7, d - 7
                    box(0, 0, top - setback, w, d, setback, STONE, pitch)
                if floors <= 2 and style < 4:
                    warehouse(site, w, d, top, wall, iron[pick % len(iron)], style % 2)
                    continue

                # Pale coping on the east side of the darker gravel roofs.
                deck = top + 0.65
                box(0, 0, top, w + 0.35, d + 0.35, 0.65, gravel[pick % len(gravel)])
                box(w / 2, 0, deck, 0.95, d + 0.35, 0.65, STONE)
                if floors >= 4:
                    # Lift overruns, the screened plant deck and a pair of
                    # smaller condensers on the service side of the roof.
                    side = 1 if style % 2 else -1
                    box(-w * 0.23, d * 0.12 * side, deck, 7.5, d * 0.48, 3.7, 0xBAA892)
                    box(2, -d * 0.23 * side, deck, w * 0.31, 6.4, 2.1, SLATE)
                    for dx in (2, 8):
                        box(dx, 5 * side, deck, 4, 5.5, 2.2, 0x967C6A)
                        box(dx, 5 * side, deck + 2.2, 4.3, 5.8, 0.29, 0xD3CFC7)
                elif floors == 3:
                    box(-w * 0.21, 2, deck, 7, d * 0.48, 2.9, wall)
                    box(4, -d * 0.21, deck, w * 0.27, 5, 1.7, SLATE)
                else:
                    box(w / 2, 0, deck + 0.65, 0.95, d * 0.4, 1.15, wall)
                    box(w / 2, 0, deck + 1.8, 1.25, d * 0.42, 0.25, STONE)
                    box(-w * 0.3, -d * 0.28, deck, 1.3, 1.7, 2.5, 0x8C5C4E)


def _tower_crane(mesh):
    """Illustrative East End building site between Flinders and Wakefield."""
    site = _block(mesh, -141, 654, -78)
    box = site.box
    yellow, orange, wire = 0xFFB721, 0xE85421, 0x35414A
    # The apron is at 49.2 m. Sink the slab into the slope and stand twelve
    # four-metre lattice sections on it. Slightly oversize the distant steel.
    box(0, 0, 48.5, 7, 7, 1.5, 0xACA390)
    for x in (-1.4, 1.4):
        for y in (-1.4, 1.4):
            box(x, y, 50, 0.42, 0.42, 48, yellow)
    for i in range(12):
        z = 50 + 4 * i
        a = 1.4 if i % 2 else -1.4
        for b in (-1.4, 1.4):
            beam(site, (a, b, z), (-a, b, z + 4), 0.26, yellow)
            beam(site, (b, -a, z), (b, a, z + 4), 0.26, yellow)
            if i % 3 == 0:
                box(0, b, z, 3.16, 0.32, 0.35, orange)
                box(b, 0, z, 0.32, 3.16, 0.35, orange)

    # Slewing platform, glazed cab, winch and concrete ballast slabs.
    box(0, 0, 98, 3.6, 3.6, 0.7, wire)
    box(0, 0, 98.7, 5.2, 5.4, 0.6, orange)
    box(1.4, 1.95, 99.3, 2.2, 1.5, 1.9, 0x214259)
    box(1.4, 1.95, 101.2, 2.6, 1.8, 0.38, 0xFFF3CC)
    box(-8, 0, 99.3, 16, 2.7, 0.85, yellow)
    box(-8.4, 0, 100.15, 4, 2.4, 1.7, orange)
    for x in (-15.4, -14.3, -13.2, -12.1):
        box(x, 0, 97.9, 1, 3, 3.6, 0x938F82)

    # Triangular jib with pendant ties running up to the tower head.
    for side in (-1, 1):
        box(25.5, side, 99.45, 51, 0.39, 0.39, yellow)
        for x in range(0, 51, 3):
            for foot in (x, x + 3):
                beam(site, (foot, side, 99.65), (x + 1.5, 0, 101.8), 0.24, yellow)
        for x in (-2, 2):
            beam(site, (x, side, 99.5), (0, side * 0.4, 111.5), 0.38, yellow)
    box(25.5, 0, 101.6, 51, 0.4, 0.4, yellow)
    box(50.7, 0, 99.3, 0.65, 2.4, 2.8, orange)
    box(0, 0, 111.2, 1, 1.5, 0.8, orange)
    for x, z in ((-15, 101.5), (19.5, 102), (43.5, 102)):
        beam(site, (0, 0, 111.5), (x, 0, z), 0.22, wire)

    # Park the unloaded hook well above the roofs.
    box(36, 0, 98.8, 2.1, 2.5, 0.75, wire)
    for x in (35.6, 36.4):
        box(x, 0, 84, 0.16, 0.16, 14.8, wire)
    box(36, 0, 83, 1.36, 0.86, 1.3, orange)
    beam(site, (36, 0, 83), (35.65, 0, 82), 0.28, wire)
    beam(site, (35.65, 0, 82), (36.3, 0, 81.9), 0.28, wire)
    beam(site, (36.3, 0, 81.9), (36.55, 0, 82.5), 0.28, wire)


def city_mesh():
    """One static world-space mesh. Upload once, with no distance switching."""
    mesh = _Mesh()
    for tower in TOWERS:
        _tower(mesh, tower)
    _civic(mesh)
    _hospitals(mesh)
    _east_end(mesh)
    _tower_crane(mesh)
    return mesh.vertices()
