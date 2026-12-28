"""Live pressure gauges and the two-car comparison on the pit wall."""

from functools import lru_cache

import pygame as pg

from .draw import DARK, GOLD, WHITE, rule, text
from .stint import WET
from .tread_desk import (
    COLD,
    CORNERS,
    HOT,
    LINE,
    MINT,
    PANEL,
    SHORT,
    SILVER,
    _name,
    _spec,
    colour,
    window,
)


def _bearing(psi):
    return pg.Vector2(1, 0).rotate(140 + 6.5 * min(40, max(0, psi)))


@lru_cache(maxsize=1)
def _face():
    """Print the 0–40 PSI scale once for all four wheels."""
    dst = pg.Surface((116, 116), pg.SRCALPHA)
    hub = pg.Vector2(58, 58)
    pg.draw.circle(dst, LINE, hub, 58)
    pg.draw.circle(dst, DARK, hub, 56)
    for psi in range(41):
        unit = _bearing(psi)
        major = psi % 5 == 0
        pg.draw.line(
            dst,
            WHITE if major else SILVER,
            hub + unit * (42 if major else 47),
            hub + unit * 51,
            2 if major else 1,
        )
        if psi % 10 == 0:
            text(dst, psi, *(hub + unit * 32), 13, "code", SILVER, "center")
    return dst


def _gauge(dst, x, y, target, value, shade):
    dst.blit(_face(), (x, y))
    hub = pg.Vector2(x + 58, y + 58)
    mark = _bearing(target)
    side = mark.rotate(90) * 4
    end = hub + mark * 55
    pg.draw.polygon(dst, GOLD, (end + side, end - side, hub + mark * 41))
    text(dst, f"{target:.1f}", x + 58, y + 95, 16, "code", GOLD, "center")
    unit = _bearing(value)
    side = unit.rotate(90) * 3
    tip = hub + unit * 47
    pg.draw.line(dst, DARK, hub, tip, 4)
    pg.draw.polygon(dst, shade, (hub + side, hub - side, tip))
    pg.draw.aaline(dst, shade, hub, tip)
    pg.draw.circle(dst, SILVER, hub, 5)
    pg.draw.circle(dst, DARK, hub, 3)


def _readings(s, k):
    surface = sum(s.tread.temps[3 * k : 3 * k + 3]) / 3
    return surface, s.pressure.carcass[k], s.pressure.air[k]


def status(run, i, k):
    """Assess pressure against the model's temperature-dependent limits."""
    p = run.stints[i].pressure
    if SHORT[k] == run.cars[i].puncture or not p.psi[k]:
        return "FLAT", HOT
    if p.leak[k]:
        return "AIR LEAK", HOT
    if concern := p.concern(k):
        return concern.upper() + " PSI", HOT
    if p.air[k] < (45 if run.stints[i].compound == WET else 60):
        return "WARMING", COLD
    delta = p.psi[k] - p.target(k)
    if abs(round(delta, 1)) > 2:
        return "ABOVE TARGET" if delta > 0 else "BELOW TARGET", GOLD
    return "ON TARGET", MINT


def summary(run, i, review=False):
    """Prioritise air loss over setup suggestions, even on a cold set."""
    p = run.stints[i].pressure
    racing = not review and not hasattr(run, "qualifying")
    states = [status(run, i, k) for k in range(4)]
    for k, (label, shade) in enumerate(states):
        if label == "FLAT":
            action = (
                "Box now for fresh tyres." if racing else "Replace the damaged set."
            )
            return f"{SHORT[k]} FLAT", shade, action
    if max(p.leak):
        k = p.leak.index(max(p.leak))
        action = "Box for fresh tyres." if racing else "Replace this set."
        return f"{SHORT[k]} AIR LEAK", HOT, f"Leak rate {p.leak[k]:.2f} PSI/s. {action}"
    for k, (label, shade) in enumerate(states):
        if label in ("HIGH PSI", "LOW PSI"):
            change = "Raise" if label == "LOW PSI" else "Lower"
            action = "" if review else "Ease off. "
            return (
                f"{SHORT[k]} {label}",
                shade,
                f"{action}{change} cold PSI on the next set.",
            )
    offsets = [
        k
        for k, (label, _) in enumerate(states)
        if label in ("ABOVE TARGET", "BELOW TARGET")
    ]
    if offsets:
        k = max(offsets, key=lambda j: abs(p.psi[j] - p.target(j)))
        label, shade = states[k]
        change = "Raise" if p.psi[k] < p.target(k) else "Lower"
        return (
            f"{SHORT[k]} {label}",
            shade,
            f"{change} {SHORT[k]} cold PSI on the next set.",
        )
    if any(label == "WARMING" for label, _ in states):
        return "WARMING", COLD, "Let the air warm up before adjusting cold PSI."
    return "ON TARGET", MINT, "All four tyres are within 2 PSI of target."


