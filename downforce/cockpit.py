"""Driver-eye projection, working rear mirrors and DF-01 cockpit instruments."""

from functools import lru_cache
from math import asin, degrees, hypot, pi

import numpy as np
import pygame as pg

from .car_mesh import _PAINT
from .draw import H, W, text
from .driver_head import head_angles
from .engine_specs import is_1989
from .scene3d import Projection, rotation, transforms


class Cockpit(Projection):
    """Perspective from the driver's seat. The body frame includes grade, bank and dive."""

    mode = 3

    def __init__(self, cam, poses, focus, size, terrain=None, rear=False):
        self.rear = rear
        self.size = size
        w, h = size
        car = next(p for p in poses if p.number == focus + 7)
        if rear:
            self.driver = car
        # The driver's car is excluded from the rear render, even in a solo run.
        self.elapsed = car.elapsed
        self.pedals = car.pedals
        self.brake_reach = car.brake_reach
        self.speed = abs(car.speed)
        self.origin = car.x, car.y
        self.altitude = car.z
        self._terrain = terrain
        self._heights = {(p.x, p.y): p.z for p in poses}
        chassis = next(transforms(car))
        axes = chassis[:3, :3].astype(float)
        source = chassis[:3, 3] + axes @ (0.1, 0, 0.84)
        self.angle = -pi / 2 - car.heading
        if rear:
            # The mirror stays fixed to the chassis.
            axes[:, :2] *= -1
            self.angle += pi
        else:
            # Stabilise the driver's view relative to the exterior helmet.
            # Keep the steering wheel and dash readable over the kerbs.
            head = head_angles(car)
            source += axes @ (0.10 * head.pitch, -0.08 * head.roll, 0.32 * head.heave)
            yaw = 0.068 * head.yaw
            axes = axes @ rotation(z=yaw, y=0.055 * head.pitch, x=0.045 * head.roll)[:3, :3]
            self.angle -= yaw
            cam.angle = self.angle
        ahead, right, up = axes.T
        self.eye = tuple(-ahead)
        self.tilt = pi / 2 + asin(ahead[2])
        self.ppm = f = w * (0.39 if rear else 0.495)
        self.middle = pg.Vector2(w / 2, h * (0.40 if rear else 0.338))
        offset = ahead[2] / up[2]
        self.sky_heading = (-self.angle, (self.middle.y + f * offset) / h, 0.0)
        # Cut away the helmet, steering wheel and outside of the mirror pods.
        # The car's nose, moving tyres and wishbones remain actual world geometry.
        near = 0.1 if rear else 0.46
        view = np.eye(4)
        view[:3, :3] = (right, -up, ahead)
        view[:3, 3] = -view[:3, :3] @ source
        self.matrix = (
            np.array(
                [
                    [2 * f / w, 0, 0, 0],
                    [0, 2 * f / h, 2 * self.middle.y / h - 1, 0],
                    [0, 0, 1, -2 * near],
                    [0, 0, 1, 0],
                ]
            )
            @ view
        )
        self.panel = None if rear else getattr(cam, "panel_1989", None)
        self.pedal_camera = getattr(cam, "pedal_camera", 0) if self.panel is not None else 0
        if self.panel is not None:
            from .cockpit_1989 import SIGMA_SUIT
            from .driver_1989_mesh import SIGMA_NUMBER

            self.sigma_suit = car.vintage and car.number == SIGMA_NUMBER
            self.visor = None if self.sigma_suit and not car.sigma_helmet else car.visor
            self.tearoff = car.tearoff
            self.gesture = None if car.vacant else car.gesture
            self.number = car.number
            self.suit = SIGMA_SUIT if self.sigma_suit else self.panel[1]
            # Keep the world's near plane cutting away the exterior driver.
            # The close-up uses the same moving eye in chassis coordinates.
            self.cabin = self.matrix @ chassis
            # Preserve instrument size and bottom margin on the shorter pit-wall view.
            self.cabin[1] += 2 * (1 - self.middle.y / h) * (1 - H * w / (W * h)) * self.cabin[3]
            self.cabin[2] = self.cabin[3]
            self.cabin[2, 3] -= 2 * 0.12
            self.chassis_axes = chassis[:3, :3].copy()
            self.chassis_model = chassis
            self.column = rotation(y=0.25)
            # Raise the Adelaide column enough to show the spoke controls
            # below the instruments while keeping the paddles outboard.
            height = 0.614 if self.panel[0].chassis else 0.601
            self.column[:3, 3] = (0.385, 0, height)
            self.steering = car.steering
            self.rim_degrees = getattr(car, "rim_degrees", None)
            self.manual_lever = car.manual_lever
            self.shift_reach = car.shift_reach
            self.shift_throw = car.shift_throw
            self.paddles = car.paddles
            self.paddle_pull = car.paddle_pull
            self.paddle_reach = car.paddle_reach


