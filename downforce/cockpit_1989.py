"""Shared DF-89 telemetry, LCD artwork and software cockpit."""

from dataclasses import dataclass
from functools import lru_cache
from math import copysign, degrees, hypot, radians, tanh

import numpy as np
import pygame as pg

from .car_1989_mesh import livery
from .cockpit import _GLASS, _bolt, _colour, _mirrors, _smooth
from .draw import H, W, text
from .driver_1989_mesh import SIGMA_NUMBER, STEERING_RATIO
from .engine_specs import DF89, SHIFT_FRACTION_1989, is_1989, rpm_for
from .gear_lever import lever_pose
from .steering_1989 import RIM_RADIUS, WHEELS, rim_frame

NAVY = (18, 40, 81)
GOLD = (255, 190, 25)
WHITE = (229, 229, 216)
BLACK = (9, 11, 16)
INK = (25, 35, 27)
RED = (255, 54, 28)
LAMPS = ((72, "OIL", RED), (137, "SHIFT", GOLD), (220, "TEMP", RED))
V = pg.Vector2
SIGMA_SUIT = ((47, 44, 58), (72, 194, 207))


@dataclass(frozen=True, slots=True)
class Readout:
    """Only these instrument values cross the graphics process boundary."""

    code: str
    redline: int
    speed: int
    rpm: int
    gear: int
    bars: int
    lamps: tuple[bool, bool, bool]
    chassis: str = ""


def readout(car, rpm=None, leaking=False, hot=None):
    spec = car.engine_spec if is_1989(car.engine_spec) else DF89
    if rpm is None:
        rpm = rpm_for(spec, car.rpm)
    if hot is None:
        hot = car.estimated_coolant is not None and car.estimated_coolant >= 103
    oil = car.lube
    oil_lamp = leaking or rpm < spec.idle * 0.5 or bool(oil and (oil.warning or oil.pressure < oil.required))
    lamps = (oil_lamp, rpm >= spec.redline * SHIFT_FRACTION_1989, hot)
    bars = min(33, 1 + int(32 * rpm / spec.redline)) if rpm > 0 else 0
    return Readout(spec.code, spec.redline, round(hypot(car.vx, car.vy) * 3.6),
                   round(rpm), car.gear, bars, lamps, chassis=getattr(car, "chassis", ""))


def colours_for(car, number, paint):
    return livery(number) if getattr(car.wing, "year", None) == 1989 else (_colour(paint), WHITE)


