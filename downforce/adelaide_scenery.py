"""Adelaide in November 1995. All placements are in metres from the grid."""

import math

import numpy as np

from . import adelaide_parody
from .adelaide import (
    BLUE,
    GOLD,
    GUTTER_IN,
    GUTTER_WIDTH,
    GUTTERS,
    KERBS,
    PIT_IN,
    PIT_OUT,
    PIT_WALL,
    STATE,
    cross_sections,
    grates,
    half_widths,
)
from .adelaide_ads import (
    ART,
    BRAKING_BOARDS,
    BRIDGES,
    EDS,
    EDS_PLATE,
    ad_layer,
    panel,
    wall_prints,
)
from .adelaide_buildings import market, stag_hotel
from .adelaide_cranes import MOUNTS, recovery_crane
from .adelaide_event import camera_crane, event_furniture
from .adelaide_ground import add_grass
from .adelaide_paddock import build_paddock
from .adelaide_park import victoria_park
from .adelaide_pits import garage, paddock
from .adelaide_stand_mesh import build_grandstands
from .adelaide_streets import brabham_frontages, streetscape
from .adelaide_surrounds import build_surrounds
from .adelaide_villages import build_concourses, build_villages
from .goldstone import CAP, CONCRETE, KERB, STEEL, _Grounds, _Site

WHITE = 0xFAF6E9
WIRE = 0x555F60

# A face of painted tyres in front of the perimeter at the principal escapes.
# The intervals are approximate. Each stack terminates at the collision line.
TYRE_BANKS = {
    -1: ((1828, 1876), (2696, 2708), (2712, 2732), (3432, 3472), (3548, 3564)),
    1: ((2950, 2970),),
}
_TYRE_PAINT = (BLUE, GOLD, 0xCA3035, GOLD, BLUE, 0xE8E7D8)