def panel_1989(car, paint, *, rpm=None, number=7, leaking=False, hot=None):
    """Sample only the selected driver's instruments before submitting the frame."""
    if is_1989(car.engine_spec) or getattr(car.wing, "year", None) == 1989:
        from .cockpit_1989 import colours_for, readout

        return readout(car, rpm, leaking, hot), colours_for(car, number, paint)
    return None


def instruments(dst, car, mirror, paint, *, rpm=None, v10=False, number=7, leaking=False, hot=None, view=None):
    """Draw the fitted cockpit onto the complete forward render."""
    if isinstance(view, Cockpit) and view.panel is not None:
        # The 3D pass includes the driver's hands, wheel and mirrors.
        return
    # The pit wall has a wider aspect ratio than the driving screen. Draw
    # the instruments at their native scale, keeping the dials circular.
    layer = dst if dst.get_size() == (W, H) else pg.Surface((W, H), pg.SRCALPHA)
    if is_1989(car.engine_spec) or getattr(car.wing, "year", None) == 1989:
        from .cockpit_1989 import instruments_1989

        instruments_1989(layer, car, mirror, rpm, number, paint, leaking, hot)
    else:
        _mirrors(layer, mirror, _pod(paint))
        _panel(layer, car, paint, car.rpm if rpm is None else rpm, v10)
        _steer(layer, car.rack.wheel if getattr(car, "rack", None) and car.rack.tick else degrees(car.steering) * 5.5)
    if layer is not dst:
        w, h = dst.get_size()
        height = round(H * w / W)
        dst.blit(pg.transform.smoothscale(layer, (w, height)), (0, h - height))


# Mirrors are positioned outside the front tyres so a car drawing level can
# be seen at the edge of the road. Both pods see a slice behind the centreline.
_GLASS = (209, 83)
_INK = (12, 19, 22)
_STEEL = (96, 111, 117)
_BRIGHT = (236, 235, 214)
_IVORY = (234, 226, 195)
_RED = (242, 70, 38)
_GOLD = (244, 177, 50)
_V = pg.Vector2


def _colour(paint, strength=1):
    return tuple(min(255, round(((_PAINT[paint] >> b) & 255) * strength)) for b in (16, 8, 0))


def _smooth(s):
    # Only the cached artwork goes through this pass.
    return pg.transform.smoothscale(pg.transform.scale2x(s), s.get_size())


def _bolt(s, xy, size=6):
    p = _V(xy)
    for v, radius, col in [
        ((0, 2), size + 1, _INK),
        ((0, 0), size, _STEEL),
        ((0, -1), size - 1, _BRIGHT),
        ((1, 1), size - 2, (108, 116, 111)),
    ]:
        pg.draw.circle(s, col, p + v, radius)
    pg.draw.line(s, _INK, p + (-size + 2, 2), p + (size - 2, -2), 2)


@lru_cache(maxsize=4)
def _pod(paint):
    """Reusable chrome mirror shells, stalks and a bevel mask for the glass."""
    unit = pg.Surface((366, 227), pg.SRCALPHA)
    for thickness, offset, colour in [
        (16, 1, _INK),
        (13, 0, _STEEL),
        (11, 1, (62, 73, 74)),
        (4, -4, (187, 205, 207)),
        (1, -6, _BRIGHT),
    ]:
        pg.draw.lines(
            unit,
            colour,
            False,
            [(155, 84 + offset), (280, 150 + offset), (351, 215 + offset)],
            thickness,
        )
    for shift, grow, colour in [
        (2, 28, _INK),
        (0, 26, _colour(paint)),
        (0, 21, _INK),
        (0, 19, _STEEL),
        (-1, 16, (194, 201, 193)),
        (-2, 13, _BRIGHT),
        (0, 10, (90, 104, 108)),
        (0, 7, _INK),
    ]:
        box = pg.Rect(15, 15 + shift, *_GLASS).inflate(grow, grow)
        pg.draw.ellipse(unit, colour, box)
    _bolt(unit, (182, 104))
    mask = pg.Surface(_GLASS, pg.SRCALPHA)
    pg.draw.ellipse(mask, (255, 255, 255, 255), mask.get_rect())
    gloss = pg.Surface(_GLASS, pg.SRCALPHA)
    pg.draw.ellipse(gloss, (109, 161, 178, 36), mask.get_rect())
    pg.draw.arc(gloss, (252, 249, 231, 94), mask.get_rect().inflate(-5, -6), 0.46, 2.76, 2)
    unit = _smooth(unit)
    return unit, pg.transform.flip(unit, True, False), mask, gloss


