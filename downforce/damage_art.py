"""Camera-space details of mechanical trouble and persistent track hazards.

Every moving effect samples the race clock. The field renderer can jump to
another car or pause without resampling the visible smoke, sparks or debris.
"""

from functools import lru_cache
from math import cos, sin, tau
from random import Random

import numpy as np
import pygame as pg

from .incidents import COOLANT

V = pg.Vector2
RUBBER = (21, 24, 23)
STEEL = (175, 176, 156)
NICKEL = (237, 224, 191)


@lru_cache(maxsize=24)
def _slick(seed, coolant=False):
    """Ragged slick with lighter edges and broken beads."""
    rng = Random(seed)
    dim = 144
    film = pg.Surface((dim, dim), pg.SRCALPHA)
    centre = V(dim / 2, dim / 2)
    rim = []
    for j in range(54):
        a = j * tau / 54
        r = 52 + 5 * sin(4 * a + seed) + 6 * cos(7 * a) + rng.uniform(-3, 3)
        rim.append(V(cos(a), 0.75 * sin(a)) * r)
    oil = (
        (1.05, (39, 30, 24, 112)),
        (1.00, (95, 75, 58, 215)),
        (0.97, (23, 27, 30, 215)),
        (0.82, (29, 33, 40, 217)),
        (0.76, (25, 28, 32, 212)),
    )
    water = (
        (1.05, (57, 76, 74, 112)),
        (1.00, (107, 156, 146, 180)),
        (0.97, (64, 113, 106, 172)),
        (0.82, (82, 126, 118, 178)),
        (0.76, (85, 127, 117, 172)),
    )
    for scale, ink in water if coolant else oil:
        pg.draw.polygon(film, ink, [centre + v * scale for v in rim])
    for i, shade in enumerate(((88, 121, 129), (99, 77, 117), (155, 110, 79))):
        for left, right in ((7, 15), (22, 27), (31, 40), (44, 50)):
            path = [centre + r * (0.88 - 0.07 * i) for r in rim[left:right]]
            pg.draw.lines(film, (*shade, 182), False, path, 3)
    for j in range(22):
        p = centre + rng.choice(rim) * rng.uniform(1.12, 1.48)
        pg.draw.circle(film, (31, 26, 23, 199), p, rng.randint(1, 4))
    return film


def _shards(dst, centre, axis, across, seed):
    """A broken link and thin scattered chips of paint and alloy."""
    rng = Random(seed)
    size = axis.length()
    for j in range(9):
        a = rng.random() * tau
        length = rng.uniform(0.28, 0.91) if j else 0
        start = centre + (axis * cos(a) + across * sin(a)) * length
        end = start + axis.rotate_rad(a) * max(2 / size, 0.48 if j == 0 else 0.21)
        wide = max(1, round(size * 0.09))
        pg.draw.line(dst, RUBBER, start + (1, 1), end + (1, 1), wide + 2)
        pg.draw.line(dst, (STEEL, NICKEL, (179, 72, 32))[j % 3], start, end, wide)
        if not j:
            pg.draw.circle(dst, RUBBER, start, wide + 2)
            pg.draw.circle(dst, STEEL, start, wide + 1, 1)


def draw_hazards(dst, cam, hazards, elapsed):
    """Follow the same world coordinates and lifetime as the physics marks."""
    for hazard in hazards:
        if elapsed >= hazard.expires:
            continue
        pos = cam.screen((hazard.x, hazard.y))
        r = max(4, hazard.radius * cam.ppm)
        if not dst.get_rect().inflate(3 * r, 3 * r).collidepoint(pos):
            continue
        seed = round(31 * hazard.x + 73 * hazard.y) % 24
        angle = cam.angle + seed * 0.84
        if hazard.kind == "oil":
            stain = pg.transform.rotozoom(_slick(seed, hazard.detail == COOLANT), -angle * 360 / tau, r / 60)
            stain.set_alpha(round(255 * min(1, hazard.expires - elapsed)))
            dst.blit(stain, stain.get_rect(center=pos))
        else:
            axis = V(cos(angle), sin(angle)) * r
            across = V(-axis.y, axis.x)
            if hazard.detail:
                panel = [pos + axis * u + across * v for u, v in ((-0.47, -0.16), (0.3, -0.28), (0.45, 0.15), (-0.26, 0.24))]
                pg.draw.polygon(dst, (152, 68, 40), panel)
                pg.draw.lines(dst, NICKEL, False, panel[1:])
            else:
                _shards(dst, pos, axis, across, seed)


@lru_cache(maxsize=160)
def _puff(radius, dark):
    """A soft centre with a scalloped falloff, cached by screen radius."""
    n = radius * 2 + 1
    img = pg.Surface((n, n), pg.SRCALPHA)
    img.fill((34, 39, 47) if dark else (212, 217, 221))
    scale = np.linspace(-1, 1, n, dtype=np.float32)
    u, v = scale[:, None], scale[None, :]
    edge = 1 - u * u - v * v + 0.08 * np.sin(9 * u + 4 * v) * np.cos(11 * v)
    pg.surfarray.pixels_alpha(img)[:] = np.clip(edge, 0, 1) ** 2 * 212
    return img