def _corner(dst, run, i, k):
    s = run.stints[i]
    p = s.pressure
    label, shade = status(run, i, k)
    x = 14 + k % 2 * 447
    y = 64 + k // 2 * 142
    pg.draw.rect(dst, PANEL, (x, y, 439, 134))
    pg.draw.rect(dst, LINE, (x, y, 439, 134), 1)
    _gauge(dst, x + 9, y + 9, p.target(k), p.psi[k], shade)
    text(dst, CORNERS[k], x + 136, y + 18, 16, "code", WHITE, spacing=1)
    text(dst, label, x + 425, y + 18, 15, "code", shade, "right", spacing=1)
    rule(dst, x + 136, y + 33, x + 425, y + 33, LINE)
    rule(dst, x + 265, y + 43, x + 265, y + 122, LINE)
    text(dst, f"{p.psi[k]:.1f}", x + 135, y + 58, 33, "code", shade)
    text(dst, "PSI", x + 248, y + 62, 16, "code", SILVER, "right")
    text(dst, "COLD", x + 136, y + 90, 15, "code", SILVER)
    text(dst, f"{p.cold[k]:.1f}", x + 248, y + 90, 17, "code", WHITE, "right")
    text(dst, "GAIN", x + 136, y + 114, 15, "code", SILVER)
    text(
        dst,
        f"{p.psi[k] - p.cold[k]:+.1f}",
        x + 248,
        y + 114,
        17,
        "code",
        shade,
        "right",
    )
    for n, (name, temp) in enumerate(
        zip(("SURFACE", "CARCASS", "AIR"), _readings(s, k))
    ):
        yy = y + 55 + 29 * n
        ink = WHITE if n else colour(temp, *window(s))
        text(dst, name, x + 280, yy, 15, "code", SILVER)
        text(dst, f"{temp:.1f}°", x + 425, yy, 18, "code", ink, "right")


def _compare(dst, run, review):
    text(dst, "PRESSURE", 16, 27, 23, "title", WHITE)
    text(dst, "PSI   /   °C", 301, 27, 15, "code", GOLD, "right")
    rule(dst, 457, 64, 457, 419, LINE)
    fields = (
        ("COLD", 85),
        ("FINAL" if review else "LIVE", 154),
        ("SURFACE", 231),
        ("CARCASS", 319),
        ("AIR", 400),
    )
    for i, s in enumerate(run.stints[:2]):
        p = s.pressure
        x = 14 + i * 447
        text(dst, _name(i), x + 6, 80, 20, "title", WHITE, max_w=163)
        text(dst, _spec(s), x + 432, 80, 15, "code", MINT, "right", 247)
        for tag, offset in fields:
            text(dst, tag, x + offset, 115, 14, "code", SILVER, "center")
        for k in range(4):
            yy = 153 + k * 51
            rule(dst, x + 3, yy - 23, x + 433, yy - 23, LINE)
            _, shade = status(run, i, k)
            text(dst, SHORT[k], x + 10, yy, 19, "code", WHITE)
            pg.draw.rect(dst, shade, (x + 123, yy - 16, 62, 32), border_radius=2)
            readings = _readings(s, k)
            inks = (SILVER, DARK, colour(readings[0], *window(s)), WHITE, WHITE)
            for j, (value, ink) in enumerate(
                zip((p.cold[k], p.psi[k], *readings), inks)
            ):
                msg = f"{value:.1f}" + ("°" if j >= 2 else "")
                text(dst, msg, x + fields[j][1], yy, 18, "code", ink, "center")
        label, shade, message = summary(run, i, review)
        pg.draw.rect(dst, PANEL, (x, 346, 438, 72))
        text(dst, label, x + 13, 365, 17, "code", shade, spacing=1)
        text(dst, f"{s.age:.1f} LAPS", x + 424, 365, 14, "code", SILVER, "right")
        text(dst, message, x + 13, 396, 16, "strong", WHITE, max_w=412)


def draw(dst, run, selected, review=False):
    if selected == 2:
        _compare(dst, run, review)
        return
    text(dst, _name(selected), 17, 27, 22, "title", WHITE, max_w=118)
    text(dst, _spec(run.stints[selected]), 306, 27, 14, "code", MINT, "right", 162)
    for k in range(4):
        _corner(dst, run, selected, k)
    rule(dst, 14, 351, 900, 351, LINE)
    text(dst, "PRESSURE", 18, 374, 16, "code", WHITE, spacing=2)
    text(dst, "COLD AT 20°C    /    TEMPS °C", 148, 374, 15, "code", SILVER)
    pg.draw.polygon(dst, GOLD, ((449, 367), (461, 367), (455, 380)))
    text(
        dst,
        "TARGET PSI FOLLOWS CARCASS AND AIR TEMPERATURE",
        473,
        374,
        15,
        "code",
        GOLD,
        max_w=422,
    )
    label, shade, message = summary(run, selected, review)
    text(dst, label, 18, 407, 17, "code", shade, spacing=1)
    text(dst, message, 258, 407, 19, "strong", WHITE, max_w=630)