def _mirrors(dst, mirror, pods):
    left, right, mask, gloss = pods
    y = 393
    dst.blit(left, (11, y))
    dst.blit(right, (W - 11 - right.get_width(), y))
    if mirror is None:
        return
    # The camera faces backwards. Reflect once so left in the pod is left
    # on the road and overlap both views directly behind the driver's seat.
    w, h = mirror.get_size()
    span = round(0.572 * w)
    for x, source in [(26, w - span), (W - 26 - _GLASS[0], 0)]:
        glass = pg.transform.smoothscale(mirror.subsurface((source, 0, span, h)), _GLASS)
        image = pg.Surface(_GLASS, pg.SRCALPHA)
        image.blit(pg.transform.flip(glass, True, False), (0, 0))
        image.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
        dst.blit(image, (x, y + 15))
        dst.blit(gloss, (x, y + 15))


# Instrument cluster coordinates in the fixed game canvas.
_TACH = (640, 619)
_SPEED = (485, 646)
_GEAR = (795, 646)


def _sweep(centre, ratio):
    # Leave a window below the shorter sweeps for the gear and speed drums.
    return 135 + 270 * ratio if centre == _TACH else 162 + 216 * ratio


def _dial(s, centre, radius, labels, divisions, red_zone=9.5):
    p = _V(centre)
    for inset, lift, colour in [
        (-4, 3, (6, 9, 12)),
        (-2, 0, (80, 90, 92)),
        (0, 0, _BRIGHT),
        (2, 1, (120, 131, 128)),
        (4, 1, _INK),
        (7, 1, (23, 34, 36)),
    ]:
        pg.draw.circle(s, colour, p + (0, lift), radius - inset)
    ticks = (len(labels) - 1) * divisions
    for i in range(ticks + 1):
        ray = _V(1, 0).rotate(_sweep(centre, i / ticks))
        danger = centre == _TACH and i >= red_zone * divisions
        col = _RED if danger else _IVORY
        outside = ray * (radius - 9)
        major = i % divisions == 0
        pg.draw.line(
            s, col, p + outside, p + outside - ray * (9 if major else 4), 2 if major or danger else 1
        )
        if major:
            text(
                s,
                labels[i // divisions],
                *(p + ray * (radius - 26)),
                16 if centre == _TACH else 13,
                "code",
                col,
                "center",
            )


@lru_cache(maxsize=4)
def _cowl(paint, v10=False):
    s = pg.Surface((W, H), pg.SRCALPHA)
    # Shape the scuttle around the dials and wrap the edge in polished trim.
    arch = [(i, 512 + round(128 * ((i - 640) / 470) ** 2)) for i in range(64, 1217, 6)]
    for step, col in [
        (0, _INK),
        (3, _colour(paint, 0.62)),
        (7, _colour(paint, 1.3)),
        (11, _colour(paint)),
        (26, _colour(paint, 0.7)),
        (29, _STEEL),
        (31, _BRIGHT),
        (33, (84, 97, 95)),
        (37, _INK),
        (41, (42, 50, 52)),
    ]:
        pg.draw.polygon(s, col, [(x, y + step) for x, y in arch] + [(1279, 806), (0, 806)])
    for side in (-1, 1):
        for dx, dy in [(242, 578), (325, 607), (389, 639), (441, 666), (497, 696)]:
            _bolt(s, (640 + side * dx, dy), 5)
        for dx in (216, 324, 370):
            _bolt(s, (640 + side * dx, 677), 5)
    for x in (550, 730):
        _bolt(s, (x, 577))
    s = _smooth(s)
    if v10:
        _dial(s, _TACH, 73, list(range(0, 17, 2)), 8, red_zone=7.25)
    else:
        _dial(s, _TACH, 73, list(range(12)), 4)
    _dial(s, _SPEED, 56, list(range(0, 301, 100)), 10)
    _dial(s, _GEAR, 56, ["R", "N", 1, 2, 3, 4, 5], 2)
    for x, y, caption in [
        (640, 640, "RPM"),
        (640, 657, "×1000"),
        (485, 680, "KM/H"),
        (795, 680, "GEAR"),
    ]:
        text(s, caption, x, y, 13, "code", _IVORY, "center", spacing=1)
    # Polished toggle switches either side of the cluster.
    for x in (368, 404, 876, 912):
        pg.draw.circle(s, _INK, (x, 656), 11)
        pg.draw.circle(s, _BRIGHT, (x, 656), 9)
        pg.draw.circle(s, _STEEL, (x, 656), 7)
        pg.draw.line(s, _INK, (x, 655), (x + 3, 641), 8)
        pg.draw.line(s, _BRIGHT, (x, 655), (x + 3, 641), 5)
        pg.draw.circle(s, _STEEL, (x + 3, 640), 5)
        pg.draw.circle(s, _BRIGHT, (x + 3, 639), 3)
    for side in (-1, 1):
        for j in range(6):
            p = (640 + side * (404 + 15 * j), 665 + 7 * j)
            pg.draw.line(s, _STEEL, p, (p[0], p[1] + 23), 8)
            pg.draw.line(s, _INK, p, (p[0], p[1] + 21), 8)
    return s


def _needle(dst, xy, ratio, r):
    p = _V(xy)
    axis = _V(1, 0).rotate(_sweep(xy, max(0, min(1, ratio))))
    width = axis.rotate(90) * 2.5
    pg.draw.polygon(dst, _RED, [p + axis * r, p + width - axis * 10, p - width - axis * 10])
    pg.draw.circle(dst, _INK, p, 8)
    pg.draw.circle(dst, _BRIGHT, p, 6)
    pg.draw.circle(dst, _STEEL, p, 4)


def _panel(dst, car, paint, rpm, v10=False):
    dst.blit(_cowl(paint, v10), (0, 512), (0, 512, W, H - 512))
    _needle(dst, _TACH, rpm / (16000 if v10 else 11000), 64)
    speed = round(hypot(car.vx, car.vy) * 3.6)
    _needle(dst, _SPEED, speed / 300, 48)
    _needle(dst, _GEAR, (car.gear + 1) / 6, 48)
    for x, label in ((485, f"{speed:03}"), (795, {-1: "R", 0: "N"}.get(car.gear, car.gear))):
        pg.draw.rect(dst, _INK, (x - 18, 655, 36, 18))
        text(dst, label, x, 664, 18, "code", _BRIGHT, "center", spacing=1)
    for x in (575, 705):
        pg.draw.circle(dst, _INK, (x, 572), 8)
        pg.draw.circle(dst, _RED if rpm > (14500 if v10 else 9700) else (100, 42, 28), (x, 572), 6)


@lru_cache(maxsize=1)
def _wheel():
    centre = _V(320, 320)
    s = pg.Surface((640, 640), pg.SRCALPHA)
    for angle in (-4, 90, 184):
        d = _V(1, 0).rotate(angle)
        side = d.rotate(90)
        for width, col in [(17, _INK), (15, _BRIGHT), (13, (148, 159, 158))]:
            pg.draw.polygon(
                s,
                col,
                [
                    centre + side * width * 1.5,
                    centre + d * 265 + side * width,
                    centre + d * 265 - side * width,
                    centre - side * width * 1.5,
                ],
            )
        for i in range(6):
            q = centre + d * (76 + i * 30)
            pg.draw.circle(s, _BRIGHT, q, 11 - i)
            pg.draw.circle(s, _INK, q + _V(0, -1), 10 - i)
            pg.draw.circle(s, (0, 0, 0, 0), q + _V(0, -1), 8 - i)
    # Rounded, sewn leather with a narrow yellow centre band.
    for radius, thickness, col in [
        (286, 34, _INK),
        (283, 28, (71, 32, 18)),
        (280, 22, (103, 44, 23)),
        (278, 16, (131, 63, 33)),
        (276, 7, (162, 84, 45)),
        (274, 3, (179, 98, 54)),
    ]:
        pg.draw.circle(s, col, centre, radius, thickness)
    for k in range(128):
        v = _V(1, 0).rotate(360 * k / 128)
        pg.draw.line(s, (195, 133, 75), centre + v * 257, centre + v.rotate(1.2) * 257, 2)
    for x, col in ((-7, _INK), (-5, _GOLD), (5, _GOLD), (7, _INK)):
        pg.draw.line(s, col, (320 + x, 36), (320 + x, 65), 2)
    pg.draw.rect(s, _GOLD, (316, 35, 9, 31))
    for r, col in [
        (62, _INK),
        (59, _STEEL),
        (55, (201, 202, 186)),
        (39, _INK),
        (36, _GOLD),
        (32, (10, 85, 78)),
    ]:
        pg.draw.circle(s, col, centre, r)
    for i in range(8):
        _bolt(s, centre + _V(0, -48).rotate(i * 45), 5)
    text(s, "DF", 320, 319, 34, "title", _BRIGHT, "center")
    return _smooth(s)


@lru_cache(maxsize=2)
def _turned(wheel_degrees):
    return pg.transform.rotozoom(_wheel(), -wheel_degrees, 1)


def _steer(dst, wheel_degrees):
    wheel = _turned(wheel_degrees)
    dst.blit(wheel, wheel.get_rect(center=(640, 766)))