def _plume(dst, pos, axis, side, car, elapsed, intensity):
    """Cooler oil smoke expands into the curved wake behind the exhaust."""
    ppm = axis.length()
    speed = max(0, car.speed)
    length = min(16, 2 + speed * 0.42) * (0.5 + intensity * 0.5)
    for j in range(22):
        phase = ((elapsed * 1.54 + j / 22) % 1) ** 1.2
        d = length * phase
        bend = d * d * car.yaw_rate / (2 * max(speed, 7))
        drift = (0.08 + 0.12 * d) * sin(j * 2.72 + phase * 4)
        p = pos - axis * (1.29 + d) + side * (drift + bend + (j % 2 - 0.5) * 0.38)
        r = max(2, round(min(78, ppm * (0.39 + 0.21 * d) * (0.9 + 0.18 * sin(j * 6.6)))))
        dab = _puff(r, j % 3 == 0)
        dab.set_alpha(round(248 * intensity * (1 - phase) ** 1.15))
        dst.blit(dab, (p.x - r, p.y - r))


def _flat(dst, point, axis, across, speed, elapsed, front):
    """Split rubber folds away from the rim, exposing a strip of alloy."""
    half = 0.29 if front else 0.34
    gap = 0.105 if front else 0.148
    flap = sin(elapsed * min(83, abs(speed) * 3))
    corners = (
        (-half, -gap),
        (0.04, -gap * 1.6),
        (half, -gap),
        (half, gap),
        (0, gap * 1.55),
        (-half - 0.07 * flap, gap * 1.9),
        (-0.18, -0.02),
    )
    pg.draw.polygon(dst, RUBBER, [point + axis * x + across * y for x, y in corners])
    rim = point + across * (gap * 0.42)
    pg.draw.line(dst, STEEL, rim - axis * 0.19, rim + axis * 0.18, max(1, round(gap * axis.length())))
    if speed > 6:
        for j in range(5):
            phase = (elapsed * 8 + 0.217 * j) % 1
            q = point - axis * (0.25 + phase * min(2.6, speed * 0.086))
            q += across * (0.12 + phase * 0.5 * sin(j * 4.79))
            colour = (250, 161, 43) if j % 2 else (255, 230, 154)
            pg.draw.aaline(dst, colour, q, q + axis * (0.25 * (1 - phase)))


def draw_damage(dst, cam, car, state, elapsed):
    """Small after-pass over the actual car sprite in axle coordinates."""
    damage = state.damage
    smoke = max(
        0.86 if state.leaking else 0.0,
        1.6 * (car.internals.severity - 0.50) if getattr(car, "internals", None) else 0.0,
        1.5 * (damage.get("Oil", 0) - 0.65),
        1.6 * (damage.get("Pump", 0) - 0.70),
        1.65 * (damage.get("Radiator", 0) - 0.35),
        1.85 * (damage.get("Engine", 0) - 0.30),
        2 * (damage.get("Clutch", 0) - 0.72),
        1.7 * (damage.get("Gearbox", 0) - 0.78),
        1.6 * (damage.get("Differential", 0) - 0.75),
    )
    front = damage.get("Front", 0) >= 0.35
    rear = damage.get("Rear", 0) >= 0.35
    brakes = damage.get("Brakes", 0) >= 0.62
    shaft = damage.get("Driveshaft", 0) >= 0.70
    if not (state.puncture or smoke > 0 or front or rear or brakes or shaft):
        return
    pos = cam.screen((car.x, car.y))
    fwd = V(cos(cam.angle + car.heading), sin(cam.angle + car.heading)) * cam.ppm
    side = V(-fwd.y, fwd.x)
    if smoke > 0:
        _plume(dst, pos, fwd, side, car, elapsed, min(1, smoke))
    causes = getattr(state, "cause", {})
    if front:
        sign = -1 if causes.get("Front", "").startswith("Left") else 1
        crease = [(2.33, -0.10), (2.10, -0.04), (2.19, 0.04), (1.86, 0.085)]
        points = [pos + fwd * x + side * sign * y for x, y in crease]
        pg.draw.lines(dst, RUBBER, False, points, max(2, round(0.08 * cam.ppm)))
        pg.draw.aalines(dst, NICKEL, False, [p - side * 0.04 for p in points])
    if rear:
        sign = -1 if causes.get("Rear", "").startswith("Left") else 1
        hinge = pos - fwd * 1.08 + side * (0.35 * sign)
        tip = hinge - fwd * 0.65 + side * (0.22 * sign)
        pg.draw.line(dst, RUBBER, hinge, tip, max(2, round(cam.ppm * 0.11)))
        pg.draw.line(dst, STEEL, hinge, tip, max(1, round(cam.ppm * 0.07)))
    if shaft:
        # Bent half-shaft vibrates between the differential and the rear hub.
        centre = pos - fwd * car.REAR
        bend = 0.09 * sin(elapsed * car.speed * 3)
        points = [centre, centre + side * 0.34 + fwd * bend, centre + side * car.HALF_TRACK]
        pg.draw.lines(dst, RUBBER, False, points, max(2, round(0.10 * cam.ppm)))
        pg.draw.aalines(dst, NICKEL, False, points)
    if brakes and car.speed > 4:
        for sign in (-1, 1):
            hub = pos + fwd * car.FRONT + side * (sign * 0.56)
            pg.draw.line(
                dst, (215, 68, 25), hub - fwd * 0.1, hub + fwd * 0.1, max(1, round(cam.ppm * 0.08))
            )
    if state.puncture:
        front_wheel = state.puncture[0] == "F"
        axle = car.FRONT if front_wheel else -car.REAR
        sign = -1 if state.puncture[1] == "L" else 1
        wheel = pos + fwd * axle + side * (car.HALF_TRACK * sign)
        axis = fwd.rotate_rad(car.steering) if front_wheel else fwd
        _flat(dst, wheel, axis, V(-axis.y, axis.x) * sign, car.speed, elapsed, front_wheel)