@lru_cache(maxsize=13)
def _pod(base, trim):
    """Low, rectangular mirror housings on straight black stalks."""
    unit = pg.Surface((366, 227), pg.SRCALPHA)
    for offset, width, colour in [
        (0, 20, BLACK),
        (-3, 13, (43, 48, 54)),
        (-8, 2, (93, 101, 109)),
    ]:
        pg.draw.line(unit, colour, (173, 82 + offset), (356, 218 + offset), width)
    for offset, grow, colour in [
        (2, 28, BLACK),
        (0, 26, base),
        (-4, 17, trim),
        (0, 15, (77, 85, 93)),
        (0, 11, BLACK),
    ]:
        box = pg.Rect(15, 15 + offset, *_GLASS).inflate(grow, grow)
        pg.draw.rect(unit, colour, box, border_radius=10 + grow // 3)
    _bolt(unit, (204, 104), 4)
    mask = pg.Surface(_GLASS, pg.SRCALPHA)
    pg.draw.rect(mask, "white", mask.get_rect(), border_radius=9)
    gloss = pg.Surface(_GLASS, pg.SRCALPHA)
    pg.draw.rect(gloss, (104, 150, 184, 32), gloss.get_rect(), border_radius=9)
    pg.draw.line(gloss, (234, 246, 255, 100), (10, 1), (197, 1), 2)
    unit = _smooth(unit)
    return unit, pg.transform.flip(unit, True, False), mask, gloss


def _switch(s, x, y, caption, colour):
    text(s, caption, x, y + 31, 15, "code", WHITE, "center", spacing=1)
    for r, c in ((20, BLACK), (17, (157, 161, 169)), (15, (57, 67, 80)), (13, BLACK), (11, colour)):
        pg.draw.circle(s, c, (x, y), r)
    pg.draw.arc(s, WHITE, (x - 9, y - 9, 18, 18), 0.9, 2.6, 2)
    pg.draw.line(s, BLACK, (x - 2, y - 5), (x + 2, y + 4), 3)


@lru_cache(maxsize=3)
def _scuttle(base, trim):
    s = pg.Surface((W, H), pg.SRCALPHA)
    arch = [(x, 518 + round(154 * (abs(x - 640) / 600) ** 1.8)) for x in range(0, W + 1, 4)]
    for down, colour in [
        (0, BLACK),
        (3, tuple(c + (255 - c) // 4 for c in base)),
        (6, base),
        (17, trim),
        (23, tuple(c // 2 for c in trim)),
        (25, BLACK),
        (35, (67, 77, 91)),
        (37, (31, 36, 45)),
    ]:
        pg.draw.polygon(s, colour, [(x, y + down) for x, y in arch] + [(W, H), (0, H)])

    # Alternate light and dark bundles of the diagonal weave on the tub only.
    pixels = pg.surfarray.pixels3d(s)
    x, y = np.ogrid[:W, 548:H]
    weave = ((x // 3 + y // 3) % 4 < 2) * 7 - (y - 545) // 13
    weave += ((x + y) % 3 - 1) * 2
    field = pixels[:, 548:]
    field[:] = field + np.where(field[:, :, 0] == 31, weave, 0)[:, :, None]
    del field, pixels

    for side in (-1, 1):
        for dx, y in ((188, 584), (263, 610), (372, 646), (506, 692)):
            _bolt(s, (640 + side * dx, y), 5)
        for i in range(5):
            x, y = 640 + side * (423 + 15 * i), 656 + 6 * i
            pg.draw.line(s, (79, 85, 97), (x, y), (x, y + 32), 9)
            pg.draw.line(s, BLACK, (x, y), (x, y + 29), 9)
    _switch(s, 284, 674, "FIRE", (210, 47, 19))
    _switch(s, 996, 674, "MAIN", GOLD)
    _switch(s, 452, 649, "PUMP", (75, 143, 181))
    _switch(s, 828, 649, "IGN", (218, 51, 28))
    return _smooth(s)


@lru_cache(maxsize=4)
def _face(code, redline):
    s = pg.Surface((348, 184), pg.SRCALPHA)
    # Instrument binnacle, anti-glare lip and die-cast LCD mounting plate.
    for grow, offset, colour in [
        (11, 6, BLACK),
        (8, 0, (100, 107, 110)),
        (5, 1, (38, 43, 53)),
        (0, 2, (16, 19, 23)),
    ]:
        rect = pg.Rect(9, 8 + offset, 330, 164).inflate(grow, grow)
        pg.draw.rect(s, colour, rect, border_radius=15)
    for x in (21, 327):
        for y in (40, 160):
            _bolt(s, (x, y), 5)
    for x, label, _ in LAMPS:
        text(s, label, x + 15, 24, 15, "code", WHITE, spacing=1)
    text(s, f"DF 89  /  {code}", 174, 160, 15, "code", WHITE, "center", spacing=2)
    for x in (49, 250):
        pg.draw.line(s, GOLD, (x, 160), (x + 49, 160), 3)
    s = _smooth(s)
    pg.draw.rect(s, BLACK, (26, 37, 296, 112), border_radius=6)
    for y in range(104):
        shade = min(14, y // 3) - y // 8
        pg.draw.line(s, (173 + shade, 189 + shade, 127 + shade), (31, 41 + y), (316, 41 + y))
    # End the scale at the actual limit, including fractional thousands.
    for tick in (*range(0, redline - 1600, 2000), redline):
        x = 46 + round(256 * tick / redline)
        text(s, f"{tick / 1000:g}", x, 49, 13, "code", INK, "center")
    for x in (123, 254):
        pg.draw.line(s, INK, (x, 82), (x, 137), 2)
    for caption, x in (("KM/H", 78), ("RPM", 189), ("GEAR", 286)):
        text(s, caption, x, 130, 14, "code", INK, "center", spacing=1)
    return s


@lru_cache(maxsize=14)
def _wheel(chassis=""):
    if chassis:
        # Orthographic projection of the same assembly, cached once per
        # constructor. The software cockpit then just rotates this sprite.
        from .cockpit_wheel import wheel_mesh

        triangles = wheel_mesh(chassis).reshape(-1, 3, 10)
        centre = triangles.mean(axis=1)
        light = np.abs(centre[:, 3:6] @ (-0.55, -0.3, 0.78))
        colours = np.clip(centre[:, 6:9] * (186 + 96 * light[:, None]), 0, 255).astype("u1")
        points = 640 + triangles[:, :, 1:3] * (560 / RIM_RADIUS, -560 / RIM_RADIUS)
        image = pg.Surface((1280, 1280), pg.SRCALPHA)
        for i in np.argsort(-centre[:, 0]):
            pg.draw.polygon(image, colours[i].tolist(), points[i].tolist())
        return pg.transform.smoothscale(image, (640, 640))
    s = pg.Surface((640, 640), pg.SRCALPHA)
    p = V(320, 320)
    for angle in (6, 90, 174):
        axis = V(1, 0).rotate(angle)
        across = axis.rotate(90)
        for width, colour in ((35, BLACK), (32, (74, 80, 85)), (30, (29, 32, 37))):
            points = [
                p + axis * d + across * w
                for d, w in (
                    (0, width),
                    (156, width - 11),
                    (282, width + 21),
                    (282, -width - 21),
                    (156, 11 - width),
                    (0, -width),
                )
            ]
            pg.draw.polygon(s, colour, points)
        for at in (102, 142):
            center = p + axis * at
            pg.draw.circle(s, (98, 101, 107), center, 12)
            pg.draw.circle(s, (0, 0, 0, 0), center, 10)
        if angle != 90:
            center = p + axis * 220 - across * (20 if angle == 6 else -20)
            pg.draw.circle(s, BLACK, center, 19)
            pg.draw.circle(s, GOLD if angle == 6 else (203, 55, 28), center, 14)
    for radius, width, colour in [
        (301, 43, BLACK),
        (298, 36, (32, 34, 40)),
        (295, 27, (40, 43, 49)),
        (291, 13, (49, 53, 59)),
        (288, 4, (59, 64, 70)),
    ]:
        pg.draw.circle(s, colour, p, radius, width)
    for i in range(170):
        ray = V(1, 0).rotate(i * 360 / 170)
        pg.draw.line(s, (111, 110, 106), p + ray * 264, p + ray.rotate(1.3) * 264, 2)
    for x, w, c in ((309, 22, BLACK), (312, 16, GOLD), (312, 3, (255, 219, 96))):
        pg.draw.rect(s, c, (x, 21, w, 39))
    for r, c in ((65, BLACK), (62, (83, 89, 94)), (59, (37, 40, 46)), (41, BLACK), (38, NAVY)):
        pg.draw.circle(s, c, p, r)
    for i in range(6):
        _bolt(s, p + V(0, -50).rotate(60 * i), 6)
    text(s, "DF", 320, 317, 41, "title", GOLD, "center")
    return _smooth(s)


@lru_cache(maxsize=4)
def _gloves(base, trim):
    """Back of the right glove, in pixels relative to its contact on the rim."""
    s = pg.Surface((352, 560), pg.SRCALPHA)

    def panel(colour, points, width=0, *, rounded=False, origin=(0, 0)):
        dx, dy = origin
        pts = [(160 + 2 * (dx + x), 180 + 2 * (dy + y)) for x, y in points]
        if rounded:
            # Cut the corners of the sewn panels, leaving the stripes sharp.
            for _ in range(2):
                pts = [
                    ((3 * x + u) / 4, (3 * y + v) / 4)
                    for i, (x, y) in enumerate(pts)
                    for u, v in (pts[i - 1], pts[(i + 1) % len(pts)])
                ]
        if width:
            pg.draw.lines(s, colour, False, pts, 2 * width)
        else:
            pg.draw.polygon(s, colour, pts)

    edge, suede, pad = (18, 17, 26), (43, 42, 56), (65, 65, 80)
    seam = (116, 118, 132)
    # Cuff and sleeve run off the bottom of the driver's field of view.
    # fmt: off
    panel(edge, [(-10, 44), (65, 25), (86, 71), (87, 97), (95, 126),
                 (83, 133), (93, 190), (-43, 190), (-31, 133), (-36, 124), (-24, 79)])
    panel(base, [(-25, 124), (76, 109), (88, 190), (-38, 190)])
    panel(trim, [(57, 126), (62, 125), (78, 190), (72, 190)])
    panel(pad, [(-28, 81), (5, 52), (65, 29), (91, 121), (53, 132), (-32, 126)])
    panel(suede, [(-11, 71), (56, 44), (76, 124), (38, 130), (-30, 125)])
    panel(trim, [(-26, 89), (15, 88), (52, 79), (79, 65), (82, 78), (52, 93),
                 (15, 101), (-29, 101)])
    panel(WHITE, [(-29, 107), (15, 106), (52, 98), (83, 83)], 3)
    for i in range(-3, 11):
        y = 117 - i * i / 6
        panel(seam, [(7 * i, y), (7 * i + 3, y)], 1)
    panel(edge, [(-20, 71), (17, 74), (50, 66), (73, 55)], 4)
    # The knuckles turn away around the outside of the grip. Overlap the
    # four leather gussets from the little finger up to the index finger.
    panel(edge, [(-25, -54), (29, -64), (70, 7), (67, 51), (34, 70), (0, 69), (-32, 16)])
    for pos in ((29, 23), (36, -7), (27, -38), (7, -69)):
        panel(edge, [(-22, 8), (-9, -6), (10, -8), (35, 4), (40, 20), (32, 32), (5, 32)],
              rounded=True, origin=pos)
        panel(pad, [(-13, 7), (-6, -3), (9, -4), (31, 7), (36, 20), (29, 27), (5, 26)],
              rounded=True, origin=pos)
        panel(seam, [(-5, 1), (9, -1), (29, 8)], 2, origin=pos)
        panel(suede, [(24, 6), (20, 13), (18, 26)], 3, origin=pos)
        panel(seam, [(27, 11), (24, 17), (23, 22)], 1, origin=pos)
    panel(suede, [(-15, -53), (7, -60), (24, -50), (40, -27), (51, 15),
                  (58, 49), (21, 68), (0, 52), (-29, 15)], rounded=True)
    # Team panel edged in piping and a folded seam along the metacarpals.
    panel(pad, [(-9, -50), (12, -51), (24, -44), (40, -14), (52, 26),
                (33, 58), (5, 47), (-7, 11)], rounded=True)
    panel(base, [(-4, -46), (10, -47), (23, -40), (37, -17), (47, 24), (31, 45), (11, 32)], rounded=True)
    panel(trim, [(3, -37), (19, -28), (38, 13), (28, 23), (15, -17)])
    panel(WHITE, [(21, -39), (35, -19), (44, 6), (38, -1)])
    panel(edge, [(-3, -20), (7, 34), (26, 56)], 3)
    for i in range(8):
        panel(seam, [(i - 5, 6 * i - 15), (i - 4, 6 * i - 12)], 1)
    # Opposed thumb hooking inside the suede rim, with a curved wear patch.
    panel(edge, [(-37, 24), (-48, 7), (-54, -30), (-50, -51), (-40, -61),
                 (-25, -59), (-16, -50), (-8, -23), (1, 24), (17, 68), (-13, 71)], rounded=True)
    panel(pad, [(-34, 21), (-44, 5), (-50, -29), (-46, -48), (-38, -57),
                (-26, -55), (-20, -47), (-12, -22), (-5, 24), (10, 65), (-13, 66)], rounded=True)
    panel(suede, [(-46, -32), (-34, -39), (-19, -35), (-9, 24), (3, 59), (-13, 61), (-34, 16)], rounded=True)
    panel(seam, [(-47, -30), (-35, -35), (-22, -33)], 2)
    panel(seam, [(-46, -43), (-38, -53), (-29, -52)], 2)
    panel(edge, [(-36, -22), (-29, -24), (-19, -19)], 2)
    panel(pad, [(-39, -15), (-28, -17), (-21, -13)], 2)
    panel(pad, [(-35, -8), (-27, -10), (-18, -5)], 2)
    panel(edge, [(-35, 8), (-28, 20), (-9, 32)], 2)
    # fmt: on
    # Slightly raised leather in the middle of the hand, falling off into
    # shadow along the sides where the fingers curl around the wheel.
    pixels = pg.surfarray.pixels3d(s)
    x, y = np.ogrid[-160:192, -180:380]
    light = 1.15 - 0.48 * ((x - 26 - y * 0.1) / 137) ** 2 - y * 0.0009
    grain = np.random.default_rng(89).normal(0, 3, light.shape)
    pixels[:] = np.clip(pixels * light[:, :, None] + grain[:, :, None], 0, 255)
    del pixels
    right = pg.transform.smoothscale(s, (176, 280))
    return pg.transform.flip(right, True, False), right


def _wheel_centre(chassis):
    # Match the higher Adelaide column in the 3D driver's view.
    return 640, 761 if chassis else 790


def _hands(dst, angle, base, trim, reach=0.0, throw=0.0, *, chassis=""):
    # Follow the wheel through normal corrections and feed the rim through
    # the hands at tighter locks, keeping the wrists outside the instruments.
    turn = angle if abs(angle) < 16 else copysign(16 + 6 * tanh((abs(angle) - 16) / 6), angle)
    for side, glove in zip((-1, 1), _gloves(base, trim)):
        a = turn - side * 10
        radius, correction = RIM_RADIUS, 0.0
        if chassis:
            at = radians(angle - a + (180 if side < 0 else 0))
            radius, correction = rim_frame(WHEELS[chassis], at)
        grip = V(_wheel_centre(chassis)) + V(side * 280 * radius / RIM_RADIUS, 0).rotate(a)
        a -= degrees(correction)
        if side == 1 and reach:
            grip = grip.lerp((1100, 777 - 24 * throw), reach)
            a += (32 - a) * reach
        if grip.y > H + 80:
            continue
        # The wrist bends as the hand travels up the rim. Pivot the artwork
        # about the grip point instead of the centre of the sleeve.
        tilt = 0.52 * a
        centre = grip + V(8 * side, 50).rotate(tilt)
        hand = pg.transform.rotozoom(glove, -tilt, 1)
        dst.blit(hand, hand.get_rect(center=centre))


@lru_cache(maxsize=16)
def _digit(value):
    """Seven-segment glass with the unlit segments faintly visible."""
    s = pg.Surface((20, 36), pg.SRCALPHA)
    pattern = (
        "abcdef",
        "bc",
        "abdeg",
        "abcdg",
        "bcfg",
        "acdfg",
        "acdefg",
        "abc",
        "abcdefg",
        "abcdfg",
    )
    for segment, (x, y) in zip(
        "abcdefg", [(2, 0), (16, 2), (16, 18), (2, 32), (0, 18), (0, 2), (2, 16)]
    ):
        colour = INK if segment in pattern[value] else (162, 178, 117)
        shape = [(0, 2), (2, 0), (13, 0), (15, 2), (13, 3), (2, 3)]
        if segment in "bcef":
            shape = [(b, a) for a, b in shape]
        pg.draw.polygon(s, colour, [(x + a, y + b) for a, b in shape])
    return s


def _lamp(dst, x, y, colour, active):
    pg.draw.circle(dst, (100, 103, 104), (x, y), 10)
    pg.draw.circle(dst, BLACK, (x, y), 9)
    pg.draw.circle(dst, colour if active else tuple(c // 4 for c in colour), (x, y), 7)
    pg.draw.circle(dst, WHITE if active else (102, 91, 80), (x - 2, y - 2), 2)


def lcd(dst, data, left=0, top=0):
    """Draw just the live segments, shared with the glass in the 3D housing."""
    for i in range(33):
        colour = INK if i < data.bars else (150, 166, 106)
        pg.draw.rect(dst, colour, (left + 43 + 8 * i, top + 58, 6, 17))
    for x, label in ((44, f"{data.speed:03}"), (131, f"{data.rpm:5}")):
        for i, ch in enumerate(label):
            if ch.isdigit():
                dst.blit(_digit(int(ch)), (left + x + i * 24, top + 84))
    if data.gear > 0:
        dst.blit(_digit(data.gear), (left + 276, top + 84))
    else:
        text(dst, "N" if data.gear == 0 else "R", left + 286, top + 102, 41, "title", INK, "center")


def dashboard(dst, car, rpm, *, top=540, leaking=False, hot=None):
    """Standalone panel for external cameras and software rendering."""
    data = readout(car, rpm, leaking, hot)
    left = (dst.get_width() - 348) // 2
    if data.chassis:
        from .dashboard_1989_faces import panel_surface

        dst.blit(panel_surface(data), (left, top))
        return
    dst.blit(_face(data.code, data.redline), (left, top))
    for (x, _, colour), active in zip(LAMPS, data.lamps):
        _lamp(dst, left + x, top + 24, colour, active)
    lcd(dst, data, left, top)


def instruments_1989(dst, car, mirror, rpm, number=7, paint=0, leaking=False, hot=None):
    vintage = getattr(car.wing, "year", None) == 1989
    colours = colours_for(car, number, paint)
    rack = getattr(car, "rack", None)
    angle = rack.wheel if rack and rack.tick else degrees(car.steering) * STEERING_RATIO
    _mirrors(dst, mirror, _pod(*colours))
    dst.blit(_scuttle(*colours), (0, 518), (0, 518, W, H - 518))
    dashboard(dst, car, rpm, leaking=leaking, hot=hot)
    chassis = getattr(car, "chassis", "")
    wheel = pg.transform.rotozoom(_wheel(chassis), -angle, 1)
    dst.blit(wheel, wheel.get_rect(center=_wheel_centre(chassis)))
    if vintage:
        _, reach, throw = lever_pose(car)
        base, trim = SIGMA_SUIT if number == SIGMA_NUMBER else colours
        _hands(dst, angle, base, trim, reach, throw, chassis=chassis)