def _kerbs(mesh, road, normal, side, gap, half):
    def at(j, f, height):
        edge = half[j] + 0.38 + f * min(1.22, gap[j] - 0.47)
        return (*(road[j] + side * normal[j] * edge), height)

    for first, last in KERBS[side]:
        h = 0.155 if 1740 < first < 1900 else 0.105
        for i in range(first, last, 2):
            a, b = (i, i + 2) if side == 1 else (i + 2, i)
            ink = STATE[(i // 2) % 4]
            for d, e, z, w in ((0, 0.34, 0.016, h), (0.34, 1, h, 0.014)):
                mesh.quad(at(a, d, z), at(b, d, z), at(b, e, w), at(a, e, w), ink)
                mesh.slab(KERB, a, b, d, e)


def _gutters(mesh, road, normal, side, half):
    """Concrete water tables between the white edge and the temporary wall."""
    outward = normal * side
    edge = road + outward * (half[:, None] + GUTTER_IN)
    width, lip = GUTTER_WIDTH, GUTTER_WIDTH + 0.10

    def at(i, d, z):
        return (*(edge[i] + outward[i] * d), z)

    for start, end in GUTTERS:
        drains = grates(start, end)
        for i in range(start, end):
            a, b = (i, i + 1) if side > 0 else (i + 1, i)
            if i in drains:
                _grate(mesh, edge[a], edge[b], outward[a], outward[b])
            else:
                mesh.quad(
                    at(a, 0, 0.018),
                    at(b, 0, 0.018),
                    at(b, width, 0.028),
                    at(a, width, 0.028),
                    0x968E7E,
                )
                mesh.slab(CAP, a, b)
            # A shallow bevel catches the sun along the outside of the channel.
            mesh.quad(
                at(a, width, 0.028),
                at(b, width, 0.028),
                at(b, lip, 0.066),
                at(a, lip, 0.066),
                0xB5AC99,
            )
            mesh.slab(CAP, a, b, 0.77, 1)
            mesh.quad(
                at(a, lip, 0.066), at(b, lip, 0.066), at(b, lip, 0), at(a, lip, 0), 0x605A51
            )


def _grate(mesh, a, b, na, nb):
    """Dark openings between the crossbars and polished cast iron frame."""

    def at(u, v, z):
        d = v * GUTTER_WIDTH
        return (*((1 - u) * (a + d * na) + u * (b + d * nb)), z)

    def plate(left, right, near, far, z, ink):
        mesh.quad(
            at(left, near, z), at(right, near, z), at(right, far, z), at(left, far, z), ink, 0.22
        )

    plate(0, 1, 0, 1, 0.014, 0x1B2021)
    for y in (0, 0.44, 0.88):
        plate(0, 1, y, y + 0.12, 0.032, 0x66635F)
    for j in range(11):
        x = j * 0.095
        plate(x, x + 0.05, 0.12, 0.88, 0.030, 0x595A55)
        mesh.quad(
            at(x, 0.12, 0.014),
            at(x, 0.12, 0.03),
            at(x, 0.88, 0.03),
            at(x, 0.88, 0.014),
            0x3B3733,
        )


def _barriers(mesh, road, normal, side, distance, *, parody):
    """Interlocking concrete blocks, steel uprights, top return and pit Armco."""
    from .adelaide_press import SITES
    from .rescue_posts import SITES as rescue

    n = side * normal
    front = road + n * distance[:, None]
    for start, end in TYRE_BANKS[side]:
        # Set the supporting concrete back, leaving the actual impact surface
        # in place. The centres also follow the changing radius of the hairpin.
        for i in range(start, end):
            length = np.linalg.norm(front[i + 1] - front[i])
            columns = max(1, round(length / 0.64))
            for j in range(columns):
                f = (j + 0.5) / columns
                centre = (1 - f) * front[i] + f * front[i + 1] + 0.32 * n[i]
                colour = _TYRE_PAINT[(i - start) // 2 % len(_TYRE_PAINT)]
                _tyres(_Site(mesh, centre, -n[i]), length / columns, colour)
        front[start : end + 1] += n[start : end + 1] * 0.67
    rail, back = front + n * 0.38, front + n * 0.68
    prints = wall_prints(side, parody=parody)
    mirror_start = adelaide_parody.WALL_CENTRE - adelaide_parody.WALL_LENGTH // 2
    mirror_end = mirror_start + adelaide_parody.WALL_LENGTH
    for i in range(0, len(road), 2):
        a, b = (i - 2, i) if side == 1 else (i, i - 2)
        # The garage frontage itself encloses the working side of the lane.
        if side > 0 and (i > len(road) - 200 or i <= 24):
            continue
        # These are painted concrete faces. Map one continuous print across
        # neighbouring blocks, with the top edge following the terrain exactly.
        ink = (0xD4CFC2, 0xD7D4C9, 0xCBC7BC, 0xD5D1C4)[i // 4 % 4]
        strip = prints.get((i - 2) % len(road))
        if strip is not None:
            mesh.poster((*front[b], 1), (*front[a], 1), (*front[a], 0), (*front[b], 0), *strip)
            mesh.slab(CONCRETE, b, a, 1, 0)
        else:
            mesh.quad((*front[a], 0), (*front[b], 0), (*front[b], 1), (*front[a], 1), ink)
            mesh.slab(CONCRETE, a, b)
        if parody and mirror_start < i <= mirror_end:
            left, right = front[b] - n[b] * 0.06, front[a] - n[a] * 0.06
            start = i - 2 - mirror_start if side < 0 else mirror_end - i
            width = adelaide_parody.WALL_LENGTH
            mesh.poster(
                (*left, 2.56), (*right, 2.56), (*right, 0.08), (*left, 0.08),
                ad_layer(adelaide_parody.MIRROR_WALLS[side]), start / width, (start + 2) / width,
            )
        mesh.quad((*front[a], 1), (*front[b], 1), (*back[b], 1), (*back[a], 1), 0xD8D9D1)
        mesh.slab(CAP, a, b)
        mesh.quad((*back[b], 0), (*back[a], 0), (*back[a], 1), (*back[b], 1), 0xB4B7B3)
        mesh.slab(CONCRETE, b, a)
        if i % 4 == 0:
            post = _Site(mesh, rail[i], -n[i])
            post.box(0, 0, 1, 0.082, 0.082, 2.1, WIRE, 0.2)
            p = post.p
            mesh.quad(
                p(-0.05, 0, 3.1),
                p(0.05, 0, 3.1),
                p(0.05, 0.41, 3.55),
                p(-0.05, 0.41, 3.55),
                WIRE,
            )
        for z in (1.32, 1.65, 1.98, 2.31, 2.64, 3.08, 3.55):
            # Rescue staff step over the concrete through a break in the wire.
            if z < 3.08 and side in (rescue.get(i), rescue.get(i - 2)):
                continue
            # Lens opening in the press bay. Keep the uprights and wall intact.
            if z in (1.98, 2.31) and side in (SITES.get(i), SITES.get(i - 2)):
                continue
            line = front if z == 3.55 else rail
            w = 0.042 if z >= 3 else 0.021
            mesh.quad((*line[a], z), (*line[b], z), (*line[b], z + w), (*line[a], z + w), WIRE)
        if i % 4 == 0:
            # The recesses in the base separate each length of wall.
            m = front[i] - n[i] * 0.02
            v = front[b] - front[a]
            v *= 0.105 / np.linalg.norm(v)
            mesh.quad(
                (*(m - v), 0),
                (*(m + v), 0),
                (*(m + v), 0.11),
                (*(m - v), 0.11),
                0x353A3C,
            )


def _bridge(site, station, *, parody):
    """Lattice footbridges and the start signal gantry, facing the approach."""
    grid = station == 32
    box, p, q = site.box, site.p, site.mesh.quad
    for side in (-1, 1):
        x = 20 if grid and side > 0 else side * 11.7
        for y in (-1.02, 1.02):
            box(x, y, 0, 0.25, 0.25, 6.1, STEEL)
            box(x, y, 0, 0.6, 0.6, 0.85, WHITE)
        for j in range(4):
            z = 1.48 * j
            u = 0.97 * (-1) ** j
            q(
                p(x, -u, z),
                p(x, u, z + 1.48),
                p(x, u, z + 1.68),
                p(x, -u, z + 0.2),
                WIRE,
            )
        if not grid:
            # The steps run along the outside of the catch fence.
            for j in range(27):
                box(x, -1.25 - 0.29 * j, 5.9 - j * 0.22, 1.95, 0.34, 0.21, 0x777E83)
            for edge in (-0.9, 0.9):
                x0 = x + edge
                q(
                    p(x0, -1.2, 7.15),
                    p(x0, -9, 1.29),
                    p(x0, -9, 1.17),
                    p(x0, -1.2, 7.03),
                    STEEL,
                )
                for j in range(0, 27, 5):
                    box(x0, -1.25 - 0.29 * j, 5.9 - j * 0.22, 0.06, 0.06, 1.28, STEEL)
    if grid:
        # Support the gantry on the garage side, clear of the through lane.
        box(16.5, 0, 5.94, 8, 2.45, 0.23, 0x767F88)
        box(16.5, 0, 6.17, 8, 2.45, 0.35, BLUE)
    box(0, 0, 5.94, 25, 2.45, 0.23, 0x767F88)
    width = 25
    height = 3.10 if grid else 2.35
    if grid:
        # Roof and dark screen above the city name visible from the grid.
        box(0, 0, 6.17 + height, width, 2.45, 1.38, 0x233966)
        box(0, 0, 7.55 + height, width + 0.3, 2.72, 0.15, STEEL)
        for x in range(-11, 12, 2):
            box(x, 0, 6.50 + height, 1.82, 2.49, 0.85, 0x152437, 0.28)
    for sign, ad in zip((1, -1), BRIDGES[station], strict=True):
        # The print itself is the face. A solid panel just behind the ink
        # breaks through it at the depth precision of the last grid row.
        legacy = adelaide_parody.BRIDGES.get((station, sign)) if parody else None
        bottom, top = 6.17, 6.17 + height
        paint = int(ad.paper, 16)
        if legacy is not None:
            span = legacy.bridge_width
            bottom = 6.17 + (height - legacy.bridge_height) / 2
            top = bottom + legacy.bridge_height
            if legacy.style == "mirror":
                bottom, top = 6.30, 8.32
            ad, paint = legacy, BLUE
            box(0, sign * 1.15, 6.17, span, 0.18, bottom - 6.17, paint)
            box(0, sign * 1.15, top, span, 0.18, 6.17 + height - top, paint)
        else:
            span = 24 if ad == EDS else (23.8 if grid else 19.2)
        for end in (-1, 1):
            box(end * (width + span) / 4, sign * 1.15, 6.17,
                (width - span) / 2, 0.18, height, paint)
        box(0, sign * 1.15, 6.17 + height, width, 0.22, 0.068, STEEL)
        if ad == EDS:
            for x in (-8, 0, 8):
                panel(site, ad, 8, bottom, top, sign * 1.24, centre=x)
        else:
            panel(site, ad, span, bottom, top, sign * 1.24)


def _pit_divider(mesh, road, normal):
    """Low blue wall, doubled steel guardrail and a striped end cap at entry."""

    def at(s, y, z):
        return (*(road[s] + normal[s] * (PIT_WALL + y)), z)

    for i in range(PIT_IN, PIT_OUT, 4):
        j = i + 4
        mesh.poster(at(j, 0, 1), at(i, 0, 1), at(i, 0, 0), at(j, 0, 0), ART.index(EDS))
        mesh.slab(CONCRETE, j, i, 1, 0)
        mesh.quad(at(i, 0.8, 0), at(j, 0.8, 0), at(j, 0.8, 1), at(i, 0.8, 1), 0xB8C0BE)
        mesh.slab(CONCRETE, i, j)
        mesh.quad(at(i, 0, 1), at(j, 0, 1), at(j, 0.8, 1), at(i, 0.8, 1), WHITE)
        mesh.slab(CAP, i, j)
        p = _Site(mesh, at(i, 0, 0)[:2], -normal[i]).p
        mesh.quad(
            p(-0.094, 0.012, 0),
            p(0.094, 0.012, 0),
            p(0.094, 0.012, 0.09),
            p(-0.094, 0.012, 0.09),
            0x272D34,
        )
        if i in (-4, 0):
            continue
        for z in (1.02, 1.18):
            mesh.quad(
                at(i, 0.12, z),
                at(j, 0.12, z),
                at(j, 0.12, z + 0.12),
                at(i, 0.12, z + 0.12),
                STEEL,
                0.3,
            )
        # Netted returns stop short of the finish marshal and the working
        # sections where the crews swing their boards over the silver rail.
        if -196 <= i < 4:
            continue
        for k in (i, j) if j in (-196, PIT_OUT) else (i,):
            p = _Site(mesh, at(k, 0.49, 0)[:2], -normal[k]).p
            mesh.quad(p(-0.035, 0, 1), p(0.035, 0, 1), p(0.035, 0, 2.86), p(-0.035, 0, 2.86), WIRE)
            mesh.quad(
                p(-0.035, 0, 2.86),
                p(0.035, 0, 2.86),
                p(0.035, 0.34, 3.2),
                p(-0.035, 0.34, 3.2),
                WIRE,
            )
        for z in (1.57, 1.88, 2.19, 2.50, 2.86, 3.2):
            y = 0.15 if z > 3 else 0.49
            mesh.quad(at(i, y, z), at(j, y, z), at(j, y, z + 0.019), at(i, y, z + 0.019), WIRE)
    for i in (PIT_IN, PIT_OUT):
        for j in range(5):
            z = j * 0.2
            mesh.quad(
                at(i, 0, z),
                at(i, 0.8, z),
                at(i, 0.8, z + 0.2),
                at(i, 0, z + 0.2),
                GOLD if j % 2 else 0x20283A,
            )


def _lamp(site):
    """Galvanised street light with a swept arm over the kerb."""
    box = site.box
    box(0, 0, 0, 0.18, 0.18, 8.8, 0x697276, 0.22)
    box(0, 0, 0, 0.31, 0.31, 0.81, WIRE)
    p = site.p
    for i in range(5):
        y, u = i * 0.48, (i + 1) * 0.48
        z, h = 9.18 - 0.46 * (1 - y / 2.4) ** 2, 9.18 - 0.46 * (1 - u / 2.4) ** 2
        site.mesh.quad(p(0, y, z), p(0, u, h), p(0, u, h + 0.105), p(0, y, z + 0.105), WIRE)
        site.mesh.quad(p(-0.05, y, z), p(0.05, y, z), p(0.05, u, h), p(-0.05, u, h), WIRE)
    box(0, 2.62, 9.07, 0.52, 1, 0.22, 0x7F888A)
    box(0, 2.62, 8.99, 0.47, 0.89, 0.08, WHITE)


def _tyres(site, width, colour):
    """One four-high stack with a hollow top and two dark binding straps."""
    p, mesh = site.p, site.mesh
    angles = [k * math.tau / 10 for k in range(10)]

    def ring(scale, z):
        return [p(width * 0.5 * scale * math.cos(a), 0.32 * scale * math.sin(a), z) for a in angles]

    for j in range(4):
        z = j * 0.25
        bottom, top = ring(1, z + 0.01), ring(1, z + 0.24)
        mesh.rings(bottom, top, colour)
        if j == 3:
            mesh.rings(top, ring(0.54, z + 0.24), colour)
            mesh.rings(ring(0.54, z + 0.24), ring(0.54, z + 0.04), 0x242A32)
        else:
            mesh.rings(top, ring(1, z + 0.26), 0x43464B)
    for z in (0.19, 0.71):
        a = width / 2
        mesh.quad(
            p(-a, 0.323, z),
            p(a, 0.323, z),
            p(a, 0.323, z + 0.033),
            p(-a, 0.323, z + 0.033),
            0x504948,
        )


def _braking_board(site, metres, side, clearance, chicane):
    """Paired, projecting plates at Senna and single boards over the street fences."""
    mesh = site.mesh
    start = len(mesh.faces)
    # Leave room for the rising sightline over the top wire to the far edge.
    base, width, height = (2.23, 1.92, 0.93) if chicane else (3.68, 2.50, 1.29)
    # Slide the plate inwards on wide verges. Allow half a road cell's diagonal.
    centre = -side * min(1.32 if chicane else 0.95, clearance - width / 2 - 0.36)
    site.box(0, -0.25, 0, 0.16, 0.16, base + height - 0.14, WIRE, 0.2)
    # Projecting brackets join the far edge of the plate to the fence post.
    for z in (base + 0.16, base + height - 0.24):
        site.box(centre / 2, -0.135, z, abs(centre) + 0.22, 0.13, 0.08, STEEL)
    site.box(centre, 0, base, width, 0.14, height, 0x101923)
    if chicane:
        panel(site, EDS_PLATE, width, base, base + height, -0.345, centre=centre)
    panel(
        site,
        BRAKING_BOARDS[metres],
        width - 0.14,
        base + 0.07,
        base + height - 0.07,
        0.09,
        centre=centre,
    )
    mesh.foundation(start, site.ox, site.oy)


def _cranes(site, wall, television=None):
    """Fixed gaps behind the catch fencing, measured from the original grid."""

    def mount(at, draw, *args):
        first = len(at.mesh.faces)
        draw(at, *args)
        at.mesh.foundation(first, at.ox, at.oy)

    for i, (side, setback, slew, reach, height) in MOUNTS.items():
        at = site(i, side * (wall(i, side) + setback))
        mount(at, recovery_crane, slew, reach, height, television is not None)

    # Jibs stay fixed. Each suspended head has its own pan and tilt axes.
    for index, (i, side, setback, yaw) in enumerate(
        (
            (643, -1, 13, 0.26),  # Wakefield Road
            (1432, -1, 14, 0.10),  # Stag Hotel
            (2955, 1, 11, 0.32),  # Return to Victoria Park
        )
    ):
        at = site(i, side * (wall(i, side) + setback), yaw)
        mount(at, camera_crane)
        if television is not None:
            television.install(at, i, index)


def build(track, mesh, rng, *, television=None, terrain=None):
    road, normal, gaps = cross_sections(track)
    half = half_widths()
    grounds = _Grounds(track, mesh)
    parody = track.adelaide_parody

    def wall(i, side):
        return half[i] + gaps[int(side > 0)][i]

    place = grounds.place

    def site(i, lateral=0, yaw=0):
        n = normal[i]
        front = -n if lateral >= 0 else n
        if yaw:
            front = front * math.cos(yaw) + np.array((-n[1], n[0])) * math.sin(yaw)
        return _Site(mesh, road[i] + lateral * n, front)

    for side, gap in zip((-1, 1), gaps, strict=True):
        _barriers(mesh, road, normal, side, half + gap, parody=parody)
        _kerbs(mesh, road, normal, side, gap, half)
        _gutters(mesh, road, normal, side, half)
    _pit_divider(mesh, road, normal)

    for i in BRIDGES:
        first = len(mesh.faces)
        _bridge(site(i, 0, math.pi / 2), i, parody=parody)
        mesh.foundation(first, *road[i])
        for side in (-1, 1):
            d = 20 if i == 32 and side > 0 else 11.7
            grounds.reserved.append((*(road[i] + side * normal[i] * d), 3))
    # Temporary pits and SuperGold opposite, the East End and Kent Town.
    for team, i in enumerate(range(-184, 18, 32)):
        # A measured row can abut the pit pavement. The general scattering
        # helper would reject the garages on its very broad camera clearance.
        bay = site(i, 24.25)
        first = len(mesh.faces)
        garage(bay, rng, i == 8, pavilion=team)
        mesh.foundation(first, bay.ox, bay.oy)
        grounds.reserved.append((bay.ox, bay.oy, 16))
        rear = _Site(mesh, road[i] + normal[i] * 40, normal[i])
        first = len(mesh.faces)
        paddock(rear, team)
        mesh.foundation(first, rear.ox, rear.oy)
        grounds.reserved.append((rear.ox, rear.oy, 16))
    site(-233, wall(-233, 1) + 1.9, 1.32).sign("PITS", BLUE, 3.45, 3.5, 1.08)
    place(site(1413, -31), 28, 12, 13, stag_hotel, rng)
    place(site(1376, -28), 28, 12, 10, market, rng)
    streetscape(grounds, road, normal)
    build_grandstands(grounds, terrain)
    brabham_frontages(grounds, road, normal)

    # Count back from turn-in. At the end of the pit straight the boards
    # appear on both sides, with the EDS backs visible from the chicane.
    for entry, side in (
        (185, -1),
        (185, 1),
        (638, -1),
        (795, 1),
        (944, -1),
        (1424, -1),
        (1764, -1),
        (2688, -1),
        (2944, 1),
        (3426, -1),
    ):
        for d in (150, 100, 50) if entry in (638, 2688) else (100, 50):
            i = entry - d
            chicane = entry == 185
            dist = wall(i, side) + (0.40 if chicane else 1.0)
            board = site(i, side * dist, math.pi / 2 if chicane else 1.38)
            # The right edge includes the pit exit apron approaching Senna.
            edge = track.timing_widths[i, int(side > 0)]
            _braking_board(board, d, side, dist - edge, chicane)
            grounds.reserved.append((board.ox, board.oy, 1.7))
    for i, label in (
        (377, "WAKEFIELD RD"),
        (678, "EAST TCE"),
        (1121, "BARTELS RD"),
        (1460, "RUNDLE RD"),
        (1900, "DEQUETTEVILLE TCE"),
        (2750, "WAKEFIELD RD"),
    ):
        board = site(i, -10.6, 1.22)
        board.sign(label, 0x175345, 5.5, 3.45, 0.83)
    # Keep the East Terrace camera clear and the Pirie pole on the footpath,
    # beyond the striped trestles on the closed approach.
    lamp_stations = {982: 1000, 1111: 1116}
    for i in range(380, 2950, 43):
        side = -1 if i % 2 else 1
        station = lamp_stations.get(i, i)
        place(site(station, side * 14.3), 0.6, 2.8, 4, _lamp)
    event_furniture(grounds, site, wall, television)
    build_concourses(grounds)
    park_trees = victoria_park(grounds, road, normal)
    build_paddock(grounds, road, normal)
    build_villages(grounds)
    build_surrounds(grounds)
    _cranes(site, wall, television)
    add_grass(grounds, park_trees)
    if parody:
        adelaide_parody.billboards(site, wall)
    return park_trees
